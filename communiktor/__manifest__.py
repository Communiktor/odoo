{
    # The store takes 25 characters, without our name.
    'name': 'Invoices on WhatsApp',
    'summary': 'Send invoices on WhatsApp with their PDF, remind late customers, get paid with mobile money links',
    'description': '''Invoices, reminders and thank-you messages on WhatsApp, with the PDF and a mobile money
payment link. Works with a number of the WhatsApp app and with the official WhatsApp API.

The messages leave through Communiktor, an online service: you need an account there.
What you send goes to it: the phone number, the text and the PDF, the name of the document
or of the contact, the number and the amount of the invoices with a payment link, and the address of your Odoo
to hear about their payment. Nothing leaves before you connect your account.
Privacy policy: https://communiktor.com/privacy-policy''',
    # Odoo adds its own series in front: the same code runs on 18.0, 19.0 and 20.0.
    'version': '1.0.2',
    'category': 'Accounting/Accounting',
    'author': 'Communiktor',
    'website': 'https://communiktor.com',
    'support': 'support@communiktor.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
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
