from urllib.parse import urlsplit

import requests

from odoo import api, models
from odoo.tools.convert import convert_file

URL = 'https://api.communiktor.com'


def is_safe(url):
    """The key and the invoices only travel encrypted. A test API may run on this very machine."""
    try:
        parts = urlsplit(url)
        return parts.scheme == 'https' and bool(parts.hostname) or parts.scheme == 'http' and parts.hostname in ('localhost', '127.0.0.1', '::1')
    except ValueError:
        return False


class CommuniktorApi(models.AbstractModel):
    _name = 'communiktor.api'
    _description = 'Communiktor API'

    @api.model
    def _call(self, company, method, path, data=None):
        """Every answer has the same shape: ok, message, data. A failure is an answer, not an exception."""
        company = company.sudo()
        if not company.communiktor_key:
            return self._answer(False, self.env._("No Communiktor API key"))
        try:
            response = self._request(
                method,
                (company.communiktor_url or URL).rstrip('/') + path,
                headers={'X-API-KEY': company.communiktor_key, 'Accept': 'application/json', 'User-Agent': 'Communiktor-Odoo/1.0.2'},
                **{'params' if method == 'GET' else 'json': data},
            )
            answer = response.json()
        except (requests.RequestException, ValueError):
            return self._answer(False, self.env._("Communiktor did not answer. Try again in a moment."))
        ok = response.ok and bool(answer.get('success'))
        return self._answer(ok, str(answer.get('message') or 'HTTP %s' % response.status_code), answer.get('data'))

    @api.model
    def _upload(self, company, content, filename, mimetype='application/pdf'):
        """The file goes to Communiktor: this Odoo may be on a computer nobody can reach from the internet.

        :return: an answer, with the link of the file as data
        """
        result = self._call(company, 'POST', '/files', {
            'instance': company.sudo().communiktor_number_id.uuid,
            'filename': filename,
            'size': len(content),
        })
        if not result['ok']:
            return result
        try:
            response = self._request('PUT', result['data']['upload']['url'], data=content, headers={'Content-Type': mimetype}, timeout=(5, 60))
        except requests.RequestException:
            return self._answer(False, self.env._("Communiktor did not answer. Try again in a moment."))
        if not 200 <= response.status_code < 300:
            return self._answer(False, self.env._("The file was refused (HTTP %s).", response.status_code))
        return self._answer(True, '', result['data']['url'])

    @api.model
    def _send(self, company, path, receiver, message, metadata):
        return self._call(company, 'POST', path, {
            'instance': company.sudo().communiktor_number_id.uuid,
            'receiver': receiver,
            'metadata': {'source': 'odoo', **metadata},
            **message,
        })

    @api.model
    def _request(self, method, url, timeout=(5, 20), **kwargs):
        if not is_safe(url):
            raise requests.exceptions.InvalidURL(url)
        # A redirect would take the key to another address.
        return requests.request(method, url, timeout=timeout, allow_redirects=False, **kwargs)

    @api.model
    def _load_access(self, module):
        """Each version gets its own files: Odoo 19 sorts the groups by privilege, and Odoo 20 keeps
        the access rights and the record rules in one new model."""
        names = ['groups_privilege.xml' if 'res.groups.privilege' in self.env else 'groups_category.xml']
        names += ['ir.access.csv'] if 'ir.access' in self.env else ['ir.model.access.csv', 'ir_rules.xml']
        for name in names:
            convert_file(self.env, module, 'security/' + name, {}, mode='init')

    @staticmethod
    def _answer(ok, message, data=None):
        return {'ok': ok, 'message': message, 'data': data}
