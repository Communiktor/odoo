import re

from odoo import api, fields, models

# A first guess from the words before the variable: "Hello {{1}}" is a name.
GUESSES = [
    (r'(bonjour|bonsoir|salut|hello|hi|dear|hola|ol[áa]|cher|ch[èe]re|client|monsieur|madame)$', '{customer}'),
    (r'(facture|invoice|factura|fatura|devis|quote|quotation|commande|order|pedido|n°|no\.?|#)$', '{number}'),
    (r'(reste|due|remaining|solde|balance)\s*:?$', '{due}'),
    (r'(total|montant|amount|de|of|importe|valor)\s*:?$', '{total}'),
    (r'(avant le|depuis le|échéance|before|since|by|on)\s*:?$', '{due_date}'),
    (r'(chez|at|from)$', '{company}'),
]


class CommuniktorTemplate(models.Model):
    _name = 'communiktor.template'
    _description = 'WhatsApp template approved by Meta'
    _order = 'name, language'

    name = fields.Char(required=True)
    language = fields.Char(required=True)
    body = fields.Text()
    data = fields.Json()
    number_id = fields.Many2one('communiktor.number', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='number_id.company_id', store=True)

    @api.depends('name', 'language')
    def _compute_display_name(self):
        for template in self:
            template.display_name = f'{template.name} ({template.language})'

    @api.model
    def _sync(self, number, templates):
        known = {(template.name, template.language): template for template in number.template_ids}
        for one in templates:
            values = {'body': one.get('body') or '', 'data': {key: one.get(key) for key in ('fields', 'header', 'buttons')}}
            template = known.pop((one['template'], one['language']), None)
            if template:
                template.write(values)
            else:
                self.create({**values, 'name': one['template'], 'language': one['language'], 'number_id': number.id})
        for template in known.values():
            template.unlink()

    def _fields_to_fill(self):
        self.ensure_one()
        return (self.data or {}).get('fields') or []

    def _guess(self, key, event):
        """The word that probably fills a place of the template."""
        self.ensure_one()
        if key == 'header_url':
            header = (self.data or {}).get('header') or {}
            return '{pdf}' if header.get('type') == 'document' else ''
        if key == 'header_filename':
            return '{number}.pdf'
        if key.startswith('button_'):
            return '{payment_link}' if event in ('invoice', 'reminder') else ''
        if not key.startswith('body_'):
            return ''
        before = (self.body or '').split('{{%s}}' % key[5:])[0].split('}}')[-1].strip()
        return next((word for pattern, word in GUESSES if re.search(pattern, before, re.IGNORECASE)), '')

    def _starts(self):
        """The start of the address of each button, already in the template."""
        self.ensure_one()
        buttons = (self.data or {}).get('buttons') or []
        return {
            'button_%s' % button['index']: button['url'].split('{{')[0]
            for button in buttons if button.get('takesValue') and button.get('url')
        }

    def _values(self, texts, words):
        """:return: the values of the template, as the API takes them"""
        self.ensure_one()
        starts = self._starts()
        values = {}
        for field in self._fields_to_fill():
            key = field['key']
            # WhatsApp refuses a value with line breaks or many spaces, and an empty one.
            value = ' '.join(self.env['communiktor.rule']._replace(texts.get(key) or '', words).split())
            if key == 'header_filename':
                value = value.replace('/', '_')
            start = starts.get(key)
            if start and value.startswith(start) and len(value) > len(start):
                value = value[len(start):]
            if value or key != 'header_filename':
                values[key] = value or '-'
        return values

    def _preview(self, values):
        self.ensure_one()
        return re.sub(r'\{\{(\w+)\}\}', lambda m: values.get('body_%s' % m[1], m[0]), self.body or '')
