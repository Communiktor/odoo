import re
import unicodedata

from odoo import api, fields, models

WORDS = ['customer', 'number', 'reference', 'total', 'due', 'date', 'due_date', 'days_late', 'payment_link', 'portal_link', 'company']
# What makes a link in WhatsApp: "evil.com", "https://", "me@evil.com". "J. Dupont" is not one.
LINK = re.compile(r'[/:@]|\.[^\W\d_]')
# "J.B. Kamga" is a name: a space says it, and WhatsApp makes no link of it.
INITIAL = re.compile(r'(?<!\w)([^\W\d_])\.(?=[^\W\d_])')


class CommuniktorRule(models.Model):
    _name = 'communiktor.rule'
    _description = 'Automatic WhatsApp message'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    event = fields.Selection([('invoice', 'New invoice'), ('reminder', 'Late invoice'), ('paid', 'Invoice paid')], required=True, readonly=True)
    enabled = fields.Boolean(string='Sent automatically')
    since = fields.Datetime(readonly=True, help='Invoices that were late before this date get no reminder.')
    days = fields.Char(string='Days after the due date', default='1,7,15')
    text = fields.Text(string='Message', required=True, translate=True)
    pdf = fields.Boolean(string='Attach the PDF')
    line_ids = fields.One2many('communiktor.rule.line', 'rule_id', string='Templates')
    words = fields.Char(compute='_compute_words')
    official = fields.Boolean(compute='_compute_official')

    @api.depends('event')
    def _compute_words(self):
        for rule in self:
            rule.words = ' '.join('{%s}' % word for word in rule._word_list())

    def _word_list(self):
        return WORDS

    @api.depends_context('company')
    def _compute_official(self):
        self.official = self.env.company.sudo().communiktor_number_id.kind == 'official'

    def write(self, vals):
        if vals.get('enabled'):
            self.filtered(lambda rule: not rule.enabled).since = fields.Datetime.now()
        if 'days' in vals:
            vals = {**vals, 'days': ','.join(str(day) for day in reversed(self._read_days(vals['days'])))}
        return super().write(vals)

    @api.model
    def _for(self, event):
        return self.sudo().search([('event', '=', event)], limit=1)

    @api.model
    def _read_days(self, text):
        """:return: the days of the reminders, the last one first"""
        days = {int(day) for day in re.findall(r'\d+', text or '')}
        return sorted((day for day in days if 0 < day <= 365), reverse=True)

    @api.model
    def _replace(self, text, words):
        return re.sub(r'\{(\w+)\}', lambda m: words.get(m[1], m[0]), text or '')

    @api.model
    def _fill(self, text, words):
        """A line whose word is empty is left out: no "Pay here:" without a link."""
        empty = ['{%s}' % word for word, value in words.items() if not value]
        lines = [line for line in (text or '').splitlines() if not any(word in line for word in empty)]
        return self._replace('\n'.join(lines), words).strip()

    @api.model
    def _without_links(self, words):
        """A visitor of the shop chooses the name and the number: the message must not carry their link to somebody else."""
        def plain(text):
            # Wide characters and invisible ones hide a link from us, not from a phone.
            shown = ''.join(c for c in unicodedata.normalize('NFKC', text) if unicodedata.category(c) != 'Cf')
            if not LINK.search(shown):
                return text
            shown = INITIAL.sub(r'\1. ', shown)
            return '' if LINK.search(shown) else shown

        return {
            **words,
            'customer': plain(words.get('customer') or '') or self.env._("dear customer"),
            'reference': plain(words.get('reference') or ''),
        }

    def _line_for(self, number, lang):
        """The template in the language of the customer, or the first one."""
        self.ensure_one()
        lines = self.line_ids.filtered(lambda line: line.template_id.number_id == number)
        code = (lang or '').lower().replace('-', '_')
        return (
            lines.filtered(lambda line: line.template_id.language.lower() == code)[:1]
            or lines.filtered(lambda line: line.template_id.language.lower()[:2] == code[:2])[:1]
            or lines[:1]
        )


class CommuniktorRuleLine(models.Model):
    _name = 'communiktor.rule.line'
    _description = 'Template of an automatic WhatsApp message'

    rule_id = fields.Many2one('communiktor.rule', required=True, index=True, ondelete='cascade')
    template_id = fields.Many2one(
        'communiktor.template', required=True, ondelete='cascade',
        domain="[('number_id.company_id', 'in', allowed_company_ids)]")
    body = fields.Text(related='template_id.body')
    company_id = fields.Many2one(related='template_id.company_id')
    value_ids = fields.One2many('communiktor.rule.value', 'line_id', string='Values')
    words = fields.Char(related='rule_id.words')

    @api.onchange('template_id')
    def _onchange_template_id(self):
        self.value_ids = [(5, 0, 0)] + [(0, 0, values) for values in self._default_values()]

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        for line in lines.filtered(lambda line: not line.value_ids):
            line.value_ids = [(0, 0, values) for values in line._default_values()]
        return lines

    def _default_values(self):
        if not self.template_id:
            return []
        return [{
            'key': field['key'],
            'label': field['label'],
            'required': bool(field.get('required')),
            'value': self.template_id._guess(field['key'], self.rule_id.event or self.env.context.get('default_event')),
        } for field in self.template_id._fields_to_fill()]

    def _texts(self):
        self.ensure_one()
        return {value.key: value.value or '' for value in self.value_ids}


class CommuniktorRuleValue(models.Model):
    _name = 'communiktor.rule.value'
    _description = 'Value of a WhatsApp template'
    _order = 'id'

    line_id = fields.Many2one('communiktor.rule.line', required=True, index=True, ondelete='cascade')
    key = fields.Char(required=True)
    label = fields.Char()
    required = fields.Boolean()
    value = fields.Char()
