from odoo import api, fields, models


class CommuniktorNumber(models.Model):
    _name = 'communiktor.number'
    _description = 'WhatsApp number'
    _order = 'name'

    name = fields.Char(required=True)
    uuid = fields.Char(string='Identifier', required=True, index=True)
    phone = fields.Char()
    kind = fields.Selection([('linked', 'WhatsApp app'), ('official', 'Official WhatsApp API')], required=True, default='linked')
    company_id = fields.Many2one('res.company', required=True, index=True, ondelete='cascade')
    template_ids = fields.One2many('communiktor.template', 'number_id')

    @api.depends('name', 'phone', 'kind')
    def _compute_display_name(self):
        kinds = dict(self._fields['kind']._description_selection(self.env))
        for number in self:
            phone = f' (+{number.phone})' if number.phone else ''
            number.display_name = f'{number.name}{phone}, {kinds.get(number.kind)}'

    @api.model
    def _sync(self, company, numbers):
        """Keeps the numbers of the account, and forgets those that left it."""
        known = {number.uuid: number for number in self.search([('company_id', '=', company.id)])}
        for one in numbers:
            values = {
                'name': one.get('name') or one['instance'],
                'phone': one.get('phone') or False,
                'kind': 'official' if one.get('type') == 'official' else 'linked',
            }
            number = known.pop(str(one['instance']), None)
            if number:
                number.write(values)
            else:
                self.create({**values, 'uuid': str(one['instance']), 'company_id': company.id})
        for number in known.values():
            number.unlink()
