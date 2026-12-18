# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request


class KaBotController(http.Controller):

    @http.route('/ka/bot/ask', type='jsonrpc', auth='public', methods=['POST'], website=True, csrf=False)
    def ask(self, question=None, **kwargs):
        if not isinstance(question, str):
            return {}
        # Odoo 20 puts the current website in the context (website_id, or host_id on non-website routes).
        context = request.env.context
        Website = request.env['website'].sudo()
        website_id = context.get('website_id') or context.get('host_id')
        website = Website.browse(website_id).exists() if website_id else Website
        website = website or Website.search([], limit=1)
        return request.env['ka.bot.answer'].sudo()._ka_reply(question, website)
