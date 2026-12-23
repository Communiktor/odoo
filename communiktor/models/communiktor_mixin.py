from odoo import fields, models
from odoo.tools import plaintext2html


class CommuniktorMixin(models.AbstractModel):
    """A document that can leave on WhatsApp: an invoice, a quotation, an order."""
    _name = 'communiktor.mixin'
    _description = 'Document sent on WhatsApp'

    communiktor_status = fields.Char(string='WhatsApp', compute='_compute_communiktor_status')

    def _compute_communiktor_status(self):
        logs = self.env['communiktor.log'].sudo().search([
            ('res_model', '=', self._name), ('res_id', 'in', self.ids), ('state', '!=', 'canceled'),
        ], order='id desc')
        last = {}
        for log in logs:
            last.setdefault(log.res_id, log)
        for document in self:
            log = last.get(document._origin.id)
            document.communiktor_status = log._sentence() if log else False

    # ---------------------------------------------------- What a document says

    def _communiktor_event(self):
        """:return: the message that suits the document best now, or False"""
        return False

    def _communiktor_wanted(self, event):
        """:return: does the message still make sense?"""
        return False

    def _communiktor_words(self, lang):
        """:return: the words of the messages, without the payment link"""
        return {}

    def _communiktor_pdf(self):
        """:return: (filename, content), or False"""
        return False

    def _communiktor_reader_lang(self):
        """The scheduled action writes its notes in the language of the person who follows the document."""
        self.ensure_one()
        document = self.sudo()
        follower = document[document._communiktor_user_field()] or document.create_uid
        return follower.lang or document.company_id.partner_id.lang or 'en_US'

    def _communiktor_user_field(self):
        return 'user_id'

    # ------------------------------------------------------------------- Sending

    def _communiktor_queue(self, event, kind=None):
        """A message leaves after the transaction, once per document: nothing goes out when Odoo rolls back."""
        rule = self.env['communiktor.rule']._for(event)
        documents = self.filtered(lambda document: document.company_id.sudo()._communiktor_ready())
        if not rule.enabled or not documents:
            return self.env['communiktor.log']
        return self.env['communiktor.log'].sudo()._plan(documents, kind or event)

    def _communiktor_send(self, event, phone, name, text=None, pdf=None, line=None):
        """Sends one message about this document, now.

        :param text: a text with words, instead of the one of the rule
        :param line: the template to use, for a number of the official API
        :return: (ok, message, text)
        """
        self.ensure_one()
        lang = self.partner_id._communiktor_lang()
        document = self.with_context(lang=lang).with_company(self.company_id)
        company = document.company_id
        api = self.env['communiktor.api']
        rules = self.env['communiktor.rule']
        words = {**document._communiktor_words(lang), 'customer': name}
        asked = ' '.join(line._texts().values()) if line else (text or '')

        words['payment_link'] = ''
        if '{payment_link}' in asked:
            url, refusal = self.env['communiktor.link'].sudo()._get_url(document)
            if refusal and line:
                # A template cannot leave a line out.
                return False, refusal, ''
            words['payment_link'] = url
        if '{pdf}' in asked if line else pdf:
            file = document._communiktor_pdf()
            if not file:
                return False, self.env._("Odoo could not make the PDF."), ''
            upload = api._upload(company, file[1], file[0])
            if not upload['ok']:
                return False, upload['message'], ''
            words['pdf'] = upload['data']

        metadata = {'event': event, 'document': document.display_name}
        if line:
            template = line.template_id
            values = template._values(line._texts(), words)
            result = api._send(company, '/messages/template', phone, {'template': template.name, 'language': template.language, 'values': values}, metadata)
            return result['ok'], result['message'], template._preview(values)
        body = rules._fill(text, words)
        if pdf:
            result = api._send(company, '/messages/document', phone, {'url': words['pdf'], 'filename': file[0], 'caption': body}, metadata)
        elif body:
            result = api._send(company, '/messages/text', phone, {'text': body}, metadata)
        else:
            return False, self.env._("The message is empty."), ''
        return result['ok'], result['message'], body

    def _communiktor_note(self, title, text=''):
        """Keeps a trace in the discussion of the document."""
        self.ensure_one()
        self._communiktor_note_on(self, title, text)

    def _communiktor_note_on(self, record, title, text=''):
        body = plaintext2html(title + ('\n\n' + text if text else ''))
        record.sudo().message_post(body=body, message_type='notification', subtype_xmlid='mail.mt_note')

    def action_communiktor(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Send on WhatsApp"),
            'res_model': 'communiktor.send',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_res_model': self._name, 'default_res_id': self.id},
        }
