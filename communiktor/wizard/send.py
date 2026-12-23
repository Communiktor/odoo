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

    def _document(self):
        """The person must be allowed to read what they send."""
        document = self.env[self.res_model].browse(self.res_id).exists()
        document.check_access('read')
        return document

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if not values.get('res_model') or not values.get('res_id'):
            return values
        document = self.env[values['res_model']].browse(values['res_id'])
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
        document = self._document()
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
            ok, message, text = document._communiktor_send(self.event or 'manual', phone, name, text=self.text, pdf=self.has_pdf and self.pdf, line=line)
        if not ok:
            raise UserError(self.env._("Not sent: %s", message))
        self.env['communiktor.log'].sudo().create({
            'company_id': company.id,
            'res_model': document._name,
            'res_id': document.id,
            'document': document.display_name,
            'partner_id': partner.id,
            'kind': 'manual',
            'state': 'sent',
            'phone': phone,
            'sent_on': fields.Datetime.now(),
        })
        self.env['communiktor.mixin']._communiktor_note_on(document, self.env._("WhatsApp message sent to %s", '+%s' % phone), text)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'type': 'success', 'message': self.env._("WhatsApp message sent to %s", '+%s' % phone), 'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }
