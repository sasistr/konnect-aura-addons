from datetime import timedelta

from odoo import api, fields, models

RENEWAL_STATUS = [
    ("overdue", "Overdue"),
    ("due_30", "Due in 30 Days"),
    ("due_90", "Due in 90 Days"),
    ("active", "Active"),
    ("no_date", "No Date"),
]
PAYMENT_STATUS = [
    ("paid", "Paid"),
    ("free", "Free"),
    ("not_paid", "Not Paid"),
    ("awaiting", "Awaiting Payment"),
    ("pending", "Pending Confirmation"),
    ("check", "Need to Check"),
    ("to_remove", "To Remove"),
    ("not_recorded", "Not Recorded"),
]
RECORD_STATUS = [
    ("active", "Active"),
    ("removal", "Marked for Removal"),
    ("dropped", "Dropped from List"),
    ("price_list", "Price List Only"),
]
SERVICE_TYPE = [
    ("domain", "Domain Only"),
    ("email", "Email"),
    ("website", "Website"),
    ("email_website", "Email + Website"),
]
# payment statuses that are billed through the subscription
BILLABLE_PAYMENT = ("paid", "not_paid", "awaiting", "pending", "check", "not_recorded")
REMINDER_SUMMARY = "Domain renewal due"


class SubscriptionDomain(models.Model):
    _name = "subscription.domain"
    _description = "Domain / Hosting Service"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "next_renewal_date asc, name"
    _rec_name = "name"

    name = fields.Char("Domain Name", required=True, index=True, tracking=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    partner_id = fields.Many2one(
        "res.partner", "Customer", index=True, tracking=True, ondelete="set null"
    )
    user_id = fields.Many2one(
        "res.users",
        "Responsible",
        default=lambda self: self.env.user if not self.env.su else False,
        tracking=True,
    )
    domain_type = fields.Selection(
        [("main", "Main Domain"), ("sub", "Subdomain")], default="main", required=True
    )
    parent_domain = fields.Char(help="Main domain this record belongs to.")
    client_ref = fields.Char("Client / Ref Note")

    # domain control
    registrar_id = fields.Many2one(
        "subscription.domain.provider",
        "Registrar",
        domain=[("is_registrar", "=", True)],
        tracking=True,
    )
    registration_date = fields.Date()
    next_renewal_date = fields.Date(tracking=True, index=True)
    days_to_renewal = fields.Integer(compute="_compute_days_to_renewal")
    renewal_status = fields.Selection(
        RENEWAL_STATUS, default="no_date", readonly=True, index=True,
        help="Refreshed automatically every day and whenever the renewal date changes.",
    )

    # billing
    currency_id = fields.Many2one(related="company_id.currency_id")
    annual_price = fields.Monetary(tracking=True)
    price_note = fields.Char()
    payment_status = fields.Selection(
        PAYMENT_STATUS, default="not_recorded", required=True, tracking=True
    )

    # email & website hosting
    service_type = fields.Selection(SERVICE_TYPE, "Services", default="domain")
    email_provider_id = fields.Many2one(
        "subscription.domain.provider", "Email Hosted (Provider)",
        domain=[("is_email", "=", True)],
    )
    email_account = fields.Char()
    hosting_provider_id = fields.Many2one(
        "subscription.domain.provider", "Website Hosting (Provider)",
        domain=[("is_hosting", "=", True)],
    )
    hosting_account = fields.Char("Hosting Account / Server")

    record_status = fields.Selection(
        RECORD_STATUS, default="active", required=True, tracking=True
    )
    remarks = fields.Text("Remarks")
    action_note = fields.Char("Action")

    subscription_id = fields.Many2one(
        "sale.subscription", "Subscription", index=True, ondelete="set null",
        domain="[('partner_id', '=', partner_id)]",
    )
    subscription_stage_id = fields.Many2one(related="subscription_id.stage_id")

    # hosting-account dependency check
    dependent_domain_ids = fields.Many2many(
        "subscription.domain",
        compute="_compute_dependents",
        string="Sites hosted on this account",
    )
    dependent_active_count = fields.Integer(compute="_compute_dependents")
    removal_risk = fields.Boolean(
        compute="_compute_dependents",
        help="Marked for removal, but other active sites use this hosting account.",
    )

    _name_company_uniq = models.Constraint(
        "UNIQUE(name, company_id)", "This domain is already registered."
    )

    # ------------------------------------------------------------------ compute
    @api.depends("next_renewal_date")
    def _compute_days_to_renewal(self):
        today = fields.Date.context_today(self)
        for rec in self:
            rec.days_to_renewal = (
                (rec.next_renewal_date - today).days if rec.next_renewal_date else 0
            )

    def _compute_dependents(self):
        for rec in self:
            deps = self.browse()
            if rec.name and rec.id:
                deps = self.search(
                    [("hosting_account", "=ilike", rec.name), ("id", "!=", rec.id)]
                )
            rec.dependent_domain_ids = deps
            active = deps.filtered(lambda d: d.record_status == "active")
            rec.dependent_active_count = len(active)
            rec.removal_risk = bool(active) and (
                rec.record_status in ("removal", "dropped")
                or rec.payment_status == "to_remove"
            )

    @api.model
    def _get_renewal_status(self, renewal_date, today):
        if not renewal_date:
            return "no_date"
        days = (renewal_date - today).days
        if days < 0:
            return "overdue"
        if days <= 30:
            return "due_30"
        if days <= 90:
            return "due_90"
        return "active"

    def _update_renewal_status(self):
        today = fields.Date.context_today(self)
        by_status = {}
        for rec in self:
            status = self._get_renewal_status(rec.next_renewal_date, today)
            if rec.renewal_status != status:
                by_status.setdefault(status, self.browse())
                by_status[status] |= rec
        for status, recs in by_status.items():
            recs.with_context(tracking_disable=True).write({"renewal_status": status})

    # --------------------------------------------------------------------- CRUD
    @api.model
    def _normalize_vals(self, vals):
        if vals.get("name"):
            vals["name"] = vals["name"].strip().lower()
        if vals.get("parent_domain"):
            vals["parent_domain"] = vals["parent_domain"].strip().lower()
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._normalize_vals(vals)
            if not vals.get("parent_domain") and vals.get("name"):
                vals["parent_domain"] = vals["name"]
        records = super().create(vals_list)
        records._update_renewal_status()
        return records

    def write(self, vals):
        self._normalize_vals(vals)
        res = super().write(vals)
        if "next_renewal_date" in vals:
            self._update_renewal_status()
        return res

    @api.onchange("name")
    def _onchange_name(self):
        if self.name and not self.parent_domain:
            self.parent_domain = self.name.strip().lower()

    # ------------------------------------------------------------------ actions
    def action_open_subscription(self):
        self.ensure_one()
        return self.subscription_id.get_record_default_action()

    def action_create_subscription(self):
        """Create (or reuse) a yearly subscription for this domain."""
        for rec in self.filtered(lambda r: r.partner_id and not r.subscription_id):
            rec.subscription_id = rec._create_subscription()
        if len(self) == 1 and self.subscription_id:
            return self.action_open_subscription()
        return True

    def _get_service_product(self):
        self.ensure_one()
        xmlid = {
            "email": "ribs_domain_subscription.product_email_hosting",
            "website": "ribs_domain_subscription.product_website_hosting",
            "email_website": "ribs_domain_subscription.product_email_website_hosting",
        }.get(self.service_type, "ribs_domain_subscription.product_domain_renewal")
        return self.env.ref(xmlid).product_variant_id

    def _subscription_line_vals(self):
        self.ensure_one()
        product = self._get_service_product()
        return {
            "product_id": product.id,
            "name": f"{product.name} - {self.name}",
            "product_uom_qty": 1.0,
            "price_unit": self.annual_price,
        }

    def _is_billable(self):
        self.ensure_one()
        return bool(self.annual_price) and self.payment_status in BILLABLE_PAYMENT

    def _create_subscription(self, template=None):
        self.ensure_one()
        template = template or self.env.ref(
            "ribs_domain_subscription.subscription_template_yearly_domain"
        )
        today = fields.Date.context_today(self)
        next_date = self.next_renewal_date
        start = self.registration_date or next_date or today
        if next_date and start > next_date:
            start = next_date
        lines = [fields.Command.create(self._subscription_line_vals())] if self._is_billable() else []
        sub = self.env["sale.subscription"].create(
            {
                "partner_id": self.partner_id.id,
                "template_id": template.id,
                "date_start": start,
                "recurring_next_date": next_date,
                "description": self.name,
                "company_id": self.company_id.id,
                "user_id": (self.user_id or self.env.user).id,
                "sale_subscription_line_ids": lines,
            }
        )
        sub._sync_stage_from_domain(self)
        return sub

    # --------------------------------------------------------------------- cron
    @api.model
    def _cron_domain_renewals(self):
        """Daily: refresh renewal status, flag subscriptions to renew and
        schedule To-Do activities for active domains due within 30 days."""
        domains = self.search([])
        domains._update_renewal_status()

        due = domains.filtered(
            lambda d: d.record_status == "active"
            and d.renewal_status in ("overdue", "due_30")
        )
        subs = self.env["sale.subscription"].search([("domain_ids", "!=", False)])
        due_subs = due.subscription_id
        (subs - due_subs).filtered("to_renew").write({"to_renew": False})
        due_subs.filtered(lambda s: not s.to_renew).write({"to_renew": True})

        todo = self.env.ref("mail.mail_activity_data_todo", raise_if_not_found=False)
        admin = self.env.ref("base.user_admin")
        quiet = self.with_context(mail_activity_quick_update=True)
        for dom in quiet.browse(due.ids):
            if dom.activity_ids.filtered(lambda a: a.summary == REMINDER_SUMMARY):
                continue
            deadline = dom.next_renewal_date - timedelta(days=7)
            dom.activity_schedule(
                act_type_xmlid=todo and "mail.mail_activity_data_todo" or "",
                date_deadline=max(deadline, fields.Date.context_today(self)),
                summary=REMINDER_SUMMARY,
                note=self.env._(
                    "%(domain)s renews on %(date)s (payment status: %(pay)s).",
                    domain=dom.name,
                    date=dom.next_renewal_date,
                    pay=dict(PAYMENT_STATUS).get(dom.payment_status),
                ),
                user_id=(dom.user_id or dom.subscription_id.user_id or admin).id,
            )
