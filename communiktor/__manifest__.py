{
    'name': 'Communiktor: WhatsApp invoices and payments',
    'summary': 'Send invoices on WhatsApp with their PDF, remind late customers, get paid with mobile money links',
    'description': '''Invoices, reminders and thank-you messages on WhatsApp, with the PDF and a mobile money
payment link. Works with a number of the WhatsApp app and with the official WhatsApp API.''',
    # Odoo adds its own series in front: the same code runs on 18.0, 19.0 and 20.0.
    'version': '1.0.1',
    'category': 'Accounting/Accounting',
    'author': 'Communiktor',
    'website': 'https://communiktor.com',
    'support': 'support@communiktor.com',
    'license': 'LGPL-3',
    'depends': ['account', 'phone_validation'],
    'data': [
        'security/groups.xml',
        'security/access.xml',
        'data/rules.xml',
        'data/cron.xml',
        'wizard/send_views.xml',
        'views/rule_views.xml',
        'views/log_views.xml',
        'views/link_views.xml',
        'views/settings_views.xml',
        'views/document_views.xml',
        'views/menus.xml',
    ],
    'application': True,
    'uninstall_hook': 'uninstall_hook',
}
