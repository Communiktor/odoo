from odoo import fields, models


class CommuniktorRule(models.Model):
    _inherit = 'communiktor.rule'

    event = fields.Selection(
        selection_add=[('quotation', 'Quotation sent'), ('order', 'Order confirmed')],
        ondelete={'quotation': 'cascade', 'order': 'cascade'})

    def _word_list(self):
        if self.event in ('quotation', 'order'):
            return ['customer', 'number', 'reference', 'total', 'date', 'valid_until', 'portal_link', 'company']
        return super()._word_list()
