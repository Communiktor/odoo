import json
from unittest.mock import patch


class Answer:
    def __init__(self, data=None, status=200, message='OK'):
        self.status_code = status
        self.ok = status < 300
        self._json = {'success': self.ok, 'code': status, 'message': message, 'data': data}

    def json(self):
        return json.loads(json.dumps(self._json))


TEMPLATES = [{
    'template': 'invoice_ready', 'language': language, 'body': body,
    'header': {'type': 'document'},
    'fields': [
        {'key': 'header_url', 'label': 'Document', 'required': True},
        {'key': 'header_filename', 'label': 'File name', 'required': False},
        {'key': 'body_1', 'label': 'Value 1', 'required': True},
        {'key': 'body_2', 'label': 'Value 2', 'required': True},
        {'key': 'button_0', 'label': 'Button', 'required': True},
    ],
    'buttons': [{'index': 0, 'type': 'url', 'url': 'https://communiktor.com/pay/{{1}}', 'takesValue': True}],
} for language, body in (('fr', 'Bonjour {{1}}, voici votre facture {{2}}.'), ('en', 'Hello {{1}}, here is your invoice {{2}}.'))]


def in_english(env):
    """The notes are written in the language of the reader: the tests look for the English words, whatever the database speaks."""
    env['res.lang']._activate_lang('en_US')
    (env['res.users'].sudo().with_context(active_test=False).search([]).partner_id | env['res.company'].sudo().search([]).partner_id).lang = 'en_US'
    return env(context={**env.context, 'lang': 'en_US'})


class FakeApi:
    """What api.communiktor.com answers, and everything it was asked."""

    def __init__(self):
        self.requests = []
        self.paid = set()
        self.amounts = {}
        self.refuse = None

    def __call__(self, api, method, url, timeout=None, **kwargs):
        path = url.replace('https://api.communiktor.com', '')
        body = kwargs.get('json') or kwargs.get('params') or {}
        self.requests.append((method, path, body, kwargs))
        if path == '/account':
            return Answer({'team': 'Kmer Shop', 'credit': {'balance': 12500}, 'paymentLinks': True})
        if path == '/instances':
            return Answer({'instances': [
                {'instance': 'LINKED1', 'name': 'Boutique', 'phone': '237690000001', 'type': 'linked'},
                {'instance': 'OFFICIAL1', 'name': 'Boutique officielle', 'phone': '237690000002', 'type': 'official'}]})
        if path == '/templates':
            return Answer({'templates': TEMPLATES})
        if path == '/files':
            return Answer({'upload': {'url': 'https://files.test/up'}, 'url': 'https://files.test/file.pdf'}, 201)
        if path == '/webhooks':
            return Answer({'webhook': 'hook1', 'secret': 'whsec_test'})
        if path == '/payment-links' and method == 'POST':
            link = 'link%s' % len(self.requests)
            return Answer({'link': link, 'code': link.upper(), 'url': 'https://communiktor.com/pay/' + link.upper(), 'expiresAt': '2099-01-01T00:00:00.000Z'})
        if path == '/payment-links':
            paid = body['link'] in self.paid
            return Answer({'status': 'paid' if paid else 'pending', 'code': body['link'].upper(), 'paidAt': '2026-12-01T10:00:00.000Z' if paid else None,
                           'amount': self.amounts.get(body['link'])})
        if self.refuse and path.startswith('/messages'):
            return Answer(None, 402, self.refuse)
        return Answer({})

    def sent(self):
        return [(path, body) for method, path, body, _kwargs in self.requests if path.startswith('/messages')]

    def install(self, case):
        fake = self
        patcher = patch.object(case.env.registry['communiktor.api'], '_request', lambda api, method, url, **kwargs: fake(api, method, url, **kwargs))
        patcher.start()
        case.addCleanup(patcher.stop)
        return self
