"""Customer answer to a delivery (test server / live) through the signed link in the email."""
from odoo import http
from odoo.http import request
from odoo.tools import consteq


class HdCustomerResponse(http.Controller):

    def _task(self, task_id, token):
        task = request.env["project.task"].sudo().browse(int(task_id)).exists()
        if not (task and task.hd_is_work_task and token and task.access_token
                and consteq(task.access_token, token)):
            return None
        return task

    @http.route("/helpdesk/response/<int:task_id>", type="http", auth="public", methods=["GET"], sitemap=False)
    def response_form(self, task_id, token=None, answer="accept", **kw):
        task = self._task(task_id, token)
        if not task:
            return request.not_found()
        return request.render("ribs_helpdesk_flow.customer_response_page", {
            "task": task, "token": token, "answer": "reject" if answer == "reject" else "accept",
            "open": task.hd_state in ("test_server", "cus_production"), "done": False,
        })

    @http.route("/helpdesk/response/<int:task_id>", type="http", auth="public", methods=["POST"], sitemap=False)
    def response_submit(self, task_id, token=None, answer="accept", reason=None, **kw):
        task = self._task(task_id, token)
        if not task:
            return request.not_found()
        accept = answer != "reject"
        recorded = task._hd_record_customer_response(accept, (reason or "").strip()[:2000])
        return request.render("ribs_helpdesk_flow.customer_response_page", {
            "task": task, "token": token, "answer": "accept" if accept else "reject",
            "open": False, "done": recorded,
        })
