from odoo import api, fields, models
from odoo.exceptions import UserError


class CommuniktorSend(models.TransientModel):
    """The message of a document or of a customer, ready to be read before it leaves."""
    _name = 'communiktor.send'
    _description = 'Send on WhatsApp'

    res_model = fields.Char(required=True)
    res_id = fields.Integer(required=True)
    event = fields.Char()
    phone = fields.Char(string='To', required=True)
    official = fields.Boolean()
    line_id = fields.Many2one('communiktor.rule.line', ondelete='cascade')
    way = fields.Selection([('template', 'The template'), ('text', 'My own text')], string='Send', default='text', required=True)
    preview = fields.Text(string='Template', readonly=True)
    text = fields.Text(string='Message')
    has_pdf = fields.Boolean()
    pdf = fields.Boolean(string='Attach the PDF')
    has_link = fields.Boolean(compute='_compute_has_link')

    @api.depends('text')
    def _compute_has_link(self):
        for wizard in self:
            wizard.has_link = '{payment_link}' in (wizard.text or '')

    @api.model
    def _document(self, model, res_id):
        """The person must be allowed to read what they send. It must exist: that is where the message leaves its trace."""
        documents = self.env.get(model)
        document = documents.browse(res_id).exists() if hasattr(documents, 'action_communiktor') else None
        if not document:
            raise UserError(self.env._("This document does not exist any more."))
        document.check_access('read')
        return document

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if not values.get('res_model') or not values.get('res_id'):
            return values
        document = self._document(values['res_model'], values['res_id'])
        is_partner = document._name == 'res.partner'
        partner = document if is_partner else document.partner_id
        company = document.company_id or self.env.company
        if not company._communiktor_ready():
            raise UserError(self.env._("Connect your Communiktor account and choose a number first, in Settings, Communiktor."))
        phone, person = partner._communiktor_phone(company)
        number = company.sudo().communiktor_number_id
        values.update({'phone': '+%s' % phone if phone else False, 'official': number.kind == 'official', 'way': 'text'})
        event = not is_partner and document._communiktor_event()
        if not event:
            return values
        lang = partner._communiktor_lang()
        rules = self.env['communiktor.rule'].sudo()
        rule = rules._for(event)
        words = {**document.with_context(lang=lang)._communiktor_words(lang), 'customer': (person or partner).name or ''}
        # The link is made when the message leaves; without one, its line goes away.
        linked = not self.env['communiktor.link']._refusal(document)
        values.update({
            'event': event,
            'has_pdf': True,
            'pdf': rule.pdf,
            'text': rules._fill(rule.with_context(lang=lang).text, {**words, 'payment_link': '{payment_link}' if linked else ''}),
        })
        line = rule._line_for(number, lang) if number.kind == 'official' else None
        if line:
            shown = {**words, 'payment_link': self.env._("(payment link)"), 'pdf': 'PDF'}
            values.update({'way': 'template', 'line_id': line.id, 'preview': line.template_id._preview(line.template_id._values(line._texts(), shown))})
        return values

    def action_send(self):
        self.ensure_one()
        document = self._document(self.res_model, self.res_id)
        is_partner = document._name == 'res.partner'
        partner = document if is_partner else document.partner_id
        company = document.company_id or self.env.company
        phone = partner._communiktor_format(self.phone, partner.country_id or company.country_id)
        if not phone:
            raise UserError(self.env._("This phone number is not valid. Write it with its country code."))
        known, person = partner._communiktor_phone(company)
        name = (person if phone == known else partner).name or ''
        if is_partner:
            text = (self.text or '').strip()
            if not text:
                raise UserError(self.env._("The message is empty."))
            result = self.env['communiktor.api']._send(company, '/messages/text', phone, {'text': text}, {'event': 'manual', 'document': partner.name})
            ok, message = result['ok'], result['message']
        else:
            line = self.sudo().line_id if self.way == 'template' and self.line_id else None
            if line and line.template_id.number_id != company.sudo().communiktor_number_id:
                raise UserError(self.env._("This template belongs to another WhatsApp number."))
            ok, message, text = document._communiktor_send(self.event or 'manual', phone, name, text=self.text, pdf=self.has_pdf and self.pdf, line=line)
        self.env['communiktor.log'].sudo().create({
            'company_id': company.id,
            'res_model': document._name,
            'res_id': document.id,
            'document': document.display_name,
            'partner_id': partner.id,
            'kind': 'manual',
            'state': 'sent' if ok else 'failed',
            'detail': False if ok else message,
            'phone': phone,
            'sent_on': fields.Datetime.now(),
        })
        self.env['communiktor.mixin']._communiktor_note_on(
            document, self.env._("WhatsApp message sent to %s", '+%s' % phone) if ok
            else self.env._("WhatsApp message not sent to %(phone)s: %(reason)s", phone='+%s' % phone, reason=message), text)
        if not ok:
            # Not an error: Odoo would undo everything, and forget the payment link of a message that left without an answer.
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {'type': 'danger', 'sticky': True, 'message': self.env._("Not sent: %s", message)},
            }
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'type': 'success', 'message': self.env._("WhatsApp message sent to %s", '+%s' % phone), 'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }
