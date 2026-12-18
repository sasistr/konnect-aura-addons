import io
import re

import xlsxwriter

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

# model -> list of (header, field path, kind); kind: text|date|money|int|bool
EXPORT_COLUMNS = {
    "subscription.domain": [
        ("Customer", "partner_id", "text"),
        ("Domain Name", "name", "text"),
        ("Domain Type", "domain_type", "text"),
        ("Parent Domain", "parent_domain", "text"),
        ("Client / Ref Note", "client_ref", "text"),
        ("Registrar", "registrar_id", "text"),
        ("Registration Date", "registration_date", "date"),
        ("Next Renewal", "next_renewal_date", "date"),
        ("Days to Renewal", "days_to_renewal", "int"),
        ("Renewal Status", "renewal_status", "text"),
        ("Annual Price", "annual_price", "money"),
        ("Price Note", "price_note", "text"),
        ("Payment Status", "payment_status", "text"),
        ("Services", "service_type", "text"),
        ("Email Hosted (Provider)", "email_provider_id", "text"),
        ("Email Account", "email_account", "text"),
        ("Website Hosting (Provider)", "hosting_provider_id", "text"),
        ("Hosting Account / Server", "hosting_account", "text"),
        ("Record Status", "record_status", "text"),
        ("Subscription", "subscription_id", "text"),
        ("Responsible", "user_id", "text"),
        ("Remarks", "remarks", "text"),
        ("Action", "action_note", "text"),
    ],
    "sale.subscription": [
        ("Reference", "name", "text"),
        ("Customer", "partner_id", "text"),
        ("Domain / Description", "description", "text"),
        ("Template", "template_id", "text"),
        ("Stage", "stage_id", "text"),
        ("Start Date", "date_start", "date"),
        ("Next Invoice Date", "recurring_next_date", "date"),
        ("End Date", "date", "date"),
        ("Recurring Price", "recurring_total", "money"),
        ("Total incl. Tax", "amount_total", "money"),
        ("To Renew", "to_renew", "bool"),
        ("Salesperson", "user_id", "text"),
    ],
    "account.move": [
        ("Number", "name", "text"),
        ("Customer", "partner_id", "text"),
        ("Invoice Date", "invoice_date", "date"),
        ("Due Date", "invoice_date_due", "date"),
        ("Subscription", "subscription_id", "text"),
        ("Status", "state", "text"),
        ("Payment Status", "payment_state", "text"),
        ("Untaxed", "amount_untaxed", "money"),
        ("Total", "amount_total", "money"),
        ("Amount Due", "amount_residual", "money"),
    ],
    "res.partner": [
        ("Customer", "name", "text"),
        ("Email", "email", "text"),
        ("Phone", "phone", "text"),
        ("City", "city", "text"),
        ("Country", "country_id", "text"),
        ("Number of Domains", "domain_count", "int"),
    ],
}
MAX_ROWS = 100000


class SubscriptionDomainDashboard(models.AbstractModel):
    _inherit = "subscription.domain.dashboard"

    @api.model
    def _export_xlsx(self, model, domains, title):
        """Build an .xlsx of the records behind a dashboard box.

        ``domains`` is a list of domains that are OR-ed (a chart exports all of
        its segments). The search runs with the current user's access rights."""
        if model not in EXPORT_COLUMNS:
            raise UserError(self.env._("Export is not available for %s.", model))
        Model = self.env[model]
        if not Model.has_access("read"):
            raise AccessError(self.env._("You are not allowed to read %s.", model))
        domains = [d for d in (domains or []) if d is not None] or [[]]
        domain = Domain.OR(domains)
        records = Model.search(domain, limit=MAX_ROWS)

        columns = [c for c in EXPORT_COLUMNS[model] if c[1] in Model._fields]
        buf = io.BytesIO()
        wb = xlsxwriter.Workbook(buf, {"in_memory": True, "remove_timezone": True})
        ws = wb.add_worksheet((title or "Export")[:31].translate(str.maketrans("[]:*?/\\", "       ")))
        f_title = wb.add_format({"bold": True, "font_size": 14, "font_color": "#71639e"})
        f_sub = wb.add_format({"italic": True, "font_color": "#6b7280"})
        f_head = wb.add_format({"bold": True, "bg_color": "#71639e", "font_color": "#ffffff",
                                "border": 1, "border_color": "#d8dadd", "valign": "vcenter", "text_wrap": True})
        f_text = wb.add_format({"border": 1, "border_color": "#e7e9ed", "valign": "top"})
        f_date = wb.add_format({"border": 1, "border_color": "#e7e9ed", "num_format": "dd-mmm-yyyy"})
        f_money = wb.add_format({"border": 1, "border_color": "#e7e9ed", "num_format": "#,##0.00"})
        f_int = wb.add_format({"border": 1, "border_color": "#e7e9ed", "num_format": "0"})
        f_total = wb.add_format({"bold": True, "top": 2, "num_format": "#,##0.00"})
        fmt = {"text": f_text, "date": f_date, "money": f_money, "int": f_int, "bool": f_text}

        company = self.env.company
        ws.write(0, 0, title or "Export", f_title)
        ws.write(1, 0, self.env._(
            "%(company)s · %(count)s record(s) · exported %(when)s by %(user)s",
            company=company.name, count=len(records),
            when=fields.Datetime.context_timestamp(self, fields.Datetime.now()).strftime("%d-%b-%Y %H:%M"),
            user=self.env.user.name,
        ), f_sub)
        head_row = 3
        widths = []
        for col, (label, _fname, _kind) in enumerate(columns):
            ws.write(head_row, col, label, f_head)
            widths.append(len(label) + 2)
        ws.set_row(head_row, 30)

        for r, rec in enumerate(records, start=head_row + 1):
            for col, (_label, fname, kind) in enumerate(columns):
                field = Model._fields[fname]
                value = rec[fname]
                if field.type == "many2one":
                    value = value.display_name or ""
                elif field.type == "selection":
                    value = dict(field._description_selection(self.env)).get(value, "") if value else ""
                elif kind == "bool":
                    value = "Yes" if value else ""
                elif kind == "date":
                    if value:
                        ws.write_datetime(r, col, fields.Datetime.to_datetime(value), f_date)
                    else:
                        ws.write_blank(r, col, None, f_date)
                    widths[col] = max(widths[col], 13)
                    continue
                elif value is False or value is None:
                    value = ""
                if kind in ("money", "int") and value != "":
                    ws.write_number(r, col, value, fmt[kind])
                    widths[col] = max(widths[col], 12)
                else:
                    text = str(value)
                    ws.write_string(r, col, text, fmt[kind])
                    widths[col] = min(max(widths[col], len(text) + 2), 50)

        last = head_row + len(records)
        if records:
            ws.autofilter(head_row, 0, last, len(columns) - 1)
            for col, (_label, _fname, kind) in enumerate(columns):
                if kind == "money":
                    ws.write_formula(last + 1, col, f"=SUBTOTAL(9,{xl_col(col)}{head_row + 2}:{xl_col(col)}{last + 1})", f_total)
            ws.write(last + 1, 0, self.env._("Total"), f_total)
        for col, w in enumerate(widths):
            ws.set_column(col, col, w)
        ws.freeze_panes(head_row + 1, 2 if model == "subscription.domain" else 1)
        wb.close()

        safe = re.sub(r"[^A-Za-z0-9 _-]+", "", title or "export").strip().replace(" ", "_") or "export"
        filename = f"{safe[:60]}_{fields.Date.context_today(self).isoformat()}.xlsx"
        return buf.getvalue(), filename


def xl_col(idx):
    """0 -> A, 25 -> Z, 26 -> AA"""
    name = ""
    idx += 1
    while idx:
        idx, rem = divmod(idx - 1, 26)
        name = chr(65 + rem) + name
    return name
