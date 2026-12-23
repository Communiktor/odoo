from . import controllers
from . import models
from . import wizard


def uninstall_hook(env):
    """Communiktor stops calling an Odoo that no longer listens."""
    for company in env['res.company'].sudo().search([('communiktor_hook', '!=', False)]):
        company._communiktor_stop_listening()
