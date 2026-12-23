from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .communiktor_api import is_safe


class ResCompany(models.Model):
    _inherit = 'res.company'

    communiktor_key = fields.Char(string='Communiktor API key', groups='base.group_system', copy=False)
    communiktor_url = fields.Char(string='Communiktor API address', groups='base.group_system')
    communiktor_number_id = fields.Many2one('communiktor.number', string='Messages leave from', groups='base.group_system', ondelete='set null', copy=False)
    communiktor_phone = fields.Char(string='Your WhatsApp number', groups='base.group_system')
    communiktor_account = fields.Char(string='Communiktor account', groups='base.group_system', copy=False)
    communiktor_error = fields.Char(string='Communiktor error', groups='base.group_system', copy=False)
    communiktor_journal_id = fields.Many2one(
        'account.journal', string='Journal of the mobile money payments', groups='base.group_system',
        domain="[('type', 'in', ('bank', 'cash'))]", check_company=True)
    communiktor_reminded_on = fields.Date(copy=False)
    communiktor_hook = fields.Json(groups='base.group_system', copy=False)
    communiktor_hook_secret = fields.Char(groups='base.group_system', copy=False)

    @api.constrains('communiktor_url')
    def _check_communiktor_url(self):
        if any(company.communiktor_url and not is_safe(company.communiktor_url) for company in self.sudo()):
            raise ValidationError(self.env._("The API address must start with https://."))

    def _communiktor_ready(self):
        self.ensure_one()
        company = self.sudo()
        return bool(company.communiktor_key and company.communiktor_number_id)

    def _communiktor_sync(self):
        """Reads the account, its numbers and the templates of the chosen number."""
        self.ensure_one()
        company = self.sudo()
        api = self.env['communiktor.api']
        account = api._call(company, 'GET', '/account')
        if not account['ok']:
            company.write({'communiktor_error': account['message'], 'communiktor_account': False})
            return False
        credit = account['data'].get('credit') or {}
        company.write({'communiktor_error': False, 'communiktor_account': self.env._(
            "%(team)s, credit: %(credit)s FCFA", team=account['data'].get('team'), credit=f"{credit.get('balance') or 0:,.0f}".replace(',', ' '))})
        numbers = api._call(company, 'GET', '/instances')
        if numbers['ok']:
            self.env['communiktor.number'].sudo()._sync(company, numbers['data']['instances'])
        if len(company.env['communiktor.number'].search([('company_id', '=', company.id)])) == 1 and not company.communiktor_number_id:
            company.communiktor_number_id = company.env['communiktor.number'].search([('company_id', '=', company.id)])
        number = company.communiktor_number_id
        if number.kind == 'official':
            templates = api._call(company, 'GET', '/templates', {'instance': number.uuid})
            if templates['ok']:
                self.env['communiktor.template'].sudo()._sync(number, templates['data']['templates'])
        return True

    def _communiktor_listen(self):
        """Asks Communiktor to tell this Odoo about the payments. On a computer
        of the office it is refused: the links are then checked from here."""
        self.ensure_one()
        number = self.communiktor_number_id
        url = '%s/communiktor/webhook/%s' % (self.get_base_url(), self.id)
        hook = self.communiktor_hook or {}
        yesterday = fields.Datetime.to_string(fields.Datetime.now() - timedelta(days=1))
        if hook.get('number') == number.uuid and hook.get('url') == url and (hook.get('webhook') or hook.get('at', '') > yesterday):
            return
        self._communiktor_stop_listening()
        result = self.env['communiktor.api']._call(self, 'POST', '/webhooks', {
            'instance': number.uuid, 'url': url, 'events': ['payment.completed'], 'source': 'odoo',
        })
        data = result['data'] if result['ok'] else {}
        self.write({
            'communiktor_hook': {'number': number.uuid, 'url': url, 'webhook': data.get('webhook') or '', 'at': fields.Datetime.to_string(fields.Datetime.now())},
            'communiktor_hook_secret': data.get('secret') or False,
        })

    def _communiktor_stop_listening(self):
        self.ensure_one()
        hook = self.communiktor_hook or {}
        if hook.get('webhook'):
            self.env['communiktor.api']._call(self, 'DELETE', '/webhooks', {'instance': hook['number'], 'webhook': hook['webhook']})
        self.write({'communiktor_hook': False, 'communiktor_hook_secret': False})
