from odoo import fields, models
from odoo.tools.misc import format_date, formatLang


class AccountMove(models.Model):
    _name = 'account.move'
    _inherit = ['account.move', 'communiktor.mixin']

    communiktor_link_ids = fields.One2many('communiktor.link', 'move_id', groups='account.group_account_invoice,base.group_system')

    def _post(self, soft=True):
        posted = super()._post(soft)
        posted.filtered(lambda move: move.move_type == 'out_invoice')._communiktor_queue('invoice')
        return posted

    def _invoice_paid_hook(self):
        res = super()._invoice_paid_hook()
        self.filtered(lambda move: move.move_type == 'out_invoice' and move.amount_total)._communiktor_queue('paid')
        return res

    def _communiktor_user_field(self):
        return 'invoice_user_id'

    def _communiktor_event(self):
        self.ensure_one()
        if self.move_type != 'out_invoice' or self.state != 'posted':
            return False
        if self.payment_state in ('paid', 'in_payment'):
            return 'paid'
        return 'reminder' if self.invoice_date_due and self.invoice_date_due < fields.Date.context_today(self) else 'invoice'

    def _communiktor_wanted(self, event):
        self.ensure_one()
        if self.move_type != 'out_invoice' or self.state != 'posted':
            return False
        return self.payment_state in (('paid', 'in_payment') if event == 'paid' else ('not_paid', 'partial'))

    def _communiktor_words(self, lang):
        self.ensure_one()

        def money(amount):
            return ' '.join(formatLang(self.env, amount, currency_obj=self.currency_id).split())

        late = (fields.Date.context_today(self) - self.invoice_date_due).days if self.invoice_date_due else 0
        return {
            'customer': self.partner_id.name or '',
            'number': self.name or '',
            'reference': self.ref or '',
            'total': money(self.amount_total),
            'due': money(self.amount_residual),
            'date': format_date(self.env, self.invoice_date, lang_code=lang) if self.invoice_date else '',
            'due_date': format_date(self.env, self.invoice_date_due, lang_code=lang) if self.invoice_date_due else '',
            'days_late': str(late) if late > 0 else '',
            'portal_link': self.get_base_url() + self.sudo().get_portal_url(),
            'company': self.company_id.name,
        }

    def _communiktor_pdf(self):
        """The PDF already made for the customer, or the one of the Print menu."""
        self.ensure_one()
        move = self.sudo()
        if move.invoice_pdf_report_id:
            return move.invoice_pdf_report_id.name, move.invoice_pdf_report_id.raw
        report = self.env['account.move.send'].sudo()._get_default_pdf_report_id(move)
        content, kind = self.env['ir.actions.report'].sudo()._render_qweb_pdf(report, move.ids)
        return (move._get_invoice_report_filename(), content) if kind == 'pdf' and content else False
