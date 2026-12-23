import hashlib
import hmac
import json
import time
from datetime import timedelta
from unittest.mock import patch

import requests
from freezegun import freeze_time

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.communiktor.models.communiktor_api import CommuniktorApi

from .common import FakeApi, in_english


@tagged('post_install', '-at_install')
class TestCommuniktor(AccountTestInvoicingCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = in_english(cls.env)
        groups = 'group_ids' if 'group_ids' in cls.env.user._fields else 'groups_id'
        cls.env.user.write({groups: [Command.link(cls.env.ref('base.group_system').id)]})
        cls.company = cls.company_data['company']
        cls.xaf = cls.env.ref('base.XAF')
        cls.eur = cls.env.ref('base.EUR')
        (cls.xaf | cls.eur).active = True
        cls.env['res.lang']._activate_lang('fr_FR')
        cls.customer = cls.env['res.partner'].create({
            'name': 'Awa Ndiaye', 'phone': '690 00 00 05', 'country_id': cls.env.ref('base.cm').id, 'lang': 'en_US'})
        cls.rules = {event: cls.env['communiktor.rule'].search([('event', '=', event)]) for event in ('invoice', 'reminder', 'paid')}

    def setUp(self):
        super().setUp()
        self.api = FakeApi().install(self)
        self.company.sudo().communiktor_key = 'test-key'
        self.assertTrue(self.company._communiktor_sync())
        self.use('LINKED1')

    def person(self, login, *groups):
        field = 'group_ids' if 'group_ids' in self.env.user._fields else 'groups_id'
        return self.env['res.users'].create({
            'name': login, 'login': login, field: [Command.set([self.env.ref(group).id for group in groups])],
            'company_id': self.company.id, 'company_ids': [Command.set([self.company.id])]})

    def notes(self, move):
        return ' '.join(move.message_ids.mapped('body'))

    def use(self, uuid):
        self.company.communiktor_number_id = self.env['communiktor.number'].search([('uuid', '=', uuid), ('company_id', '=', self.company.id)])
        self.company._communiktor_sync()
        self.api.requests.clear()

    def invoice(self, amount=25000, due=30, currency=None, post=True, partner=None):
        today = fields.Date.today()
        move = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': (partner or self.customer).id,
            'invoice_date': today + timedelta(days=min(due, 0)),
            'invoice_date_due': today + timedelta(days=due),
            'invoice_payment_term_id': False,
            'currency_id': (currency or self.xaf).id,
            'invoice_line_ids': [Command.create({'name': 'Installation', 'quantity': 1, 'price_unit': amount, 'tax_ids': []})],
        })
        if post:
            move.action_post()
        return move

    def run_jobs(self):
        # The scheduled action runs as the superuser. Without the context, a test gets the HTML instead of a PDF.
        self.env['communiktor.log'].sudo().with_context(force_report_rendering=True).with_company(self.company)._run()

    def logs(self, move, *states):
        return self.env['communiktor.log'].search([('res_model', '=', 'account.move'), ('res_id', '=', move.id)]).filtered(lambda log: not states or log.state in states)

    # ----------------------------------------------------------------- Account

    def test_account_and_numbers(self):
        numbers = self.env['communiktor.number'].search([('company_id', '=', self.company.id)])
        self.assertEqual(set(numbers.mapped('kind')), {'linked', 'official'})
        self.assertIn('Kmer Shop', self.company.communiktor_account)
        settings = self.env['res.config.settings'].create({'communiktor_phone': '+237 690 00 00 07'})
        settings.execute()
        self.assertEqual(settings.action_communiktor_test()['params']['type'], 'success')
        self.assertEqual(self.api.sent()[-1][1]['receiver'], '237690000007')
        self.assertEqual(self.api.requests[-1][3]['headers']['X-API-KEY'], 'test-key')

    def test_api_address(self):
        for address in ('http://api.communiktor.com', 'http://localhost@evil.test', 'ftp://localhost', 'api.communiktor.com', 'https://'):
            with self.assertRaises(ValidationError):
                self.company.communiktor_url = address
        for address in ('https://api.example.com', 'http://localhost:4010', 'http://127.0.0.1:4010', False):
            self.company.communiktor_url = address
        api = self.env['communiktor.api']
        with patch('requests.request') as asked:
            CommuniktorApi._request(api, 'GET', 'https://api.example.com/account')
            self.assertIs(asked.call_args.kwargs['allow_redirects'], False)
            with self.assertRaises(requests.RequestException):
                CommuniktorApi._request(api, 'GET', 'http://api.example.com/account')
            self.assertEqual(asked.call_count, 1)

    # ---------------------------------------------------------------- Messages

    def test_nothing_leaves_by_default(self):
        move = self.invoice()
        self.run_jobs()
        self.assertFalse(self.logs(move))
        self.assertFalse(self.api.sent())

    def test_invoice_with_pdf_and_link(self):
        self.rules['invoice'].enabled = True
        move = self.invoice()
        self.assertEqual(self.logs(move).state, 'waiting')
        self.assertFalse(self.api.sent())
        self.run_jobs()
        path, body = self.api.sent()[0]
        self.assertEqual(path, '/messages/document')
        self.assertEqual(body['receiver'], '237690000005')
        self.assertEqual(body['metadata']['source'], 'odoo')
        self.assertEqual(body['url'], 'https://files.test/file.pdf')
        self.assertTrue(body['filename'].endswith('.pdf'))
        self.assertIn('Hello Awa Ndiaye, here is your invoice %s' % move.name, body['caption'])
        self.assertIn('https://communiktor.com/pay/LINK', body['caption'])
        upload = next(kwargs for method, _path, _body, kwargs in self.api.requests if method == 'PUT')
        size = next(body['size'] for method, path, body, _kwargs in self.api.requests if path == '/files')
        self.assertEqual(len(upload['data']), size)
        self.assertEqual(self.logs(move).state, 'sent')
        self.assertIn('+237690000005', move.communiktor_status)
        self.assertIn('WhatsApp message sent', ' '.join(move.message_ids.mapped('body')))
        self.run_jobs()
        self.assertEqual(len(self.api.sent()), 1)

    def test_language_and_missing_words(self):
        rule = self.rules['invoice']
        rule.write({'enabled': True, 'pdf': False})
        rule.with_context(lang='fr_FR').text = 'Bonjour {customer}, facture {number}.\nPayer : {payment_link}\n{company}'
        self.customer.lang = 'fr_FR'
        move = self.invoice(currency=self.eur)
        self.run_jobs()
        path, body = self.api.sent()[0]
        self.assertEqual(path, '/messages/text')
        self.assertTrue(body['text'].startswith('Bonjour Awa Ndiaye'))
        # The customer reads French, and the person who follows the invoice English.
        self.assertIn('WhatsApp message sent', ' '.join(move.message_ids.mapped('body')))
        self.assertNotIn('Payer', body['text'])

    def test_who_gets_no_message(self):
        self.rules['invoice'].enabled = True
        off = self.env['res.partner'].create({'name': 'Off', 'phone': '+237690000006', 'communiktor_off': True})
        nobody = self.env['res.partner'].create({'name': 'Nobody'})
        moves = [self.invoice(partner=off), self.invoice(partner=nobody), self.invoice()]
        moves[2].button_draft()
        self.run_jobs()
        self.assertEqual([self.logs(move).state for move in moves], ['canceled', 'failed', 'canceled'])
        self.assertFalse(self.api.sent())
        moves[2].action_post()
        self.run_jobs()
        self.assertEqual(len(self.api.sent()), 1)

    def test_refused_message(self):
        self.rules['invoice'].enabled = True
        self.api.refuse = 'Your message credit is too low'
        move = self.invoice()
        self.run_jobs()
        self.assertEqual(self.logs(move).state, 'failed')
        self.assertIn('credit is too low', move.communiktor_status)

    def test_template(self):
        self.use('OFFICIAL1')
        rule = self.rules['invoice']
        rule.enabled = True
        templates = self.env['communiktor.template'].search([('company_id', '=', self.company.id)])
        self.assertEqual(len(templates), 2)
        rule.line_ids = [Command.create({'template_id': template.id}) for template in templates]
        self.assertEqual(rule.line_ids[0]._texts(), {
            'header_url': '{pdf}', 'header_filename': '{number}.pdf', 'body_1': '{customer}', 'body_2': '{number}', 'button_0': '{payment_link}'})
        self.customer.lang = 'fr_FR'
        move = self.invoice()
        self.run_jobs()
        path, body = self.api.sent()[0]
        self.assertEqual((path, body['template'], body['language']), ('/messages/template', 'invoice_ready', 'fr'))
        self.assertEqual(body['values']['body_1'], 'Awa Ndiaye')
        self.assertEqual(body['values']['header_filename'], '%s.pdf' % move.name.replace('/', '_'))
        self.assertTrue(body['values']['button_0'].startswith('LINK'))

    # --------------------------------------------------------------- Reminders

    def test_reminders(self):
        self.rules['reminder'].write({'enabled': True, 'days': ' 15, 1;7 0 '})
        self.assertEqual(self.rules['reminder'].days, '1,7,15')
        self.rules['reminder'].since = fields.Datetime.now() - timedelta(days=4)
        self.company.partner_id.tz = 'UTC'
        moves = {due: self.invoice(due=-due) for due in (0, 1, 8, 12, 40)}
        today = fields.Date.to_string(fields.Date.today())
        with freeze_time(today + ' 03:00:00'):
            self.run_jobs()
            self.assertFalse(self.api.sent())
        with freeze_time(today + ' 10:00:00'):
            self.run_jobs()
            self.assertEqual({due: self.logs(move).mapped('kind') for due, move in moves.items()}, {
                0: [], 1: ['reminder_1'], 8: ['reminder_7'], 12: [], 40: []})
            self.assertEqual(len(self.api.sent()), 2)
            self.run_jobs()
            self.assertEqual(len(self.api.sent()), 2)

    # ----------------------------------------------------------- Payment links

    def hook(self, link, secret='whsec_test', shift=0):
        body = json.dumps({'event': 'payment.completed', 'data': {'link': link}})
        stamp = int(time.time()) - shift
        signature = hmac.new(secret.encode(), f'{stamp}.{body}'.encode(), hashlib.sha256).hexdigest()
        return self.url_open('/communiktor/webhook/%s' % self.company.id, data=body, headers={
            'Content-Type': 'application/json', 'X-Communiktor-Signature': f't={stamp},v1={signature}'}).status_code

    def test_payment_link(self):
        self.rules['paid'].enabled = True
        move = self.invoice()
        links = self.env['communiktor.link'].sudo()
        url, refusal = links._get_url(move)
        self.assertFalse(refusal)
        self.assertEqual(links._get_url(move)[0], url)
        link = move.communiktor_link_ids
        self.assertEqual(len(link), 1)
        self.assertEqual(self.hook(link.link, secret='wrong'), 401)
        self.assertEqual(self.hook(link.link, shift=4000), 401)
        for stamp in ('9' * 400, '9' * 5000, '\u0661'):
            self.assertEqual(self.url_open('/communiktor/webhook/%s' % self.company.id, data='{}', headers={
                'X-Communiktor-Signature': f't={stamp},v1={"0" * 64}'.encode()}).status_code, 401)
        # An event is not a proof: the API says it is still unpaid.
        self.assertEqual(self.hook(link.link), 200)
        self.assertEqual(move.payment_state, 'not_paid')
        self.api.paid.add(link.link)
        self.assertEqual(self.hook(link.link), 200)
        self.assertEqual(self.hook(link.link), 200)
        self.assertIn(move.payment_state, ('paid', 'in_payment'))
        self.assertEqual(move.amount_residual, 0)
        self.assertEqual(link.payment_id.amount, 25000)
        self.assertEqual(str(link.payment_id.date), '2026-12-01')
        self.run_jobs()
        self.assertEqual([body['metadata']['event'] for _path, body in self.api.sent()], ['paid'])

    def test_lost_event_and_paid_twice(self):
        first, second = self.invoice(), self.invoice()
        for move in (first, second):
            self.env['communiktor.link'].sudo()._get_url(move)
            self.api.paid.add(move.communiktor_link_ids.link)
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=second.ids).create({})._create_payments()
        links = first.communiktor_link_ids | second.communiktor_link_ids
        self.run_jobs()
        self.assertFalse(any(links.mapped('paid_at')))
        links.sudo().next_check = fields.Datetime.now() - timedelta(minutes=1)
        self.run_jobs()
        self.assertTrue(all(links.mapped('paid_at')))
        self.assertTrue(first.communiktor_link_ids.payment_id)
        self.assertFalse(second.communiktor_link_ids.payment_id)
        self.assertIn('already paid', second.communiktor_link_ids.note)

    def pay(self, move, amount=None):
        """The customer opens the link of the invoice, and pays."""
        link = move.communiktor_link_ids
        self.api.paid.add(link.link)
        self.api.amounts[link.link] = amount
        link.sudo().next_check = fields.Datetime.now() - timedelta(minutes=1)
        self.run_jobs()
        self.assertTrue(link.paid_at)
        return link

    def test_payment_keeps_its_currency(self):
        self.company.communiktor_journal_id = self.env['account.journal'].create({
            'name': 'Euros', 'code': 'EURO', 'type': 'bank', 'currency_id': self.eur.id, 'company_id': self.company.id})
        move, changed = self.invoice(), self.invoice()
        for one in (move, changed):
            self.env['communiktor.link'].sudo()._get_url(one)
        payment = self.pay(move).payment_id
        self.assertEqual((payment.amount, payment.currency_id, payment.journal_id), (25000, self.xaf, self.company.communiktor_journal_id))
        self.assertEqual(move.amount_residual, 0)
        changed.button_draft()
        changed.currency_id = self.eur
        changed.action_post()
        link = self.pay(changed)
        self.assertFalse(link.payment_id)
        self.assertIn('could not register', link.note)
        self.assertIn('could not register', self.notes(changed))
        self.assertEqual(changed.payment_state, 'not_paid')

    def test_paid_after_a_change(self):
        draft, canceled, partial = self.invoice(), self.invoice(), self.invoice()
        for move in (draft, canceled, partial):
            self.env['communiktor.link'].sudo()._get_url(move)
        (draft | canceled).button_draft()
        canceled.button_cancel()
        for move in (draft, canceled):
            link = self.pay(move)
            self.assertIn('no longer confirmed', link.note)
            self.assertIn('25000 FCFA', self.notes(move))
            self.assertFalse(link.payment_id)
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=partial.ids).create({'amount': 20000})._create_payments()
        link = self.pay(partial, 25000)
        self.assertEqual(link.payment_id.amount, 5000)
        self.assertIn('the rest is not registered', self.notes(partial))
        self.assertTrue(link.note)

    def test_refused_links(self):
        links = self.env['communiktor.link'].sudo()
        self.assertTrue(links._get_url(self.invoice(amount=50))[1])
        self.assertTrue(links._get_url(self.invoice(currency=self.eur))[1])
        self.assertTrue(links._get_url(self.invoice(post=False))[1])

    def test_payment_by_hand(self):
        self.rules['paid'].enabled = True
        move = self.invoice()
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=move.ids).create({})._create_payments()
        self.run_jobs()
        self.assertEqual([body['metadata']['event'] for _path, body in self.api.sent()], ['paid'])

    # --------------------------------------------------------------- By hand

    def test_wizard(self):
        move = self.invoice()
        wizard = self.env['communiktor.send'].with_context(**move.action_communiktor()['context']).create({})
        self.assertEqual(wizard.phone, '+237690000005')
        self.assertIn('{payment_link}', wizard.text)
        wizard.write({'phone': '6 90 00 00 09', 'pdf': False, 'text': 'Bonjour {customer}, {payment_link}'})
        wizard.action_send()
        path, body = self.api.sent()[0]
        self.assertEqual((path, body['receiver']), ('/messages/text', '237690000009'))
        self.assertTrue(body['text'].startswith('Bonjour Awa Ndiaye, https://communiktor.com/pay/'))
        self.assertEqual(self.logs(move).kind, 'manual')
        self.api.refuse = 'No credit'
        shown = wizard.action_send()['params']
        self.assertEqual(shown['type'], 'danger')
        self.assertIn('No credit', shown['message'])
        # The message may have left all the same: the link and the failure are kept.
        self.assertEqual(self.logs(move, 'failed').detail, 'No credit')
        self.assertIn('No credit', self.notes(move))
        self.assertTrue(move.communiktor_link_ids)
        with self.assertRaises(UserError):
            wizard.write({'phone': '12'})
            wizard.action_send()

    def test_wizard_partner(self):
        wizard = self.env['communiktor.send'].with_context(**self.customer.action_communiktor()['context']).create({'text': 'Hello'})
        wizard.action_send()
        self.assertEqual(self.api.sent()[0][1]['text'], 'Hello')

    def test_rights(self):
        move = self.invoice()
        self.env['communiktor.link'].sudo()._get_url(move)
        values = {'res_model': 'account.move', 'res_id': move.id, 'phone': '+237690000005', 'text': 'x'}
        reader, sender = self.person('reader', 'base.group_user'), self.person('sender', 'communiktor.group_send')
        with self.assertRaises(AccessError):
            self.company.with_user(reader).read(['communiktor_key'])
        with self.assertRaises(AccessError):
            self.env['communiktor.send'].with_user(reader).create({**values, 'res_model': 'res.partner', 'res_id': self.customer.id})
        for user in (reader, sender):
            with self.assertRaises(AccessError):
                self.env['communiktor.link'].with_user(user).search([]).mapped('url')
        # The group sends what its user can read, and nothing else.
        wizard = self.env['communiktor.send'].with_user(sender).create(values)
        with self.assertRaises(AccessError):
            wizard.action_send()
        self.assertFalse(self.api.sent())

    def test_who_has_the_group(self):
        invoicing = self.person('invoicing', 'account.group_account_invoice')
        self.assertTrue(invoicing.has_group('communiktor.group_send'))
        move = self.invoice()
        self.env['communiktor.link'].sudo()._get_url(move)
        self.assertTrue(self.env['communiktor.link'].with_user(invoicing).search([('move_id', '=', move.id)]).url)
        wizard = self.env['communiktor.send'].with_user(invoicing).with_context(**move.action_communiktor()['context']).create({'way': 'text', 'pdf': False})
        self.assertEqual(wizard.action_send()['params']['type'], 'success')
        self.assertEqual(len(self.api.sent()), 1)

    def test_message_of_somebody_else(self):
        first, second = self.person('first', 'account.group_account_invoice'), self.person('second', 'account.group_account_invoice')
        wizard = self.env['communiktor.send'].with_user(first).with_context(**self.invoice().action_communiktor()['context']).create({})
        self.assertTrue(wizard.read(['text', 'phone']))
        wizard.phone = '+237690000008'
        self.env.flush_all()
        self.env.invalidate_all()
        other = wizard.with_user(second)
        self.assertFalse(other.search([('id', '=', wizard.id)]))
        for attack in (lambda: other.read(['text', 'phone']), lambda: other.write({'phone': '+237690000009'}), other.action_send, other.unlink):
            with self.assertRaises(AccessError):
                attack()
        self.assertFalse(self.api.sent())

    def test_document_that_does_not_exist(self):
        for model, res_id in (('res.partner', 99999999), ('res.partner', 0), ('account.move', 99999999), ('res.users', self.env.uid), ('nothing', 1)):
            wizard = self.env['communiktor.send'].create({'res_model': model, 'res_id': res_id, 'phone': '+237690000005', 'text': 'x'})
            with self.assertRaises(UserError):
                wizard.action_send()
        self.assertFalse(self.api.sent())

    def test_templates_of_another_company(self):
        self.use('OFFICIAL1')
        rule = self.rules['invoice']
        rule.line_ids = [Command.create({'template_id': template.id}) for template in self.company.communiktor_number_id.template_ids]
        lines = rule.line_ids
        stranger = self.person('stranger', 'account.group_account_invoice')
        self.assertEqual(self.env['communiktor.rule.line'].with_user(stranger).search([]), lines)
        elsewhere = self.env['res.company'].create({'name': 'Elsewhere'})
        stranger.write({'company_ids': [Command.set(elsewhere.ids)], 'company_id': elsewhere.id})
        self.env.invalidate_all()
        for model, records in (('communiktor.rule.line', lines), ('communiktor.rule.value', lines.value_ids)):
            self.assertTrue(records)
            theirs = self.env[model].with_user(stranger).with_company(elsewhere)
            self.assertFalse(theirs.search([]))
            with self.assertRaises(AccessError):
                theirs.browse(records.ids).read()
        # A template chosen by hand must be one of the number that sends.
        self.use('LINKED1')
        wizard = self.env['communiktor.send'].create({
            'res_model': 'account.move', 'res_id': self.invoice().id, 'phone': '+237690000005', 'way': 'template', 'line_id': lines[0].id})
        with self.assertRaises(UserError):
            wizard.action_send()
        self.assertFalse(self.api.sent())
