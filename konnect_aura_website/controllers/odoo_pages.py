# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request

from .odoo_content import APPS, INDUSTRIES, SERVICES


def _sitemap(env, rule, qs):
    urls = ['/odoo', '/odoo/industries']
    urls += ['/odoo/apps/%s' % s for s in APPS] + ['/odoo/services/%s' % s for s in SERVICES]
    for url in urls:
        if not qs or qs.lower() in url:
            yield {'loc': url}


class KaOdooPages(http.Controller):

    def _render(self, template, **values):
        values.update(apps=APPS, services=SERVICES)
        return request.render('konnect_aura_website.%s' % template, values)

    @http.route('/odoo', type='http', auth='public', website=True, sitemap=_sitemap)
    def overview(self, **kw):
        return self._render('odoo_overview')

    @http.route('/odoo/industries', type='http', auth='public', website=True, sitemap=False)
    def industries(self, **kw):
        return self._render('odoo_industries', industries=INDUSTRIES)

    @http.route('/odoo/apps/<string:slug>', type='http', auth='public', website=True, sitemap=False)
    def app(self, slug, **kw):
        if slug not in APPS:
            raise request.not_found()
        keys = ('name', 'icon', 'title', 'accent', 'summary', 'shot', 'about', 'items', 'decide', 'questions')
        return self._render('odoo_app', slug=slug, page=dict(zip(keys, APPS[slug])))

    @http.route('/odoo/services/<string:slug>', type='http', auth='public', website=True, sitemap=False)
    def service(self, slug, **kw):
        if slug not in SERVICES:
            raise request.not_found()
        keys = ('name', 'icon', 'accent', 'summary', 'about', 'steps', 'effort', 'why')
        return self._render('odoo_service', slug=slug, page=dict(zip(keys, SERVICES[slug])))
