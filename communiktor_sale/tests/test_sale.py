from datetime import timedelta

from odoo import Command, fields
from odoo.tests import HttpCase, tagged

from odoo.addons.communiktor.tests.common import FakeApi, in_english


@tagged('post_install', '-at_install')
class TestCommuniktorSale(HttpCase):

    def setUp(self):
        super().setUp()
        self.env = in_english(self.env)
        self.api = FakeApi().install(self)
        self.company = self.env.company
        self.company.communiktor_key = 'test-key'
        self.company._communiktor_sync()
        self.company.communiktor_number_id = self.env['communiktor.number'].search([('uuid', '=', 'LINKED1'), ('company_id', '=', self.company.id)])
        self.api.requests.clear()
        self.env['communiktor.rule'].search([('event', 'in', ('quotation', 'order'))]).enabled = True
        self.product = self.env['product.product'].create({'name': 'Installation', 'list_price': 25000, 'type': 'service'})
        self.order = self.quotation('Awa Ndiaye', '+237690000005')

    def quotation(self, name, phone, **values):
        customer = self.env['res.partner'].create({'name': name, 'phone': phone, 'lang': 'en_US'})
        return self.env['sale.order'].create({'partner_id': customer.id, 'order_line': [(0, 0, {'product_id': self.product.id, 'product_uom_qty': 1})], **values})

    def run_jobs(self):
        self.env['communiktor.log'].sudo().with_context(force_report_rendering=True)._run()

    def logs(self, orders):
        return self.env['communiktor.log'].search([('res_model', '=', 'sale.order'), ('res_id', 'in', orders.ids)], order='id')

    def test_quotation_then_order(self):
        self.order.action_quotation_sent()
        self.run_jobs()
        self.order.action_confirm()
        self.run_jobs()
        sent = self.api.sent()
        self.assertEqual([body['metadata']['event'] for _path, body in sent], ['quotation', 'order'])
        self.assertEqual([path for path, _body in sent], ['/messages/document'] * 2)
        self.assertEqual(sent[0][1]['filename'], '%s.pdf' % self.order.name)
        self.assertIn('your order %s' % self.order.name, sent[1][1]['caption'])
        self.assertTrue(self.order.communiktor_status)

    def test_wizard(self):
        wizard = self.env['communiktor.send'].with_context(force_report_rendering=True, **self.order.action_communiktor()['context']).create({})
        self.assertIn(self.order.name, wizard.text)
        wizard.action_send()
        self.assertEqual(self.api.sent()[0][0], '/messages/document')
        self.assertTrue(all(word in self.env['communiktor.rule'].search([('event', '=', 'order')]).words for word in ('{number}', '{valid_until}')))

    # --------------------------------------------------------- Visitors of the shop

    def visitor(self, order):
        """The same order, confirmed by the page of the shop for somebody without an account."""
        return order.with_user(self.env.ref('base.public_user')).sudo()

    def test_limit_per_number(self):
        self.env['communiktor.rule'].search([('event', '=', 'order')]).pdf = False
        orders = self.env['sale.order'].union(*(self.quotation('Awa Ndiaye', '+237690000005') for _ in range(7)))
        self.visitor(orders).action_confirm()
        self.run_jobs()
        logs = self.logs(orders)
        self.assertTrue(all(logs.mapped('visitor')))
        self.assertEqual(logs.mapped('state'), ['sent'] * 5 + ['failed'] * 2)
        self.assertIn('Too many messages', orders[6].communiktor_status)
        self.assertEqual(len(self.api.sent()), 5)
        # Another number still gets its message, and an employee is not limited.
        other, ours = self.quotation('Paul Biloa', '+237690000006'), self.quotation('Awa Ndiaye', '+237690000005')
        self.visitor(other).action_confirm()
        ours.action_confirm()
        self.run_jobs()
        self.assertEqual(self.logs(other | ours).mapped('state'), ['sent', 'sent'])
        # The next day.
        self.logs(orders).sent_on = fields.Datetime.now() - timedelta(days=1, minutes=1)
        tomorrow = self.quotation('Awa Ndiaye', '+237690000005')
        self.visitor(tomorrow).action_confirm()
        self.run_jobs()
        self.assertEqual(self.logs(tomorrow).state, 'sent')

    def test_customer_with_an_account(self):
        """Anyone can open an account on the shop: it does not lift the limits."""
        field = 'group_ids' if 'group_ids' in self.env.user._fields else 'groups_id'
        customer = self.env['res.users'].create({'name': 'Customer', 'login': 'customer', field: [Command.set([self.env.ref('base.group_portal').id])]})
        self.order.with_user(customer).sudo().action_confirm()
        self.assertTrue(self.logs(self.order).visitor)

    def test_limit_per_hour(self):
        self.env['communiktor.rule'].search([('event', '=', 'order')]).pdf = False
        orders = self.env['sale.order'].union(*(self.quotation('Awa Ndiaye', '+2376900001%02d' % i) for i in range(62)))
        self.visitor(orders).action_confirm()
        # A run sends a part of them, and asks for another one.
        self.run_jobs()
        self.run_jobs()
        self.assertEqual(self.logs(orders).mapped('state'), ['sent'] * 60 + ['failed'] * 2)
        self.assertEqual(len(self.api.sent()), 60)

    def test_link_in_a_name(self):
        rule = self.env['communiktor.rule'].search([('event', '=', 'order')])
        rule.write({'pdf': False, 'text': 'Hello {customer}, order {number}.\nYour reference: {reference}\n{company}'})
        bad = ['Prize evil.com', 'https://evil.com', 'evil．com', 'evil.\u200bcom', 'me@evil', 'wa.me/237', 'evil.рф', 'http：／／evil', 'a:b']
        good = ["Aïcha N'Diaye-Mbappé", 'J. Dupont', '王小明', 'محمد علي', 'Ольга Петрова', 'Nguyễn Văn A', 'Shop 24', 'St. Paul']
        for number, name in enumerate(bad + good):
            order = self.quotation(name, '+2376900002%02d' % number, client_order_ref=name)
            self.visitor(order).action_confirm()
            self.run_jobs()
            text = self.api.sent()[-1][1]['text']
            if name in bad:
                self.assertEqual(text, 'Hello dear customer, order %s.\n%s' % (order.name, self.company.name))
            else:
                self.assertEqual(text, 'Hello %s, order %s.\nYour reference: %s\n%s' % (name, order.name, name, self.company.name))
        for number, (name, shown) in enumerate({'Ets J.B. Kamga': 'Ets J. B. Kamga', 'É.Mballa': 'É. Mballa', 't.co': 't. co', 't.co/x': 'dear customer', 'J.B.evil.com': 'dear customer'}.items()):
            order = self.quotation(name, '+2376900003%02d' % number)
            self.visitor(order).action_confirm()
            self.run_jobs()
            self.assertIn('Hello %s, order' % shown, self.api.sent()[-1][1]['text'])
        self.env['res.lang']._activate_lang('fr_FR')
        french = self.quotation('evil.com', '+237690000298')
        french.partner_id.lang = 'fr_FR'
        self.visitor(french).action_confirm()
        self.run_jobs()
        self.assertIn('cher client', self.api.sent()[-1][1]['text'])
        # An employee wrote this name: it stays.
        ours = self.quotation('Awa from evil.com', '+237690000299')
        ours.action_confirm()
        self.run_jobs()
        self.assertIn('evil.com', self.api.sent()[-1][1]['text'])

    def test_shop_order_ended_by_odoo(self):
        """The visitor closes the page: a scheduled action confirms the order, as the superuser."""
        if 'website_id' not in self.order._fields:
            self.skipTest('website_sale is not installed')
        website = self.env['website'].search([('company_id', '=', self.company.id)], limit=1)
        order = self.quotation('Prize evil.com', '+237690000005', website_id=website.id)
        order.with_user(self.env.ref('base.user_root')).sudo().action_confirm()
        self.assertTrue(self.logs(order).visitor)
        # A person of the company confirms it: no limit, but still no link.
        second = self.quotation('Prize evil.com', '+237690000005', website_id=website.id)
        second.with_user(self.env.ref('base.user_admin')).action_confirm()
        self.assertFalse(self.logs(second).visitor)
        self.run_jobs()
        for _path, body in self.api.sent():
            self.assertNotIn('evil.com', body['caption'])
        self.assertEqual(len(self.api.sent()), 2)

    def test_who_has_the_group(self):
        field = 'group_ids' if 'group_ids' in self.env.user._fields else 'groups_id'
        seller = self.env['res.users'].create({'name': 'Seller', 'login': 'seller', field: [Command.set([self.env.ref('sales_team.group_sale_salesman').id])]})
        self.assertTrue(seller.has_group('communiktor.group_send'))
        self.assertFalse(self.env['communiktor.log'].with_user(seller).has_access('read'))
        self.order.user_id = seller
        wizard = self.env['communiktor.send'].with_user(seller).with_context(force_report_rendering=True, **self.order.action_communiktor()['context']).create({})
        self.assertEqual(wizard.action_send()['params']['type'], 'success')
        self.assertIn('Sent on', self.order.with_user(seller).communiktor_status)
