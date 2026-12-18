"""Team Lead dashboard: one row per developer, computed live from the work tasks."""
from odoo import fields, models, tools


class HdDevStats(models.Model):
    _name = "ribs.hd.dev.stats"
    _description = "Helpdesk Team Dashboard"
    _auto = False
    _order = "overdue_count desc, open_count desc"

    developer_id = fields.Many2one("res.users", "Developer", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    open_count = fields.Integer("Open Tasks", readonly=True)
    assigned_count = fields.Integer("Assigned", readonly=True)
    in_dev_count = fields.Integer("In Development", readonly=True)
    testing_count = fields.Integer("In Testing", readonly=True)
    customer_count = fields.Integer("Waiting for Customer", readonly=True)
    overdue_count = fields.Integer("Overdue", readonly=True)
    closed_count = fields.Integer("Closed", readonly=True)
    rework_count = fields.Integer("Rework Cycles", readonly=True)
    rework_rate = fields.Float("Rework Rate (%)", readonly=True, aggregator="avg")
    remaining_hours = fields.Float("Remaining Estimate (h)", readonly=True)
    estimate_closed = fields.Float("Estimate of Closed (h)", readonly=True)
    actual_closed = fields.Float("Actual of Closed (h)", readonly=True)
    accuracy_pct = fields.Float("Estimate Accuracy (%)", readonly=True, aggregator="avg",
                                help="Estimate / actual development hours of closed tasks (100% = on estimate, "
                                     "below 100% = took longer than estimated).")
    sla_risk_count = fields.Integer("Tickets at SLA Risk", readonly=True,
                                    help="Open tickets of this developer's tasks that are At Risk or Breached.")

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                SELECT
                    row_number() OVER (ORDER BY t.hd_developer_id, t.company_id) AS id,
                    t.hd_developer_id AS developer_id,
                    t.company_id,
                    count(*) FILTER (WHERE t.hd_state NOT IN ('final', 'cancel')) AS open_count,
                    count(*) FILTER (WHERE t.hd_state = 'assigned') AS assigned_count,
                    count(*) FILTER (WHERE t.hd_state = 'in_dev') AS in_dev_count,
                    count(*) FILTER (WHERE t.hd_state IN ('testing', 'functional')) AS testing_count,
                    count(*) FILTER (WHERE t.hd_state IN ('test_server', 'cus_production')) AS customer_count,
                    count(*) FILTER (WHERE t.hd_state IN ('assigned', 'in_dev')
                                     AND t.hd_due_date < (now() AT TIME ZONE 'UTC')) AS overdue_count,
                    count(*) FILTER (WHERE t.hd_state = 'final') AS closed_count,
                    coalesce(sum(t.hd_rework_count), 0) AS rework_count,
                    CASE WHEN count(*) FILTER (WHERE t.hd_state <> 'cancel') > 0
                         THEN round(100.0 * count(*) FILTER (WHERE t.hd_rework_count > 0 AND t.hd_state <> 'cancel')
                                    / count(*) FILTER (WHERE t.hd_state <> 'cancel'), 1)
                         ELSE 0 END AS rework_rate,
                    coalesce(sum(GREATEST(coalesce(t.hd_estimate_hours, 0) - coalesce(t.hd_dev_hours, 0), 0))
                             FILTER (WHERE t.hd_state IN ('assigned', 'in_dev')), 0) AS remaining_hours,
                    coalesce(sum(t.hd_estimate_hours) FILTER (WHERE t.hd_state = 'final'), 0) AS estimate_closed,
                    coalesce(sum(t.hd_dev_hours) FILTER (WHERE t.hd_state = 'final'), 0) AS actual_closed,
                    CASE WHEN coalesce(sum(t.hd_dev_hours) FILTER (WHERE t.hd_state = 'final'), 0) > 0
                         THEN round((100.0 * sum(t.hd_estimate_hours) FILTER (WHERE t.hd_state = 'final')
                                     / sum(t.hd_dev_hours) FILTER (WHERE t.hd_state = 'final'))::numeric, 1)
                         ELSE 0 END AS accuracy_pct,
                    count(DISTINCT t.parent_id) FILTER (WHERE t.hd_state NOT IN ('final', 'cancel')
                                                        AND p.sla_status IN ('at_risk', 'breached')) AS sla_risk_count
                FROM project_task t
                LEFT JOIN project_task p ON p.id = t.parent_id
                WHERE t.hd_is_work_task AND t.hd_developer_id IS NOT NULL AND t.active
                GROUP BY t.hd_developer_id, t.company_id
            )
        """)

    def _open_tasks(self, domain, name):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("ribs_helpdesk_flow.action_hd_work_tasks")
        action.update({
            "name": f"{self.developer_id.name} - {name}",
            "domain": [("hd_is_work_task", "=", True), ("hd_developer_id", "=", self.developer_id.id),
                       ("company_id", "=", self.company_id.id)] + domain,
            "context": {},
        })
        return action

    def action_open_tasks(self):
        return self._open_tasks([("hd_state", "not in", ("final", "cancel"))], self.env._("Open Tasks"))

    def action_overdue_tasks(self):
        return self._open_tasks([("hd_state", "in", ("assigned", "in_dev")),
                                 ("hd_due_date", "<", fields.Datetime.now())], self.env._("Overdue"))
