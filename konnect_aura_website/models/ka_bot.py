# -*- coding: utf-8 -*-
import re

from odoo import api, fields, models

WORDS = re.compile(r"[^\w\s]+", re.UNICODE)
MAX_QUESTION = 300


def normalize(text):
    """Lower-case, drop punctuation and pad with spaces, so ' kw ' matches whole words only."""
    return ' %s ' % ' '.join(WORDS.sub(' ', (text or '').lower()).split())


class KaBotAnswer(models.Model):
    _name = 'ka.bot.answer'
    _description = 'Website Assistant Answer'
    _order = 'sequence, id'

    name = fields.Char('Question', required=True, translate=True,
                       help="Shown as a suggestion chip when 'Suggest' is ticked.")
    keywords = fields.Char(required=True,
                           help="Comma-separated words or phrases. The answer whose keywords "
                                "best match the visitor's question is returned.")
    answer = fields.Text(required=True, translate=True,
                         help="Use {company} for the company name.")
    link_url = fields.Char('Button link', help="Optional, e.g. /contactus")
    link_label = fields.Char('Button label', translate=True)
    suggest = fields.Boolean(help="Show this question as a quick suggestion in the chat.")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    hit_count = fields.Integer('Times used', readonly=True)

    def _score(self, question):
        self.ensure_one()
        score = 0
        for keyword in (self.keywords or '').split(','):
            keyword = normalize(keyword).strip()
            if keyword and f' {keyword} ' in question:
                # Longer phrases are more specific, so they weigh more.
                score += 1 + len(keyword.split())
        return score

    @api.model
    def _ka_reply(self, question, website):
        question = (question or '').strip()[:MAX_QUESTION]
        company = website.company_id.name or ''
        if not question:
            return {}
        normalized = normalize(question)
        best, best_score = self.browse(), 0
        for record in self.search([]):
            score = record._score(normalized)
            if score > best_score:
                best, best_score = record, score
        if not best:
            self.env['ka.bot.question'].create({'question': question, 'website_id': website.id})
            return {
                'answer': (f"Good question. I don't have a ready answer for that, but the {company} "
                           "team does. Leave your details and we'll reply with a clear answer."),
                'link_url': '/contactus',
                'link_label': 'Ask the team',
                'matched': False,
            }
        best.hit_count += 1
        return {
            'answer': best.answer.replace('{company}', company),
            'link_url': best.link_url or False,
            'link_label': best.link_label or False,
            'matched': True,
        }


class KaBotQuestion(models.Model):
    _name = 'ka.bot.question'
    _description = 'Website Assistant Unanswered Question'
    _order = 'create_date desc'

    question = fields.Char(required=True, readonly=True)
    website_id = fields.Many2one('website', readonly=True)
    done = fields.Boolean('Handled', help="Tick once you have added an answer for it.")
