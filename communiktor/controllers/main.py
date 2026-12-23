import hashlib
import hmac
import json
import re
import time

from odoo import http
from odoo.http import request


class Communiktor(http.Controller):

    @http.route('/communiktor/webhook/<int:company_id>', type='http', auth='public', methods=['POST'], csrf=False, save_session=False)
    def webhook(self, company_id, **kwargs):
        """Called by Communiktor when a payment link is paid."""
        raw = request.httprequest.get_data()
        company = request.env['res.company'].sudo().browse(company_id).exists()
        signature = re.fullmatch(r't=([0-9]{1,12}),v1=([0-9a-f]{64})', request.httprequest.headers.get('X-Communiktor-Signature', ''))
        secret = company.communiktor_hook_secret if company else ''
        if not secret or not signature or abs(time.time() - int(signature[1])) > 300:
            return self._answer({'message': 'Wrong signature'}, 401)
        expected = hmac.new(secret.encode(), signature[1].encode() + b'.' + raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature[2]):
            return self._answer({'message': 'Wrong signature'}, 401)
        try:
            event = json.loads(raw)
            link = event['data']['link'] if event.get('event') == 'payment.completed' else ''
        except (ValueError, KeyError, TypeError, AttributeError):
            link = ''
        if link:
            # The event only says where to look: the API is asked again before anything is recorded.
            request.env['communiktor.link'].sudo().search([('link', '=', str(link)), ('company_id', '=', company.id)])._check()
        return self._answer({'received': True})

    @staticmethod
    def _answer(data, status=200):
        return request.make_response(json.dumps(data), headers=[('Content-Type', 'application/json')], status=status)
