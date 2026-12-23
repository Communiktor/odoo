import logging
import re
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.tools import config
from odoo.tools.misc import format_datetime

_logger = logging.getLogger(__name__)

# Hours of the day when the reminders leave.
FROM_HOUR = 8
TO_HOUR = 19
# Messages asked by the customers of the shop, who can type any number: to one number in a day, and for the company in an hour.
VISITOR_PER_NUMBER = 5
VISITOR_PER_HOUR = 60


class CommuniktorLog(models.Model):
    """The messages, waiting or gone. A document puts its message here in its own
    transaction, and a scheduled action started right after sends it."""
    _name = 'communiktor.log'
    _description = 'WhatsApp message'
    _order = 'id desc'
    _rec_name = 'document'

    company_id = fields.Many2one('res.company', required=True, index=True, ondelete='cascade')
    res_model = fields.Char(string='Document model', required=True)
    res_id = fields.Many2oneReference(string='Document id', model_field='res_model', required=True, index=True)
    document = fields.Char(readonly=True)
    partner_id = fields.Many2one('res.partner', string='Customer', ondelete='set null')
    kind = fields.Char(required=True)
    state = fields.Selection([
        ('waiting', 'Waiting'), ('sending', 'Sending'), ('sent', 'Sent'), ('failed', 'Not sent'), ('canceled', 'Canceled'),
    ], required=True, default='waiting', index=True)
    phone = fields.Char(string='WhatsApp number')
    detail = fields.Char(string='Reason')
    sent_on = fields.Datetime()
    visitor = fields.Boolean(string='Asked by a visitor')

    @api.model
    def _plan(self, documents, kind):
        """:return: the new messages. A document gets each kind of message once."""
        done = set(self.search([
            ('res_model', '=', documents._name), ('res_id', 'in', documents.ids), ('kind', '=', kind), ('state', '!=', 'canceled'),
        ]).mapped('res_id'))
        logs = self.create([{
            'company_id': document.company_id.id,
            'res_model': document._name,
            'res_id': document.id,
            'document': document.display_name,
            'partner_id': document.partner_id.id,
            'kind': kind,
            # A reminder comes from us, and a payment is real money: only the others can be asked for nothing.
            'visitor': kind != 'paid' and not kind.startswith('reminder') and document._communiktor_by_visitor(),
        } for document in documents if document.id not in done])
        if logs:
            self.env.ref('communiktor.cron_run').sudo()._trigger()
        return logs

    def _sentence(self):
        self.ensure_one()
        when = format_datetime(self.env, self.sent_on or self.create_date, dt_format='short')
        if self.state == 'sent':
            return self.env._("Sent on %(date)s to %(phone)s", date=when, phone='+%s' % self.phone)
        if self.state == 'failed':
            return self.env._("Not sent on %(date)s: %(reason)s", date=when, reason=self.detail)
        return self.env._("The message leaves in a moment")

    def action_open_document(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': self.res_model, 'res_id': self.res_id, 'view_mode': 'form'}

    # --------------------------------------------------------- Scheduled action

    @api.model
    def _run(self):
        """Every five minutes, and right after a document asked for a message."""
        for company in self.env['res.company'].search([]).filtered(lambda company: company._communiktor_ready()):
            log = self.with_company(company)
            # The links first: the thank-you of a payment found now leaves with the others.
            log.env['communiktor.link']._check_due()
            log._plan_reminders()
            log._send_waiting()

    @api.model
    def _commit(self):
        """What was sent stays sent, whatever happens to the next message."""
        if not config['test_enable']:
            self.env.cr.commit()

    @api.model
    def _send_waiting(self, limit=50):
        company = self.env.company
        # Cut in the middle (server stopped...): it may have left, so it is not sent again.
        self.search([
            ('company_id', '=', company.id), ('state', '=', 'sending'), ('write_date', '<', fields.Datetime.now() - timedelta(minutes=15)),
        ]).write({'state': 'failed', 'detail': self.env._("The sending was cut: check in WhatsApp whether the message left.")})
        waiting = self.search([('company_id', '=', company.id), ('state', '=', 'waiting')], order='id', limit=limit)
        for log in waiting:
            log.state = 'sending'
            self._commit()
            try:
                with self.env.cr.savepoint():
                    values = log._send()
            except Exception as error:  # noqa: BLE001 one message must not stop the others
                _logger.exception('Communiktor: message %s not sent', log.id)
                values = {'state': 'failed', 'detail': str(error)[:200]}
            log.write({'sent_on': fields.Datetime.now(), **values})
            self._commit()
        if len(waiting) == limit:
            self.env.ref('communiktor.cron_run').sudo()._trigger()

    def _send(self):
        self.ensure_one()
        event = re.sub(r'_\d+$', '', self.kind)
        document = self.env[self.res_model].browse(self.res_id).exists() if self.res_model in self.env else None
        # Changed since: back to a draft, paid, deleted, or a customer who wants no message.
        if not document or not document._communiktor_wanted(event) or document.partner_id._communiktor_is_off():
            return {'state': 'canceled'}
        self = self.with_context(lang=document._communiktor_reader_lang())
        phone, partner = document.partner_id._communiktor_phone(document.company_id)
        if not phone:
            return {'state': 'failed', 'detail': self.env._("No valid phone number for this customer.")}
        refusal = self.visitor and self._too_many(phone)
        if refusal:
            return {'state': 'failed', 'detail': refusal}
        rule = self.env['communiktor.rule']._for(event)
        lang = document.partner_id._communiktor_lang()
        number = document.company_id.sudo().communiktor_number_id
        line = rule._line_for(number, lang) if number.kind == 'official' else None
        ok, message, text = document._communiktor_send(
            event, phone, partner.name or document.partner_id.name, text=rule.with_context(lang=lang).text, pdf=rule.pdf, line=line or None,
            visitor=self.visitor or document._communiktor_from_shop())
        document._communiktor_note(
            self.env._("WhatsApp message sent to %s", '+%s' % phone) if ok
            else self.env._("WhatsApp message not sent to %(phone)s: %(reason)s", phone='+%s' % phone, reason=message), text)
        return {'state': 'sent' if ok else 'failed', 'phone': phone, 'detail': False if ok else message}

    def _too_many(self, phone):
        """:return: why the message of a visitor does not leave, or an empty text. A message has its number once it was tried."""
        now = fields.Datetime.now()
        tried = [('visitor', '=', True), ('id', '!=', self.id)]
        if self.search_count([*tried, ('phone', '=', phone), ('sent_on', '>', now - timedelta(days=1))]) >= VISITOR_PER_NUMBER:
            return self.env._("Too many messages to this number today, asked by visitors of the shop.")
        if self.search_count([*tried, ('phone', '!=', False), ('company_id', '=', self.company_id.id), ('sent_on', '>', now - timedelta(hours=1))]) >= VISITOR_PER_HOUR:
            return self.env._("Too many messages in an hour, asked by visitors of the shop.")
        return ''

    # -------------------------------------------------------------- Reminders

    @api.model
    def _plan_reminders(self):
        """One message per step (1, 7, 15 days late...), once a day, at a decent hour."""
        company = self.env.company
        rule = self.env['communiktor.rule']._for('reminder')
        days = rule._read_days(rule.days)
        zone = pytz.timezone(company.partner_id.tz or self.env.ref('base.user_admin').tz or 'UTC')
        now = datetime.now(zone)
        if not rule.enabled or not days or not FROM_HOUR <= now.hour < TO_HOUR or company.communiktor_reminded_on == now.date():
            return self.browse()
        company.sudo().communiktor_reminded_on = now.date()
        since = pytz.utc.localize(rule.since or datetime.combine(now.date(), time())).astimezone(zone).date()
        invoices = self.env['account.move'].search([
            ('company_id', '=', company.id),
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
            ('payment_state', 'in', ('not_paid', 'partial')),
            ('invoice_date_due', '<=', now.date() - timedelta(days=min(days))),
            ('invoice_date_due', '>=', since - timedelta(days=max(days))),
        ])
        logs = self.browse()
        for invoice in invoices:
            late = (now.date() - invoice.invoice_date_due).days
            day = next((day for day in days if late >= day), None)
            if day and invoice.invoice_date_due + timedelta(days=day) >= since:
                logs |= invoice._communiktor_queue('reminder', 'reminder_%s' % day)
        return logs
