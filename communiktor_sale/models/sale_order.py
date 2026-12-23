from odoo import models
from odoo.tools.misc import format_date, formatLang


class SaleOrder(models.Model):
    _name = 'sale.order'
    _inherit = ['sale.order', 'communiktor.mixin']

    def write(self, vals):
        drafts = self.filtered(lambda order: order.state == 'draft') if vals.get('state') == 'sent' else self.browse()
        res = super().write(vals)
        drafts._communiktor_queue('quotation')
        return res

    def action_confirm(self):
        res = super().action_confirm()
        self.filtered(lambda order: order.state == 'sale')._communiktor_queue('order')
        return res

    def _communiktor_event(self):
        self.ensure_one()
        return {'draft': 'quotation', 'sent': 'quotation', 'sale': 'order'}.get(self.state, False)

    def _communiktor_wanted(self, event):
        self.ensure_one()
        return self.state == 'sale' if event == 'order' else self.state == 'sent'

    def _communiktor_words(self, lang):
        self.ensure_one()
        return {
            'customer': self.partner_id.name or '',
            'number': self.name or '',
            'reference': self.client_order_ref or '',
            'total': ' '.join(formatLang(self.env, self.amount_total, currency_obj=self.currency_id).split()),
            'date': format_date(self.env, self.date_order, lang_code=lang) if self.date_order else '',
            'valid_until': format_date(self.env, self.validity_date, lang_code=lang) if self.validity_date else '',
            'portal_link': self.get_base_url() + self.sudo().get_portal_url(),
            'company': self.company_id.name,
        }

    def _communiktor_pdf(self):
        self.ensure_one()
        content, kind = self.env['ir.actions.report'].sudo()._render_qweb_pdf('sale.action_report_saleorder', self.ids)
        return ('%s.pdf' % self.name.replace('/', '_'), content) if kind == 'pdf' and content else False
