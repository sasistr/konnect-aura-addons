import base64
import io
import logging
from datetime import date, datetime

from odoo import fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# Excel header (lower-case) -> internal key
HEADER_MAP = {
    "customer name": "customer",
    "domain name": "name",
    "parent domain": "parent_domain",
    "domain type": "domain_type",
    "client / ref note": "client_ref",
    "registrar (product category)": "registrar",
    "registrar": "registrar",
    "registration date": "registration_date",
    "next renewal": "next_renewal_date",
    "annual price (aed)": "annual_price",
    "annual price": "annual_price",
    "price note": "price_note",
    "payment status": "payment_status",
    "services": "service_type",
    "email hosted (provider)": "email_provider",
    "email account": "email_account",
    "website hosting (provider)": "hosting_provider",
    "hosting account / server": "hosting_account",
    "record status": "record_status",
    "remarks / action": "remarks",
}
PAYMENT_MAP = {
    "paid": "paid", "free": "free", "not paid": "not_paid",
    "awaiting payment": "awaiting", "pending confirmation": "pending",
    "need to check": "check", "to remove": "to_remove", "not recorded": "not_recorded",
}
RECORD_MAP = {
    "active": "active", "marked for removal": "removal",
    "dropped from 2026 list": "dropped", "dropped": "dropped",
    "price list only": "price_list",
}
SERVICE_MAP = {
    "email": "email", "website": "website", "email + website": "email_website",
    "email & website": "email_website", "domain": "domain",
}
# placeholder values in the "Client / Ref Note" column
IGNORED_REF = {"main domain"}


class DomainImportWizard(models.TransientModel):
    _name = "subscription.domain.import"
    _description = "Import Domain & Hosting Register"

    file = fields.Binary("Excel File (.xlsx)", required=True)
    filename = fields.Char()
    sheet_name = fields.Char(default="Master Register")
    create_subscriptions = fields.Boolean(
        default=True,
        help="Create / update one yearly subscription per active domain of a customer.",
    )
    template_id = fields.Many2one(
        "sale.subscription.template",
        default=lambda self: self.env.ref(
            "ribs_domain_subscription.subscription_template_yearly_domain",
            raise_if_not_found=False,
        ),
    )
    result = fields.Text(readonly=True)
    state = fields.Selection([("draft", "Draft"), ("done", "Done")], default="draft")

    # ----------------------------------------------------------------- parsing
    def _read_rows(self):
        try:
            import openpyxl
        except ImportError as e:
            raise UserError(self.env._("The Python library openpyxl is required.")) from e
        # Odoo 20 binary fields hold a BinaryValue (raw bytes in .content);
        # older values may still be base64 text
        raw = getattr(self.file, "content", None)
        if raw is None:
            raw = base64.b64decode(self.file)
        try:
            wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
        except Exception as e:
            raise UserError(self.env._("Could not read the Excel file: %s", e)) from e
        ws = wb[self.sheet_name] if self.sheet_name in wb.sheetnames else wb.worksheets[0]
        rows = list(ws.iter_rows(values_only=True))
        header_idx = None
        for i, row in enumerate(rows[:15]):
            labels = [str(c).strip().lower() if c is not None else "" for c in row]
            if "domain name" in labels:
                header_idx, header = i, labels
                break
        if header_idx is None:
            raise UserError(self.env._("No 'Domain Name' header found in sheet %s.", ws.title))
        cols = {HEADER_MAP[h]: j for j, h in enumerate(header) if h in HEADER_MAP}
        # the unnamed column after "Remarks / Action" holds the action note
        if "remarks" in cols and cols["remarks"] + 1 < len(header) and not header[cols["remarks"] + 1]:
            cols["action_note"] = cols["remarks"] + 1
        out = []
        for row in rows[header_idx + 1:]:
            rec = {k: (row[j] if j < len(row) else None) for k, j in cols.items()}
            if rec.get("name") and str(rec["name"]).strip():
                out.append(rec)
        return out

    @staticmethod
    def _txt(value):
        if value is None:
            return ""
        return str(value).strip()

    @staticmethod
    def _date(value):
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str) and value.strip():
            try:
                return fields.Date.to_date(value.strip()[:10])
            except ValueError:
                return False
        return False

    @staticmethod
    def _float(value):
        try:
            return float(value) if value not in (None, "") else 0.0
        except (TypeError, ValueError):
            return 0.0

    # ----------------------------------------------------------------- lookups
    def _get_partner(self, name, cache, stats):
        key = name.lower()
        if key in cache:
            return cache[key]
        Partner = self.env["res.partner"].with_context(active_test=False)
        partner = Partner.search(
            [("name", "=ilike", name), ("is_company", "=", True)], limit=1
        ) or Partner.search([("name", "=ilike", name), ("parent_id", "=", False)], limit=1)
        if partner:
            stats["partners_matched"] += 1
            if not partner.customer_rank:
                partner.customer_rank = 1
        else:
            partner = Partner.create({"name": name, "is_company": True, "customer_rank": 1})
            stats["partners_created"] += 1
        cache[key] = partner
        return partner

    # ------------------------------------------------------------------ import
    def action_import(self):
        self.ensure_one()
        ctx = dict(
            self.env.context,
            tracking_disable=True,
            mail_create_nolog=True,
            mail_create_nosubscribe=True,
            mail_notrack=True,
        )
        wiz = self.with_context(ctx)
        Domain = wiz.env["subscription.domain"].with_context(active_test=False)
        Provider = wiz.env["subscription.domain.provider"]
        stats = dict.fromkeys(
            (
                "rows", "domains_created", "domains_updated", "partners_matched",
                "partners_created", "subs_created", "subs_updated", "subs_closed",
            ),
            0,
        )
        warnings = []
        partner_cache = {}
        rows = wiz._read_rows()
        stats["rows"] = len(rows)
        for row in rows:
            name = self._txt(row["name"]).lower()
            customer = self._txt(row.get("customer"))
            partner = wiz._get_partner(customer, partner_cache, stats) if customer else False
            if not customer:
                warnings.append(f"{name}: no customer name - domain saved without customer")
            client_ref = self._txt(row.get("client_ref"))
            vals = {
                "name": name,
                "partner_id": partner.id if partner else False,
                "parent_domain": self._txt(row.get("parent_domain")).lower() or name,
                "domain_type": "sub" if self._txt(row.get("domain_type")).lower().startswith("sub") else "main",
                "client_ref": "" if client_ref.lower() in IGNORED_REF else client_ref,
                "registrar_id": Provider._get_or_create(self._txt(row.get("registrar")), "is_registrar").id,
                "registration_date": self._date(row.get("registration_date")),
                "next_renewal_date": self._date(row.get("next_renewal_date")),
                "annual_price": self._float(row.get("annual_price")),
                "price_note": self._txt(row.get("price_note")),
                "payment_status": PAYMENT_MAP.get(self._txt(row.get("payment_status")).lower(), "not_recorded"),
                "service_type": SERVICE_MAP.get(self._txt(row.get("service_type")).lower(), "domain"),
                "email_provider_id": Provider._get_or_create(self._txt(row.get("email_provider")), "is_email").id,
                "email_account": self._txt(row.get("email_account")),
                "hosting_provider_id": Provider._get_or_create(self._txt(row.get("hosting_provider")), "is_hosting").id,
                "hosting_account": self._txt(row.get("hosting_account")),
                "record_status": RECORD_MAP.get(self._txt(row.get("record_status")).lower(), "active"),
                "remarks": self._txt(row.get("remarks")),
                "action_note": self._txt(row.get("action_note")),
                "active": True,
            }
            domain = Domain.search(
                [("name", "=ilike", name), ("company_id", "=", self.env.company.id)], limit=1
            )
            if domain:
                domain.write(vals)
                stats["domains_updated"] += 1
            else:
                domain = Domain.create(vals)
                stats["domains_created"] += 1
            if self.create_subscriptions and partner:
                wiz._sync_subscription(domain, stats)
        self.env["subscription.domain"].search([])._update_renewal_status()

        lines = [
            f"Rows read: {stats['rows']}",
            f"Domains: {stats['domains_created']} created, {stats['domains_updated']} updated",
            f"Customers: {stats['partners_matched']} matched existing, {stats['partners_created']} created",
            f"Subscriptions: {stats['subs_created']} created, {stats['subs_updated']} updated, "
            f"{stats['subs_closed']} closed",
        ]
        if warnings:
            lines += ["", "Warnings:"] + [f"- {w}" for w in warnings]
        self.write({"result": "\n".join(lines), "state": "done"})
        _logger.info("Domain register import: %s", "; ".join(lines[:4]))
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _sync_subscription(self, domain, stats):
        """Create or update the domain's subscription (update-or-add)."""
        sub = domain.subscription_id
        if not sub and domain.record_status != "active":
            return  # removed / dropped domains get no new subscription
        if not sub:
            domain.subscription_id = domain._create_subscription(self.template_id)
            stats["subs_created"] += 1
            return
        # update existing subscription
        was_closed = sub.stage_id.type == "post"
        vals = {"partner_id": domain.partner_id.id, "description": domain.name}
        if domain.record_status == "active":
            vals["recurring_next_date"] = domain.next_renewal_date
        sub.write(vals)
        product = domain._get_service_product()
        service_products = sub.sale_subscription_line_ids.product_id.filtered(
            lambda p: p.product_tmpl_id.subscription_template_id == self.template_id
        ) | product
        old_lines = sub.sale_subscription_line_ids.filtered(lambda l: l.product_id in service_products)
        commands = [fields.Command.unlink(l.id) for l in old_lines]
        if domain._is_billable():
            commands.append(fields.Command.create(domain._subscription_line_vals()))
        if commands:
            sub.write({"sale_subscription_line_ids": commands})
        sub._sync_stage_from_domain(domain)
        if not was_closed and sub.stage_id.type == "post":
            stats["subs_closed"] += 1
        else:
            stats["subs_updated"] += 1
