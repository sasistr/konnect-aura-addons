# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request


class KaBotController(http.Controller):

    @http.route('/ka/bot/ask', type='json', auth='public', methods=['POST'], website=True, csrf=False)
    def ask(self, question=None, **kwargs):
        if not isinstance(question, str):
            return {}
        website = request.website or request.env['website'].sudo().search([], limit=1)
        return request.env['ka.bot.answer'].sudo()._ka_reply(question, website)
