from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    communiktor_key = fields.Char(related='company_id.communiktor_key', readonly=False)
    communiktor_url = fields.Char(related='company_id.communiktor_url', readonly=False)
    communiktor_number_id = fields.Many2one(related='company_id.communiktor_number_id', readonly=False, domain="[('company_id', '=', company_id)]")
    communiktor_kind = fields.Selection(related='company_id.communiktor_number_id.kind')
    communiktor_phone = fields.Char(related='company_id.communiktor_phone', readonly=False)
    communiktor_account = fields.Char(related='company_id.communiktor_account')
    communiktor_error = fields.Char(related='company_id.communiktor_error')
    communiktor_journal_id = fields.Many2one(related='company_id.communiktor_journal_id', readonly=False)
    communiktor_currency = fields.Char(related='company_id.currency_id.name', string='Company currency name')

    def action_communiktor_sync(self):
        """Saves the key, then reads the numbers and the templates."""
        self.ensure_one()
        self.company_id._communiktor_sync()
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def set_values(self):
        company = self.company_id
        before = company.sudo().communiktor_hook or {}
        res = super().set_values()
        number = company.sudo().communiktor_number_id
        if number.kind == 'official' and not number.template_ids:
            company._communiktor_sync()
        if before.get('webhook') and before.get('number') != number.uuid:
            company.sudo()._communiktor_stop_listening()
        return res

    def action_communiktor_test(self):
        self.ensure_one()
        company = self.company_id.sudo()
        phone = self.env['res.partner']._communiktor_format(company.communiktor_phone, company.country_id)
        if not company._communiktor_ready():
            ok, message = False, self.env._("Connect your Communiktor account and choose a number first.")
        elif not phone:
            ok, message = False, self.env._("Fill in your WhatsApp number with its country code first.")
        else:
            result = self.env['communiktor.api']._send(
                company, '/messages/text', phone, {'text': self.env._("Test from %s: your WhatsApp messages work.", company.name)}, {'event': 'test'})
            ok, message = result['ok'], self.env._("Sent. Check your WhatsApp.") if result['ok'] else result['message']
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'message': message, 'type': 'success' if ok else 'danger', 'sticky': not ok},
        }
