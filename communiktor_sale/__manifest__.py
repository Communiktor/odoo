{
    'name': 'Quotations on WhatsApp',
    'summary': 'Send quotations and order confirmations on WhatsApp with their PDF',
    'description': '''Quotations and order confirmations on WhatsApp, with the PDF. It adds the sales to the
module "Invoices on WhatsApp", and installs by itself when both are there.

The messages leave through Communiktor, an online service: you need an account there.
What you send goes to it: the phone number, the text and the PDF, and the name of the document.
Nothing leaves before you connect your account.
Privacy policy: https://communiktor.com/privacy-policy''',
    'version': '1.0.2',
    'category': 'Sales/Sales',
    'author': 'Communiktor',
    'website': 'https://communiktor.com',
    'support': 'support@communiktor.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['communiktor', 'sale'],
    'data': [
        'security/groups.xml',
        'data/rules.xml',
        'views/sale_order_views.xml',
    ],
    'auto_install': True,
}
