from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    communiktor_off = fields.Boolean(string='No automatic WhatsApp message', help='The messages of Communiktor do not leave by themselves for this customer.')

    @api.model
    def _communiktor_format(self, number, country):
        """:return: the digits of the number with its country code, or an empty text"""
        formatted = self._phone_format(number=number, country=country) if number else ''
        digits = ''.join(c for c in formatted or '' if c.isdigit())
        return digits if (formatted or '').startswith('+') and 8 <= len(digits) <= 15 else ''

    def _communiktor_phone(self, company):
        """:return: (number, partner): the contact of the document first, then its company"""
        for partner in self | self.commercial_partner_id:
            # Odoo 18 still has a mobile number beside the phone.
            for name in ('mobile', 'phone'):
                number = partner[name] if name in partner._fields else False
                phone = self._communiktor_format(number, partner.country_id or company.country_id)
                if phone:
                    return phone, partner
        return '', self.browse()

    def _communiktor_is_off(self):
        return self.communiktor_off or self.commercial_partner_id.communiktor_off

    def _communiktor_lang(self):
        return self.lang or self.commercial_partner_id.lang or self.env.lang or 'en_US'

    def action_communiktor(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Send on WhatsApp"),
            'res_model': 'communiktor.send',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_res_model': self._name, 'default_res_id': self.id},
        }
