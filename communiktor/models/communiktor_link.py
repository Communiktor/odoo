import logging
from datetime import datetime, timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_round

_logger = logging.getLogger(__name__)


def to_datetime(text):
    """2026-12-23T10:00:00.000Z, as Odoo keeps it."""
    return datetime.fromisoformat(text.replace('Z', '+00:00')).replace(tzinfo=None, microsecond=0) if text else False


class CommuniktorLink(models.Model):
    """Mobile money payment links. The customer pays the account the company
    connected in Communiktor; the payment is then registered on the invoice."""
    _name = 'communiktor.link'
    _description = 'Mobile money payment link'
    _order = 'id desc'
    _rec_name = 'url'

    company_id = fields.Many2one(related='move_id.company_id', store=True, index=True)
    move_id = fields.Many2one('account.move', string='Invoice', required=True, index=True, ondelete='cascade')
    partner_id = fields.Many2one(related='move_id.partner_id')
    number_id = fields.Many2one('communiktor.number', ondelete='set null')
    instance = fields.Char(required=True)
    link = fields.Char(string='Identifier', required=True, index=True)
    code = fields.Char()
    url = fields.Char(string='Link', required=True)
    currency_id = fields.Many2one(related='move_id.currency_id')
    amount = fields.Monetary(required=True)
    checks = fields.Integer()
    next_check = fields.Datetime(index=True)
    expires_at = fields.Datetime()
    paid_at = fields.Datetime()
    payment_id = fields.Many2one('account.payment', ondelete='set null')
    note = fields.Char()

    @api.model
    def _refusal(self, document):
        """:return: why this document cannot be paid with a link, or an empty text"""
        if document._name != 'account.move' or document.move_type != 'out_invoice' or document.state != 'posted' \
                or document.payment_state not in ('not_paid', 'partial'):
            return self.env._("This document cannot be paid with a link.")
        if document.currency_id.name != 'XAF':
            return self.env._("Payment links are for invoices in CFA francs (XAF).")
        if not 100 <= document.amount_residual <= 5000000:
            return self.env._("Payment links go from 100 to 5,000,000 FCFA.")
        return ''

    @api.model
    def _get_url(self, move):
        """:return: (url, refusal): the open link of the invoice, or a new one"""
        refusal = self._refusal(move)
        if refusal:
            return '', refusal
        company = move.company_id
        number = company.sudo().communiktor_number_id
        amount = int(float_round(move.amount_residual, precision_digits=0))
        open_link = self.search([
            ('move_id', '=', move.id), ('paid_at', '=', False), ('amount', '=', amount), ('instance', '=', number.uuid),
            ('expires_at', '>', fields.Datetime.now() + timedelta(days=1)),
        ], limit=1)
        if open_link:
            return open_link.url, ''
        result = self.env['communiktor.api']._call(company, 'POST', '/payment-links', {
            'instance': number.uuid,
            'amount': amount,
            'description': move.name,
            'send': False,
            'metadata': {'source': 'odoo', 'invoice': move.id},
        })
        if not result['ok']:
            return '', result['message']
        data = result['data']
        self.create({
            'move_id': move.id,
            'number_id': number.id,
            'instance': number.uuid,
            'link': data['link'],
            'code': data.get('code'),
            'url': data['url'],
            'amount': amount,
            'next_check': fields.Datetime.now() + timedelta(minutes=10),
            'expires_at': to_datetime(data.get('expiresAt')) or fields.Datetime.now() + timedelta(days=7),
        })
        company.sudo()._communiktor_listen()
        return data['url'], ''

    @api.model
    def _check_due(self, limit=20):
        """A payment is found even when its event got lost, or cannot reach this Odoo."""
        now = fields.Datetime.now()
        links = self.search([('company_id', '=', self.env.company.id), ('paid_at', '=', False), ('next_check', '<=', now)], order='next_check', limit=limit)
        if links:
            self.env.company.sudo()._communiktor_listen()
        for link in links:
            # 10 minutes, then twice as long each time up to an hour, until a day after the link closed.
            checks = link.checks + 1
            following = now + timedelta(seconds=min(600 * 2 ** min(checks, 6), 3600))
            over = following > link.expires_at + timedelta(days=1)
            link.write({'checks': checks, 'next_check': False if over else following})
            link._check()
            self.env['communiktor.log']._commit()
        return links

    def _check(self):
        """Asks the API about the links, and registers what was paid. The word of an event is never enough."""
        for link in self.filtered(lambda link: not link.paid_at):
            result = self.env['communiktor.api']._call(link.company_id, 'GET', '/payment-links', {'instance': link.instance, 'link': link.link})
            if not result['ok'] or result['data'].get('status') != 'paid':
                continue
            # The event and a check can come together: only one registers the payment.
            self.env.cr.execute('SELECT id FROM communiktor_link WHERE id = %s AND paid_at IS NULL FOR UPDATE SKIP LOCKED', [link.id])
            if self.env.cr.fetchone():
                link.with_company(link.company_id)._record_payment(result['data'])

    def _record_payment(self, data):
        self.ensure_one()
        self = self.with_context(lang=self.move_id._communiktor_reader_lang())
        move = self.move_id
        code = data.get('code') or self.code or ''
        paid_at = to_datetime(data.get('paidAt')) or fields.Datetime.now()
        paid = float(data.get('amount') or self.amount)
        amount = min(paid, move.amount_residual)
        self.write({'paid_at': paid_at, 'next_check': False})
        if move.state != 'posted':
            self.note = self.env._("Paid, but the invoice is no longer confirmed")
            move._communiktor_note(self.env._(
                "The payment link %(code)s (%(amount)s FCFA) was paid, but this invoice is no longer confirmed: the payment is not registered.", code=code, amount='%d' % paid))
            return
        if move.payment_state in ('paid', 'in_payment', 'reversed') or amount <= 0:
            self.note = self.env._("Paid, but the invoice was already paid")
            move._communiktor_note(self.env._("The payment link %(code)s (%(amount)s FCFA) was paid, but this invoice was already paid.", code=code, amount='%d' % paid))
            return
        journal = self.company_id.sudo().communiktor_journal_id or self.env['account.journal'].search([
            *self.env['account.journal']._check_company_domain(self.company_id), ('type', 'in', ('bank', 'cash')),
        ], limit=1)
        try:
            if move.currency_id.name != 'XAF':
                raise UserError(self.env._("Payment links are for invoices in CFA francs (XAF)."))
            with self.env.cr.savepoint():
                wizard = self.env['account.payment.register'].with_context(active_model='account.move', active_ids=move.ids).create({
                    'journal_id': journal.id,
                    'amount': amount,
                    # Without it, Odoo takes the currency of the journal: 25,000 XAF would become 25,000 EUR.
                    'currency_id': move.currency_id.id,
                    'payment_date': fields.Date.context_today(self, paid_at),
                    'communication': f'{move.name} {code}'.strip(),
                })
                self.payment_id = wizard._create_payments()[:1]
            move._communiktor_note(self.env._("Paid with the payment link %s", code))
        except Exception as error:  # noqa: BLE001 the money is there: people must know, whatever Odoo refused
            _logger.exception('Communiktor: payment of %s not registered', move.name)
            self.note = self.env._("Paid, but Odoo could not register the payment")
            move._communiktor_note(self.env._("The payment link %s was paid, but Odoo could not register the payment.", code), str(error))
            return
        if paid > amount:
            self.note = self.env._("Paid more than what was left to pay")
            move._communiktor_note(self.env._(
                "The payment link %(code)s received %(paid)s FCFA, but only %(amount)s FCFA was left to pay: the rest is not registered.",
                code=code, paid='%d' % paid, amount='%d' % amount))
        move._communiktor_queue('paid')
