from odoo import api, fields, models


class SubscriptionDomainProvider(models.Model):
    _name = "subscription.domain.provider"
    _description = "Domain / Hosting Provider"
    _order = "name"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    is_registrar = fields.Boolean("Registrar")
    is_hosting = fields.Boolean("Website Hosting")
    is_email = fields.Boolean("Email Hosting")
    website = fields.Char()
    notes = fields.Text()
    registrar_domain_count = fields.Integer(compute="_compute_counts")
    hosting_domain_count = fields.Integer(compute="_compute_counts")
    email_domain_count = fields.Integer(compute="_compute_counts")

    _name_uniq = models.Constraint(
        "UNIQUE(name)", "A provider with this name already exists."
    )

    def _compute_counts(self):
        Domain = self.env["subscription.domain"]
        for fname, target in (
            ("registrar_id", "registrar_domain_count"),
            ("hosting_provider_id", "hosting_domain_count"),
            ("email_provider_id", "email_domain_count"),
        ):
            data = dict(
                Domain._read_group([(fname, "in", self.ids)], [fname], ["__count"])
            )
            for rec in self:
                rec[target] = data.get(rec, 0)

    @api.model
    def _get_or_create(self, name, flag):
        """Find a provider by name (case-insensitive) or create it; make sure
        the given role flag is set."""
        name = (name or "").strip()
        if not name:
            return self.browse()
        provider = self.with_context(active_test=False).search(
            [("name", "=ilike", name)], limit=1
        )
        if not provider:
            provider = self.create({"name": name, flag: True})
        elif not provider[flag]:
            provider[flag] = True
        return provider
