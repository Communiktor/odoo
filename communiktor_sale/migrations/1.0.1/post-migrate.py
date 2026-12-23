from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """The button now asks for a group. Those who sell had the button: they keep it."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env.ref('sales_team.group_sale_salesman').write({'implied_ids': [(4, env.ref('communiktor.group_send').id)]})
