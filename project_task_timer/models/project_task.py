# from datetime import datetime
# from odoo import api, fields, models , _
# from odoo.exceptions import AccessError


# class ProjectTask(models.Model):
#     """Extending project task for additional timer functionality."""
#     _inherit = 'project.task'

#     task_timer = fields.Boolean(
#         string='Timer', default=False,
#         help="Field to indicate if the timer is active.")
#     is_user_working = fields.Boolean(
#         string='Is Current User Working', compute='_compute_is_user_working',
#         help="Technical field indicating whether the current user is working.")
#     duration = fields.Float(
#         string='Timer', store=True, readonly=False,
#         help="The actual duration of the project task.")
#     timer_user_id = fields.Many2one('res.users', string="Timer User")
#     show_timer = fields.Boolean(string="Timer", compute='_compute_show_timer',
#                                 help="Indicates whether the timer should be"
#                                      " shown for the current user.")

#     # @api.model
#     # def create(self, vals):
#     #     if not self.env.user.has_group('base.group_system'):
#     #         raise AccessError(_("Only Administrators can create tasks."))
#     #     return super(ProjectTask, self).create(vals)

#     @api.model
#     def create(self, vals_list):
#         # Normalize to list (handles both single dict and list of dicts)
#         if isinstance(vals_list, dict):
#             vals_list = [vals_list]
        
#         for vals in vals_list:
#             if vals.get('project_id'):
#                 if not self.env.user.has_group('base.group_system'):
#                     raise AccessError(_("Only Administrators can create project tasks."))
        
#         return super(ProjectTask, self).create(vals_list)

#     @api.depends('timer_user_id')
#     def _compute_show_timer(self):
#         """Compute the value of the show_timer field based on the
#         timer_user_id."""
#         for rec in self:
#             if rec.timer_user_id:
#                 rec.show_timer = self.env.user.id == rec.timer_user_id.id
#             else:
#                 rec.show_timer = True

#     def _compute_is_user_working(self):
#         """ Compute if the current user is working on the task """
#         for order in self:
#             if order.timesheet_ids.filtered(
#                     lambda x: (x.user_id.id == self.env.user.id) and (
#                             not x.date_end)):
#                 order.is_user_working = True
#             else:
#                 order.is_user_working = False

#     def action_toggle_start(self, timer):
#         """ Toggle the timer based on the given parameter """
#         if timer:
#             self.write({'is_user_working': True, 'task_timer': True,
#                         'timer_user_id': self.env.user.id})
#             time_line = self.env['account.analytic.line']
#             for time_sheet in self:
#                 time_line.create({
#                     'name': self.env.user.name + ': ' + time_sheet.name,
#                     'task_id': time_sheet.id,
#                     'user_id': self.env.user.id,
#                     'project_id': time_sheet.project_id.id,
#                     'using_timer': True,
#                     'date_start': fields.Datetime.now(),
#                 })
#         else:
#             self.write({'is_user_working': False, 'task_timer': False,
#                         'timer_user_id': False})
#             time_line_obj = self.env['account.analytic.line']
#             domain = [('task_id', 'in', self.ids), ('date_end', '=', False),
#                       ('user_id', '=', self.env.user.id)]
#             for time_line in time_line_obj.search(domain):
#                 if time_line.date_start:
#                     time_line.write({'date_end': fields.Datetime.now()})
#                     diff = fields.Datetime.from_string(
#                         time_line.date_end) - fields.Datetime.from_string(
#                         time_line.date_start)
#                     time_line.timer_duration = round(
#                         diff.total_seconds() / 60.0, 2)
#                     time_line.unit_amount = round(
#                         diff.total_seconds() / (60.0 * 60.0), 2)

#     def get_working_duration(self):
#         """Get the additional duration for 'open times' i.e. productivity
#         lines with no date_end."""
#         self.ensure_one()
#         duration = 0
#         for time in self.timesheet_ids.filtered(
#                 lambda time: not time.date_end and time.using_timer):
#             if type(time.date_start) != datetime:
#                 time.date_start = datetime.now()
#                 duration = 0
#             else:
#                 duration += ((datetime.now() - time.date_start).total_seconds()
#                              / 60)
#         return duration

from datetime import datetime
from odoo import api, fields, models, _
from odoo.exceptions import AccessError


class AccountAnalyticLine(models.Model):
    """Extending account.analytic.line to auto-calculate unit_amount
    from date_start and date_end."""
    _inherit = 'account.analytic.line'

    @api.onchange('date_start', 'date_end')
    def _onchange_dates(self):
        """Auto-calculate Time Spent (unit_amount) and timer_duration
        whenever start or end time changes."""
        for line in self:
            if line.date_start and line.date_end:
                if line.date_end <= line.date_start:
                    return {
                        'warning': {
                            'title': _('Invalid Time'),
                            'message': _('End time must be after start time.'),
                        }
                    }
                diff = line.date_end - line.date_start
                line.unit_amount = round(diff.total_seconds() / 3600.0, 2)
                if hasattr(line, 'timer_duration'):
                    line.timer_duration = round(
                        diff.total_seconds() / 60.0, 2)

    @api.model_create_multi
    def create(self, vals_list):
        """Auto-calculate unit_amount on create if date_start and
        date_end are provided but unit_amount is missing or zero."""
        for vals in vals_list:
            date_start = vals.get('date_start')
            date_end = vals.get('date_end')
            if date_start and date_end:
                if isinstance(date_start, str):
                    date_start = fields.Datetime.from_string(date_start)
                if isinstance(date_end, str):
                    date_end = fields.Datetime.from_string(date_end)
                if date_end > date_start:
                    diff = date_end - date_start
                    vals['unit_amount'] = round(
                        diff.total_seconds() / 3600.0, 2)
                    if 'timer_duration' in vals or vals.get('using_timer'):
                        vals['timer_duration'] = round(
                            diff.total_seconds() / 60.0, 2)
        return super().create(vals_list)

    def write(self, vals):
        """Auto-recalculate unit_amount on write if date_start or
        date_end is updated."""
        result = super().write(vals)
        if 'date_start' in vals or 'date_end' in vals:
            for line in self:
                if line.date_start and line.date_end:
                    if line.date_end > line.date_start:
                        diff = line.date_end - line.date_start
                        line.unit_amount = round(
                            diff.total_seconds() / 3600.0, 2)
                        if hasattr(line, 'timer_duration'):
                            line.timer_duration = round(
                                diff.total_seconds() / 60.0, 2)
        return result


class ProjectTask(models.Model):
    """Extending project task for additional timer functionality."""
    _inherit = 'project.task'

    task_timer = fields.Boolean(
        string='Timer', default=False,
        help="Field to indicate if the timer is active.")
    is_user_working = fields.Boolean(
        string='Is Current User Working',
        compute='_compute_is_user_working',
        help="Technical field indicating whether the current user is working.")
    duration = fields.Float(
        string='Timer', store=True, readonly=False,
        help="The actual duration of the project task.")
    timer_user_id = fields.Many2one(
        'res.users', string="Timer User")
    show_timer = fields.Boolean(
        string="Timer", compute='_compute_show_timer',
        help="Indicates whether the timer should be shown for the current user.")

    @api.model_create_multi
    def create(self, vals_list):
        """Allow all users to create to-do items (no project_id).
        Restrict project task creation (with project_id) to Admins only."""
        for vals in vals_list:
            if vals.get('project_id'):
                if not self.env.user.has_group('base.group_system'):
                    raise AccessError(
                        _("Only Administrators can create project tasks."))

        return super().create(vals_list)

    @api.depends('timer_user_id')
    def _compute_show_timer(self):
        """Compute the value of the show_timer field based on
        timer_user_id."""
        for rec in self:
            if rec.timer_user_id:
                rec.show_timer = self.env.user.id == rec.timer_user_id.id
            else:
                rec.show_timer = True

    def _compute_is_user_working(self):
        """Compute if the current user is working on the task."""
        for order in self:
            if order.timesheet_ids.filtered(
                    lambda x: (x.user_id.id == self.env.user.id)
                    and (not x.date_end)):
                order.is_user_working = True
            else:
                order.is_user_working = False

    def action_toggle_start(self, timer):
        """Toggle the timer based on the given parameter."""
        if timer:
            self.write({
                'is_user_working': True,
                'task_timer': True,
                'timer_user_id': self.env.user.id,
            })
            time_line = self.env['account.analytic.line']
            for time_sheet in self:
                time_line.create({
                    'name': self.env.user.name + ': ' + time_sheet.name,
                    'task_id': time_sheet.id,
                    'user_id': self.env.user.id,
                    'project_id': time_sheet.project_id.id,
                    'using_timer': True,
                    'date_start': fields.Datetime.now(),
                })
        else:
            self.write({
                'is_user_working': False,
                'task_timer': False,
                'timer_user_id': False,
            })
            time_line_obj = self.env['account.analytic.line']
            domain = [
                ('task_id', 'in', self.ids),
                ('date_end', '=', False),
                ('user_id', '=', self.env.user.id),
            ]
            for time_line in time_line_obj.search(domain):
                if time_line.date_start:
                    date_end = fields.Datetime.now()
                    diff = date_end - time_line.date_start
                    time_line.write({
                        'date_end': date_end,
                        'timer_duration': round(
                            diff.total_seconds() / 60.0, 2),
                        'unit_amount': round(
                            diff.total_seconds() / 3600.0, 2),
                    })

    def get_working_duration(self):
        """Get the additional duration for 'open times' i.e. productivity
        lines with no date_end."""
        self.ensure_one()
        duration = 0
        for time in self.timesheet_ids.filtered(
                lambda t: not t.date_end and t.using_timer):
            if not isinstance(time.date_start, datetime):
                time.date_start = datetime.now()
                duration = 0
            else:
                duration += (
                    (datetime.now() - time.date_start).total_seconds() / 60)
        return duration