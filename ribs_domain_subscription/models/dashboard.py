import calendar
from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

from .subscription_domain import BILLABLE_PAYMENT

DOMAIN_MODEL = "subscription.domain"
SUB_MODEL = "sale.subscription"
MOVE_MODEL = "account.move"
# domains are sent to the browser as JSON, so dates must be strings
_ds = fields.Date.to_string


class SubscriptionDomainDashboard(models.AbstractModel):
    """Data provider for the Domain & Hosting dashboard (OWL client action).

    Every tile / chart segment / table row carries the model + domain it was
    computed from, so a click in the UI opens exactly the counted records."""

    _name = "subscription.domain.dashboard"
    _description = "Domain & Hosting Dashboard"

    # ------------------------------------------------------------- helpers
    def _sel(self, fname):
        return dict(self.env[DOMAIN_MODEL]._fields[fname]._description_selection(self.env))

    @api.model
    def _base_domain(self, f):
        f = f or {}
        d = []
        if f.get("partner_id"):
            d.append(("partner_id", "=", int(f["partner_id"])))
        if f.get("registrar_id"):
            rid = int(f["registrar_id"])
            d.append(("registrar_id", "=", rid if rid > 0 else False))
        if f.get("hosting_provider_id"):
            hid = int(f["hosting_provider_id"])
            d.append(("hosting_provider_id", "=", hid if hid > 0 else False))
        for key in ("service_type", "record_status", "domain_type", "payment_status"):
            if f.get(key):
                d.append((key, "=", f[key]))
        year = f.get("year")
        if year:
            year = int(year)
            month = int(f["month"]) if f.get("month") else False
            if month:
                start = date(year, month, 1)
                end = date(year, month, calendar.monthrange(year, month)[1])
            else:
                start, end = date(year, 1, 1), date(year, 12, 31)
            d += [("next_renewal_date", ">=", _ds(start)), ("next_renewal_date", "<=", _ds(end))]
        return d

    def _count_tile(self, key, label, icon, cls, base, extra, model=DOMAIN_MODEL, money_field=None):
        dom = base + extra
        Model = self.env[model]
        if money_field:
            value = Model._read_group(dom, [], [f"{money_field}:sum"])[0][0] or 0.0
        else:
            value = Model.search_count(dom)
        return {
            "key": key, "label": label, "icon": icon, "cls": cls, "value": value,
            "money": bool(money_field), "model": model, "domain": dom,
        }

    def _group_chart(self, cid, title, icon, ctype, base, fname, empty_label, limit=None,
                     measure="count", model=DOMAIN_MODEL, wide=False):
        Model = self.env[model]
        field = Model._fields[fname]
        rows = Model._read_group(base, [fname], ["__count", "annual_price:sum"] if model == DOMAIN_MODEL else ["__count"])
        sel = dict(field._description_selection(self.env)) if field.type == "selection" else {}
        items = []
        for row in rows:
            key, count = row[0], row[1]
            amount = row[2] if len(row) > 2 else 0.0
            if field.type == "many2one":
                label = key.display_name if key else empty_label
                val = key.id if key else False
            else:
                label = sel.get(key, empty_label) if key else empty_label
                val = key or False
            items.append({
                "label": label,
                "value": (amount or 0.0) if measure == "amount" else count,
                "domain": base + [(fname, "=", val)],
            })
        items.sort(key=lambda i: i["value"], reverse=True)
        if limit:
            items = items[:limit]
        return {
            "id": cid, "title": title, "icon": icon, "type": ctype, "model": model, "wide": wide,
            "money": measure == "amount",
            "labels": [i["label"] for i in items],
            "data": [i["value"] for i in items],
            "domains": [i["domain"] for i in items],
        }

    def _renewal_timeline(self, base):
        """Overdue + next 12 months: number of renewals and their value."""
        Domain = self.env[DOMAIN_MODEL]
        today = fields.Date.context_today(self)
        active = base + [("record_status", "=", "active")]
        labels, counts, amounts, domains = [], [], [], []
        overdue = active + [("next_renewal_date", "<", _ds(today))]
        res = Domain._read_group(overdue, [], ["__count", "annual_price:sum"])[0]
        labels.append(self.env._("Overdue"))
        counts.append(res[0])
        amounts.append(res[1] or 0.0)
        domains.append(overdue)
        first = today.replace(day=1)
        for i in range(12):
            start = first + relativedelta(months=i)
            end = start + relativedelta(months=1, days=-1)
            if i == 0:
                start = today
            dom = active + [("next_renewal_date", ">=", _ds(start)), ("next_renewal_date", "<=", _ds(end))]
            res = Domain._read_group(dom, [], ["__count", "annual_price:sum"])[0]
            labels.append(start.strftime("%b %Y"))
            counts.append(res[0])
            amounts.append(res[1] or 0.0)
            domains.append(dom)
        return {
            "id": "timeline", "title": self.env._("Renewals — Overdue & Next 12 Months"),
            "icon": "calendar_today", "type": "combo", "model": DOMAIN_MODEL, "wide": True,
            "money": False, "labels": labels, "data": counts, "amounts": amounts, "domains": domains,
        }

    # ------------------------------------------------------------- API
    @api.model
    def get_filter_data(self):
        Domain = self.env[DOMAIN_MODEL]

        def m2o(fname, none_label=None):
            out = [{"id": r.id, "name": r.display_name}
                   for r, in Domain._read_group([(fname, "!=", False)], [fname]) if r]
            out.sort(key=lambda x: (x["name"] or "").lower())
            # id -1 = "not recorded" (filters on field = False)
            if none_label and Domain.search_count([(fname, "=", False)]):
                out.append({"id": -1, "name": none_label})
            return out

        years = sorted({d.year for d, in Domain._read_group(
            [("next_renewal_date", "!=", False)], ["next_renewal_date:year"]) if d})

        def sel(fname):
            return [{"id": k, "name": v} for k, v in self._sel(fname).items()]

        return {
            "customers": m2o("partner_id"),
            "registrars": m2o("registrar_id", self.env._("Not recorded")),
            "hosting": m2o("hosting_provider_id", self.env._("Not recorded")),
            "services": sel("service_type"),
            "record_status": sel("record_status"),
            "payment_status": sel("payment_status"),
            "domain_types": sel("domain_type"),
            "years": [{"value": str(y), "label": str(y)} for y in years],
            "months": [{"value": str(i), "label": calendar.month_name[i]} for i in range(1, 13)],
            "currency_symbol": self.env.company.currency_id.symbol or self.env.company.currency_id.name,
        }

    @api.model
    def get_dashboard_data(self, filters=None):
        f = filters or {}
        base = self._base_domain(f)
        Domain = self.env[DOMAIN_MODEL]
        _ = self.env._
        today = fields.Date.context_today(self)
        active = [("record_status", "=", "active")]

        # ---------------- KPI sections
        portfolio = [
            self._count_tile("total", _("Total Domains"), "public", "ddb-kpi-sales", base, []),
            self._count_tile("main", _("Main Domains"), "account_tree", "ddb-kpi-salary", base, [("domain_type", "=", "main")]),
            self._count_tile("sub", _("Subdomains"), "fork_right", "ddb-kpi-gp", base, [("domain_type", "=", "sub")]),
            self._count_tile("active", _("Active Records"), "check_circle", "ddb-kpi-net", base, active),
            self._count_tile("removal", _("Marked for Removal"), "delete", "ddb-kpi-cogs", base, [("record_status", "=", "removal")]),
            self._count_tile("dropped", _("Dropped from List"), "remove_circle", "ddb-kpi-expense", base, [("record_status", "=", "dropped")]),
        ]
        partner_ids = [p.id for p, in Domain._read_group(base + [("partner_id", "!=", False)], ["partner_id"])]
        portfolio.append({
            "key": "customers", "label": _("Customers"), "icon": "group", "cls": "ddb-kpi-salary",
            "value": len(partner_ids), "money": False, "model": "res.partner",
            "domain": [("id", "in", partner_ids)],
        })
        sub_base = [("domain_ids", "!=", False)]
        if f.get("partner_id"):
            sub_base.append(("partner_id", "=", int(f["partner_id"])))
        if any(f.get(k) for k in ("registrar_id", "hosting_provider_id", "service_type", "record_status", "domain_type", "payment_status", "year")):
            sub_ids = Domain.search(base + [("subscription_id", "!=", False)]).subscription_id.ids
            sub_base = [("id", "in", sub_ids)]
        portfolio.append(self._count_tile(
            "subs", _("Active Subscriptions"), "autorenew", "ddb-kpi-net", sub_base,
            [("stage_id.type", "=", "in_progress")], model=SUB_MODEL))

        renewal = [
            self._count_tile("overdue", _("Overdue"), "warning", "ddb-kpi-cogs", base, active + [("renewal_status", "=", "overdue")]),
            self._count_tile("due_30", _("Due in 30 Days"), "hourglass_top", "ddb-kpi-expense", base, active + [("renewal_status", "=", "due_30")]),
            self._count_tile("due_90", _("Due in 90 Days"), "hourglass_empty", "ddb-kpi-salary", base, active + [("renewal_status", "=", "due_90")]),
            self._count_tile("ren_active", _("Renewal OK (> 90 days)"), "event_available", "ddb-kpi-net", base, active + [("renewal_status", "=", "active")]),
            self._count_tile("no_date", _("No Renewal Date"), "help", "ddb-kpi-gp", base, active + [("renewal_status", "=", "no_date")]),
            self._count_tile("to_renew", _("Subscriptions To Renew"), "notifications", "ddb-kpi-sales", sub_base, [("to_renew", "=", True)], model=SUB_MODEL),
        ]

        priced = [("annual_price", "!=", 0)]
        billing = [
            self._count_tile("value_all", _("Annual Value (All Priced)"), "payments", "ddb-kpi-sales", base, priced, money_field="annual_price"),
            self._count_tile("value_paid", _("Paid — Annual Value"), "check", "ddb-kpi-net", base, priced + [("payment_status", "=", "paid")], money_field="annual_price"),
            self._count_tile("value_unpaid", _("Not Paid / Pending Value"), "schedule", "ddb-kpi-cogs", base, priced + [("payment_status", "in", ("not_paid", "awaiting", "pending", "check"))], money_field="annual_price"),
            self._count_tile("value_due90", _("Renewing in 90 Days — Value"), "show_chart", "ddb-kpi-expense", base,
                             active + priced + [("next_renewal_date", ">=", _ds(today)), ("next_renewal_date", "<=", _ds(today + relativedelta(days=90)))], money_field="annual_price"),
            self._count_tile("recurring", _("Recurring Billing (Subscriptions)"), "repeat", "ddb-kpi-salary", sub_base,
                             [("stage_id.type", "=", "in_progress")], model=SUB_MODEL, money_field="recurring_total"),
        ]
        sub_ids_all = self.env[SUB_MODEL].search(sub_base).ids
        inv_base = [("subscription_id", "in", sub_ids_all), ("move_type", "=", "out_invoice")]
        billing += [
            self._count_tile("inv_draft", _("Draft Renewal Invoices"), "description", "ddb-kpi-gp", inv_base,
                             [("state", "=", "draft")], model=MOVE_MODEL, money_field="amount_total"),
            self._count_tile("inv_due", _("Unpaid Renewal Invoices"), "error", "ddb-kpi-cogs", inv_base,
                             [("state", "=", "posted"), ("payment_state", "in", ("not_paid", "partial"))], model=MOVE_MODEL, money_field="amount_residual"),
        ]

        pay_sel = self._sel("payment_status")
        pay_cls = {"paid": "ddb-kpi-net", "free": "ddb-kpi-gp", "not_paid": "ddb-kpi-cogs", "awaiting": "ddb-kpi-expense",
                   "pending": "ddb-kpi-salary", "check": "ddb-kpi-expense", "to_remove": "ddb-kpi-cogs", "not_recorded": "ddb-kpi-sales"}
        pay_icon = {"paid": "check_circle", "free": "card_giftcard", "not_paid": "cancel", "awaiting": "hourglass_top",
                    "pending": "help", "check": "search", "to_remove": "delete", "not_recorded": "assignment"}
        payment = [self._count_tile(f"pay_{k}", v, pay_icon[k], pay_cls[k], base, [("payment_status", "=", k)]) for k, v in pay_sel.items()]

        risk_ids = Domain.search(base + ["|", ("record_status", "in", ("removal", "dropped")), ("payment_status", "=", "to_remove")]).filtered("removal_risk").ids
        quality = [
            self._count_tile("q_registrar", _("Registrar Missing (Main)"), "badge", "ddb-kpi-expense", base, [("domain_type", "=", "main"), ("registrar_id", "=", False)]),
            self._count_tile("q_date", _("Renewal Date Missing (Active Main)"), "event_busy", "ddb-kpi-cogs", base, active + [("domain_type", "=", "main"), ("next_renewal_date", "=", False)]),
            self._count_tile("q_customer", _("Customer Missing"), "person_remove", "ddb-kpi-gp", base, [("partner_id", "=", False)]),
            self._count_tile("q_price", _("Paid but No Price"), "sell", "ddb-kpi-salary", base, [("payment_status", "=", "paid"), ("annual_price", "=", 0)]),
            self._count_tile("q_nosub", _("Active & Billable, No Subscription"), "link_off", "ddb-kpi-sales", base,
                             active + priced + [("payment_status", "in", BILLABLE_PAYMENT), ("subscription_id", "=", False)]),
            {"key": "q_risk", "label": _("Removal Breaks Active Sites"), "icon": "flash_on", "cls": "ddb-kpi-cogs",
             "value": len(risk_ids), "money": False, "model": DOMAIN_MODEL, "domain": [("id", "in", risk_ids)]},
        ]

        sections = [
            {"key": "portfolio", "title": _("Portfolio"), "icon": "public", "tiles": portfolio, "cols": 4},
            {"key": "renewal", "title": _("Renewal Status (Active Records)"), "icon": "calendar_today", "tiles": renewal, "cols": 3},
            {"key": "billing", "title": _("Billing"), "icon": "payments", "tiles": billing, "cols": 4},
            {"key": "payment", "title": _("Payment Status"), "icon": "credit_card", "tiles": payment, "cols": 4},
            {"key": "quality", "title": _("Data Quality & Risks"), "icon": "stethoscope", "tiles": quality, "cols": 3},
        ]

        # ---------------- charts (rows of two)
        renew_chart = self._group_chart("renewal", _("Renewal Status"), "pie_chart", "doughnut", base + active, "renewal_status", _("No Date"))
        pay_chart = self._group_chart("payment", _("Payment Status"), "credit_card", "doughnut", base, "payment_status", _("Not Recorded"))
        timeline = self._renewal_timeline(base)
        value_month = dict(timeline, id="timeline_value", title=_("Renewal Value — Overdue & Next 12 Months"), type="bar",
                           data=timeline["amounts"], money=True, wide=False)
        reg_chart = self._group_chart("registrar", _("Domains by Registrar"), "badge", "hbar", base, "registrar_id", _("Not recorded"))
        host_chart = self._group_chart("hosting", _("Website Hosting Provider"), "dns", "hbar", base, "hosting_provider_id", _("Not recorded"))
        email_chart = self._group_chart("email", _("Email Hosting Provider"), "mail", "doughnut", base, "email_provider_id", _("Not recorded"))
        svc_chart = self._group_chart("service", _("Services"), "inventory_2", "doughnut", base, "service_type", _("Domain Only"))
        rec_chart = self._group_chart("record", _("Record Status"), "flag", "doughnut", base, "record_status", _("Active"))
        type_chart = self._group_chart("dtype", _("Main Domains vs Subdomains"), "account_tree", "doughnut", base, "domain_type", _("Main Domain"))
        top_cnt = self._group_chart("cust_count", _("Top Customers — Number of Domains"), "group", "hbar", base, "partner_id", _("(no customer)"), limit=12)
        top_val = self._group_chart("cust_value", _("Top Customers — Annual Value"), "trophy", "hbar", base + priced, "partner_id", _("(no customer)"), limit=12, measure="amount")
        stage_chart = self._group_chart("stage", _("Subscriptions by Stage"), "autorenew", "doughnut", sub_base, "stage_id", _("No stage"), model=SUB_MODEL)
        pay_value = self._group_chart("pay_value", _("Annual Value by Payment Status"), "bar_chart", "bar", base + priced, "payment_status", _("Not Recorded"), measure="amount")

        chart_rows = [
            [renew_chart, pay_chart],
            [timeline, value_month],
            [svc_chart, rec_chart],
            [reg_chart, host_chart],
            [email_chart, type_chart],
            [top_cnt, top_val],
            [pay_value, stage_chart],
        ]

        # ---------------- tables
        pay_lbl = pay_sel
        ren_lbl = self._sel("renewal_status")

        def dom_row(d):
            return {
                "id": d.id, "name": d.name, "customer": d.partner_id.display_name or "",
                "date": fields.Date.to_string(d.next_renewal_date) if d.next_renewal_date else "",
                "days": d.days_to_renewal if d.next_renewal_date else "",
                "status": d.renewal_status, "status_label": ren_lbl.get(d.renewal_status, ""),
                "payment": d.payment_status, "payment_label": pay_lbl.get(d.payment_status, ""),
                "price": d.annual_price, "registrar": d.registrar_id.name or "",
                "hosting": d.hosting_provider_id.name or "",
            }

        upcoming_dom = base + active + [("renewal_status", "in", ("overdue", "due_30", "due_90"))]
        attention_dom = base + active + [("payment_status", "in", ("not_paid", "awaiting", "pending", "check"))]
        invoice_dom = inv_base + [("state", "!=", "cancel"), "|", ("state", "=", "draft"),
                                  ("payment_state", "in", ("not_paid", "partial"))]
        upcoming = Domain.search(upcoming_dom, order="next_renewal_date asc", limit=25)
        attention = Domain.search(attention_dom, order="annual_price desc, next_renewal_date asc", limit=25)
        risks = []
        for d in Domain.browse(risk_ids):
            deps = d.dependent_domain_ids.filtered(lambda x: x.record_status == "active")
            risks.append({
                "id": d.id, "name": d.name, "customer": d.partner_id.display_name or "",
                "status": dict(self._sel("record_status")).get(d.record_status, ""),
                "dependents": ", ".join(deps.mapped("name")), "count": len(deps),
            })
        invoices = self.env[MOVE_MODEL].search(invoice_dom, order="invoice_date asc", limit=20)
        inv_rows = [{
            "id": m.id, "number": m.name if m.name and m.name != "/" else _("Draft"),
            "customer": m.partner_id.display_name, "date": fields.Date.to_string(m.invoice_date) if m.invoice_date else "",
            "domain": m.subscription_id.description or m.subscription_id.display_name,
            "state": dict(m._fields["state"]._description_selection(self.env)).get(m.state, ""),
            "amount": m.amount_residual if m.state == "posted" else m.amount_total,
        } for m in invoices]

        # Multi-company: records are only visible for the companies selected in
        # the company switcher. If none are visible, say where they are.
        company_hint = False
        if not Domain.search_count(base):
            elsewhere = []
            for company in self.env.user.company_ids - self.env.companies:
                n = Domain.with_context(allowed_company_ids=company.ids).search_count(base)
                if n:
                    elsewhere.append(f"{company.name} ({n})")
            if elsewhere:
                company_hint = _(
                    "No domains in %(current)s. Domains exist in: %(others)s — "
                    "switch or add the company with the company selector at the top right.",
                    current=", ".join(self.env.companies.mapped("name")),
                    others=", ".join(elsewhere),
                )

        return {
            "companies": ", ".join(self.env.companies.mapped("name")),
            "company_hint": company_hint,
            "currency_symbol": self.env.company.currency_id.symbol or "",
            # record filters used by the export buttons
            "base_domain": base,
            "table_domains": {
                "upcoming": upcoming_dom,
                "attention": attention_dom,
                "risks": [("id", "in", risk_ids)],
                "invoices": invoice_dom,
            },
            "sections": sections,
            "chart_rows": chart_rows,
            "upcoming": [dom_row(d) for d in upcoming],
            "attention": [dom_row(d) for d in attention],
            "risks": risks,
            "invoices": inv_rows,
            "today": fields.Date.to_string(today),
        }
