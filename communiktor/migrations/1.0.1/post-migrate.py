from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """The button now asks for a group. Those who invoice had the button: they keep it."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env.ref('account.group_account_invoice').write({'implied_ids': [(4, env.ref('communiktor.group_send').id)]})
