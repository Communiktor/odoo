from odoo.tests import HttpCase, tagged

from odoo.addons.communiktor.tests.common import FakeApi


@tagged('post_install', '-at_install')
class TestCommuniktorSale(HttpCase):

    def setUp(self):
        super().setUp()
        self.api = FakeApi().install(self)
        self.company = self.env.company
        self.company.communiktor_key = 'test-key'
        self.company._communiktor_sync()
        self.company.communiktor_number_id = self.env['communiktor.number'].search([('uuid', '=', 'LINKED1'), ('company_id', '=', self.company.id)])
        self.api.requests.clear()
        self.env['communiktor.rule'].search([('event', 'in', ('quotation', 'order'))]).enabled = True
        customer = self.env['res.partner'].create({'name': 'Awa Ndiaye', 'phone': '+237690000005'})
        product = self.env['product.product'].create({'name': 'Installation', 'list_price': 25000, 'type': 'service'})
        self.order = self.env['sale.order'].create({'partner_id': customer.id, 'order_line': [(0, 0, {'product_id': product.id, 'product_uom_qty': 1})]})

    def test_quotation_then_order(self):
        self.order.action_quotation_sent()
        self.env['communiktor.log'].sudo().with_context(force_report_rendering=True)._run()
        self.order.action_confirm()
        self.env['communiktor.log'].sudo().with_context(force_report_rendering=True)._run()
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
