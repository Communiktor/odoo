{
    'name': 'Communiktor: WhatsApp quotations and orders',
    'summary': 'Send quotations and order confirmations on WhatsApp with their PDF',
    'version': '1.0.1',
    'category': 'Sales/Sales',
    'author': 'Communiktor',
    'website': 'https://communiktor.com',
    'support': 'support@communiktor.com',
    'license': 'LGPL-3',
    'depends': ['communiktor', 'sale'],
    'data': [
        'security/groups.xml',
        'data/rules.xml',
        'views/sale_order_views.xml',
    ],
    'auto_install': True,
}
