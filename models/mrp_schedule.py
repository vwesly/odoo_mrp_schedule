
from odoo import api, fields as odoo_fields, models, tools, _
from odoo.exceptions import ValidationError
from datetime import datetime, timedelta
from collections import defaultdict
import datetime
import logging
_logger = logging.getLogger(__name__)

class MrpSchedule(models.Model):
    _name = 'mrp.schedule'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Manufacturing Schedule'
    _rec_name = 'mrp_id'
    
    status_map = {
        'draft': 'design',
        'confirmed': 'design',
        'design_stage': 'design',
        'design_completed': 'planning',
        'planning': 'planning',
        'planning_approved' :'punching',
        'ready_for_punching': 'punching',
        'punching_done': 'bending',
        'bending_done': 'sub_assembly',
        'sub_assembly': 'sub_assembly',
        'coloring_set': 'coloring',
        'coloring_sent': 'coloring_sent',
        'color_sent': 'coloring_sent',
        'coloring_completed': 'coloring_quality_approval',
        'coloring_quality_approved': 'final_assembly',
        'final_assembly': 'final_assembly',
        'to_close': 'fg_credited',
    }
    
    mrp_schedules_stages = [
        'design',
        'planning',
        'punching',
        'bending',
        'sub_assembly',
        'coloring',
        'coloring_sent',
        'coloring_quality_approval',
        'final_assembly',
        'quality_apporval',
        'fg_credited',
    ]
    
    scheduled_order = odoo_fields.Integer(string="Order", group_operator=False)
    mrp_id = odoo_fields.Many2one('mrp.production', string='Manufacturing Order', store=True,  tracking=True)
    order_id = odoo_fields.Many2one('sale.order', 'Sale Order',related="mrp_id.order_id", store=True)
    product_id = odoo_fields.Many2one('product.product', 'Product',related="mrp_id.product_id", store=True)
    sap_item_code = odoo_fields.Char('SAP Item code',related="mrp_id.sap_code_sale_char", store=True)
    quantity = odoo_fields.Float(string="Quantity", related="mrp_id.product_qty", store=True)
    per_unit_productivity = odoo_fields.Float(string="Per Unit Productivity", default=0)
    values = odoo_fields.Float(string="Values", related="mrp_id.sum_total_dp", store=True)
    sap_code = odoo_fields.Char('SAP Sale Order Number', related="mrp_id.sap_sale_no", store=True)
    dealer_id = odoo_fields.Many2one('res.partner', string="Customer", related='mrp_id.dealer_id', store=True)
    partner_id = odoo_fields.Many2one('res.partner', string="Store Name", related='mrp_id.partner_id', store=True)
    planned_date = odoo_fields.Date(string="Planned Date", track_visibility='onchange')
    scheduled_date = odoo_fields.Date(string="Scheduled Date", track_visibility='onchange')
    delay = odoo_fields.Integer(string="Delay", store=True, default=0, compute="_compute_delay")
    
    has_completed = odoo_fields.Boolean(string="Has Completed", default=False)
    completed_at = odoo_fields.Datetime(string="Completed at")
    mrp_state = odoo_fields.Selection('Mrp Line item stautus', related="mrp_id.state", store=True)
    manually_rescheduled = odoo_fields.Boolean(string="Manully Rescheduled", default=False)
    
    new_scheduled_date = odoo_fields.Date(string="New Schedule Date")
    new_scheduled_order = odoo_fields.Integer(string="New Order")
    has_coloring_completed = odoo_fields.Char(compute='_compute_row_bg_class')
    is_today = odoo_fields.Boolean(compute='_compute_is_today', store=False)
    queue_no = odoo_fields.Integer(string="Queue No.", related="mrp_id.mrp_queue_no", store=True)
    mrp_state = odoo_fields.Selection('Mrp Line item stautus', related="mrp_id.state", store=True)
    total_amount = odoo_fields.Float(string="Total Amount", related="mrp_id.price_subtotal", store=True)
    all_schedules = odoo_fields.One2many('mrp.schedule', string='Schedules', compute='_compute_all_schedules', store=False)
    scheduled_stage = odoo_fields.Selection([
        ('design', 'Design'),
        ('planning', 'Planning'),
        ('punching', 'Punching'),
        ('bending', 'Bending'),
        ('sub_assembly', 'Sub Assembly'),
        ('coloring', 'Colouring'),
        ('coloring_sent', 'Colouring Sent'),
        ('coloring_quality_approval', 'Colouring Quality Approval'),
        ('final_assembly', 'Final Assembly'),
        ('quality_apporval', 'Quality Approval'),
        ('fg_credited', 'For FG credit'),
    ], string="Stage", track_visibility='onchange')

    @api.depends('mrp_id')
    def _compute_all_schedules(self):
        for record in self:
            if record.mrp_id:
                schedules = self.sudo().search([('mrp_id', '=', record.mrp_id.id)], order="scheduled_date asc, scheduled_order asc")
                record.all_schedules = schedules.sorted(
                    key=lambda rec: (
                        rec.scheduled_date or '',
                        rec.scheduled_order or 0,
                        self.mrp_schedules_stages.index(rec.scheduled_stage) if rec.scheduled_stage in self.mrp_schedules_stages else len(self.mrp_schedules_stages)
                    )
                )
            else:
                record.all_schedules = False
    
    
    @api.depends('scheduled_date')
    def _compute_is_today(self):
        today = odoo_fields.Date.context_today(self)
        for rec in self:
            rec.is_today = (rec.scheduled_date == today)
    
    @api.depends('scheduled_date', 'planned_date')
    def _compute_delay(self):
        for rec in self:
            if(not rec.scheduled_date or not rec.planned_date or rec.scheduled_date <= rec.planned_date):
                rec.delay = 0
            else:
                rec.delay = self.get_working_days_between(rec.planned_date, rec.scheduled_date)    
                
    def _compute_row_bg_class(self):
        for rec in self:
            if rec.has_completed and rec.mrp_id.state in [
                'coloring_completed',
                'coloring_quality_approved',
                'final_assembly',
                'to_close',
                'done'
            ]:
                rec.has_coloring_completed = "coloring_completed"
            else:
                rec.has_coloring_completed = ""

    @api.model
    def read_group(self, domain, fields, groupby, offset=0, limit=None, orderby=False, lazy=True):
       items = super(MrpSchedule, self).read_group(domain, fields, groupby, offset, limit, orderby, lazy)
       ctx = self.env.context
       if 'group_by' in ctx.keys() and ctx['group_by'] == 'scheduled_stage':
            return items

       for i in range(len(items)):
            quantity = items[i].get('quantity', 0)
            total = items[i].get('values', 0)
            if quantity and total:
                items[i]['per_unit_productivity'] = total / quantity
            else:
                items[i]['per_unit_productivity'] = 0
       return items

    @api.model
    def web_read_group(self, domain, fields, groupby, limit=None, offset=0, orderby=False, lazy=True, expand=False, expand_limit=None, expand_orderby=False):
        result = super(MrpSchedule, self).web_read_group(domain, fields, groupby, limit, offset, orderby, lazy, expand, expand_limit, expand_orderby)
        groups = result['groups']
        sorted_groups = []
        
        # Add completed counts to each group
        if len(groups) > 0 and 'scheduled_stage' in groups[0]:
            for group in groups:
                
                # Get completed count for this stage
                stage_domain = group.get('__domain', [])
                completed_qty = sum(self.search(stage_domain + [('has_completed', '=', True)]).mapped('quantity'))
                
                # Add counts to group
                group['completed_qty'] = completed_qty

            # Sort groups by stage order
            if hasattr(self, 'mrp_schedules_stages'):
                for s in self.mrp_schedules_stages:
                    for g in groups:
                        if g['scheduled_stage'] == s:
                            sorted_groups.append(g)
                            break
            else:
                sorted_groups = groups

        return {
            'groups': sorted_groups,
            'length': result['length']
        }
                    
    def action_bulk_reschedule(self):
        
        eligible_records = self.filtered(lambda r: not r.has_completed)
        
        if not eligible_records:
            raise ValidationError(_('You cannot reschedule the manufacturing items which are already completed.'))
    
        tomorrow = odoo_fields.Date.today() + timedelta(days=1)
        wizard = self.env['mrp.schedule.multi.reschedule'].create({
            'schedule_ids': [(6, 0, eligible_records.ids)],
            'new_scheduled_date': tomorrow,
            'warning_message': False
        })
        
        return {
            'name': _('Reschedule Selected Items'),
            'type': 'ir.actions.act_window',
            'res_model': 'mrp.schedule.multi.reschedule',
            'view_mode': 'form',
            'res_id': wizard.id,
            'target': 'new',
        }
                    
    
    def button_mrp_up(self):
        if self.has_completed == True:
            raise ValidationError(_("The MRP is already completed."))
        for rec in self:
            if(rec.scheduled_order != 1):
                location = rec.scheduled_order - 1
                move_rec = self.search([('scheduled_stage', '=', rec.scheduled_stage),('scheduled_date', '=',  rec.scheduled_date), ('scheduled_order', '=', location)],limit=1)
                rec.write({
                    'scheduled_order': location
                })
                move_rec.write({
                    'scheduled_order': rec.scheduled_order + 1
                })
    
    def repair_mrp_schedules(self):
        # self.sudo().search([('mrp_id', '=', False)]).unlink()
        schedules = self.sudo().search([], order="scheduled_date asc, scheduled_order asc")
        grouped_schedules = {}

        for schedule in schedules:
            grouped_schedules.setdefault(schedule.scheduled_date, []).append(schedule)

        # Iterate through each group and set the scheduled_order
        for date, group in grouped_schedules.items():
            grouped_schedules_by_stage = {}
            for schedule in group:
                grouped_schedules_by_stage.setdefault(schedule.scheduled_stage, []).append(schedule)
            for stage, group_by_stage in grouped_schedules_by_stage.items():  
                order = 1  
                for grouped_schedule_by_stage in sorted(group_by_stage, key=lambda s: s.scheduled_order):
                    grouped_schedule_by_stage.scheduled_order = order
                    order += 1         
                
    def button_mrp_down(self):
        if self.has_completed == True:
            raise ValidationError(_("The MRP is already completed."))
        for rec in self:
            last_mrp = self.search([('scheduled_stage', '=',rec.scheduled_stage),('scheduled_date', '=', rec.scheduled_date)], order="scheduled_order desc",limit=1)
            if(rec.scheduled_order != last_mrp.scheduled_order):
                location = rec.scheduled_order + 1
                move_rec = self.search([('scheduled_stage', '=', rec.scheduled_stage),('scheduled_date', '=',  rec.scheduled_date), ('scheduled_order', '=', location)],limit=1)

                rec.write({
                    'scheduled_order': location
                })
                move_rec.write({
                    'scheduled_order': rec.scheduled_order - 1
                })
    
    def button_mrp_view(self):
        return{
            'type': "ir.actions.act_window",
            'name': _('Manufacturing order view'),
            'res_model': "mrp.production",
            'res_id': self.mrp_id.id,
            'views': [(False, "form")], 
            'target': "current",
            "context":{"active_id": self.mrp_id.id}
        }
        
    def button_mrp_schedule_date(self):
        user_tz = self.env.user.tz or 'UTC'
        today = odoo_fields.Date.context_today(self.with_context(tz=user_tz))
        scheduled_date_utc = odoo_fields.Date.context_today(self.with_context(tz=user_tz), timestamp=odoo_fields.Datetime.from_string(self.scheduled_date))

        if scheduled_date_utc < today:
            raise ValidationError(_("You cannot reschedule to a past date."))
                
        if self.has_completed == True:
            raise ValidationError(_("The MRP is already completed."))
        
        view = self.env.ref('bhea_mrp_schedule.update_schedule_date_wizard')
        ctx = self._context.copy()
        self.new_scheduled_order =  self.scheduled_order
        return {
            'name': _('Update Schedule Date'),
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'mrp.schedule',
            'views': [(view.id, 'form')],
            'view_id': view.id,
            'target': 'new',
            'res_id': self.id,
            'context': ctx,
        }

    def update_scheduled_date(self):
        if self.has_completed == True:
            raise ValidationError(_("The MRP is already completed."))
        if self.new_scheduled_order == 0:
            raise ValidationError(_("Serial No. can't be zero."))
        if not self.new_scheduled_date:
            raise ValidationError(_("Please select the date."))
       
        weekday = self.new_scheduled_date.weekday()
        holiday_master = self.env["holiday.master"].sudo().search([("date", "=", self.new_scheduled_date)])
        if weekday > 5 or holiday_master:
            raise ValidationError(_("Select date is a holiday"))

        
        self.prepone_or_postpone_schedule(self.new_scheduled_date, self.new_scheduled_order)

        self.update({
            'new_scheduled_date': False,
            'new_scheduled_order': False,
            'manually_rescheduled': True,
        })

        if self.mrp_id:
            self.mrp_id.update_material_requirement_date_summary()

    def prepone_or_postpone_schedule(self, date, order, handle_earlier_stage_schedules = True, updated_planned_date = False):
        today = odoo_fields.Date.today()
        
        if(date < today):
            raise ValidationError(_("You cannot select past date."))
            
        days = (date - self.scheduled_date).days
        schedules = self.sudo().search([('mrp_id', '=', self.mrp_id.id)], order="scheduled_date asc, scheduled_order asc")
        final_assembly_scheduled_date = schedules.filtered(lambda r: r.scheduled_stage == 'final_assembly').mapped('scheduled_date')
        
        if(days > 0):
            #postponed to future date 
            current_stage_index = self.mrp_schedules_stages.index(self.scheduled_stage)
            final_assembly_index = self.mrp_schedules_stages.index('final_assembly')
            
            if(current_stage_index < final_assembly_index):
               
                if(final_assembly_scheduled_date and date > final_assembly_scheduled_date[0]):
                    raise ValidationError(_("Cannot postpone the module beyond Final Assembly date."))
                
                remaining_stages = self.mrp_schedules_stages[current_stage_index + 1 : final_assembly_index + 1]
                future_schedules = schedules.filtered(lambda r: r.scheduled_stage in remaining_stages and not r.has_completed)
                future_schedules = sorted(
                    future_schedules,
                    key=lambda rec: remaining_stages.index(rec.scheduled_stage)
                )
                
                current_stage_scheduled_date = date
                for future_schedule in future_schedules:
                    if current_stage_scheduled_date >= final_assembly_scheduled_date[0]:
                        current_stage_scheduled_date = final_assembly_scheduled_date[0]
                    else:
                        current_stage_scheduled_date = self.add_working_days(current_stage_scheduled_date, 1)
                    
                    if(future_schedule.scheduled_date < current_stage_scheduled_date):
                        future_schedule.schedule_to_specific_date(current_stage_scheduled_date, future_schedule.scheduled_order, updated_planned_date)
                    
                    current_stage_scheduled_date = future_schedule.scheduled_date
            else:
                remaining_stages = self.mrp_schedules_stages[current_stage_index + 1 :]
                future_schedules = schedules.filtered(lambda r: r.scheduled_stage in remaining_stages and not r.has_completed)
                future_schedules = sorted(
                    future_schedules,
                    key=lambda rec: remaining_stages.index(rec.scheduled_stage)
                )
                
                current_date = date
                for future_schedule in future_schedules:
                    if(future_schedule.scheduled_date < date):
                        future_schedule.schedule_to_specific_date(date, future_schedule.scheduled_order, updated_planned_date)
                
                earlier_stages = self.mrp_schedules_stages[:current_stage_index]
                earlier_stage_schedules = schedules.filtered(lambda r: r.scheduled_stage in earlier_stages and not r.has_completed)
                reversed_earlier_stages = list(reversed(earlier_stages))
                earlier_stage_schedules = sorted(
                    earlier_stage_schedules,
                    key=lambda rec: reversed_earlier_stages.index(rec.scheduled_stage)
                )
                
                if(self.scheduled_stage == 'final_assembly'):
                    current_date = date
                else:
                    current_date = final_assembly_scheduled_date[0] if len(final_assembly_scheduled_date) > 0 else date
                
                for earlier_stage_schedule in earlier_stage_schedules:
                    if(earlier_stage_schedule.scheduled_stage in ['final_assembly', 'quality_apporval', 'fg_credited'] and earlier_stage_schedule.scheduled_date < date):
                        continue
                    
                    if(current_date > today):
                        current_date = self.substract_working_days(current_date, 1)
                    else:
                        current_date = today
                        
                    earlier_stage_schedule.schedule_to_specific_date(current_date, earlier_stage_schedule.scheduled_order, updated_planned_date)
                
            self.schedule_to_specific_date(date, order, updated_planned_date)
        else:
            #preponed
            current_stage_index = self.mrp_schedules_stages.index(self.scheduled_stage)
            if(handle_earlier_stage_schedules):
                earlier_stages = self.mrp_schedules_stages[:current_stage_index]
                earlier_stage_schedules = schedules.filtered(lambda r: r.scheduled_stage in earlier_stages and not r.has_completed)
                reversed_earlier_stages = list(reversed(earlier_stages))
                earlier_stage_schedules = sorted(
                    earlier_stage_schedules,
                    key=lambda rec: reversed_earlier_stages.index(rec.scheduled_stage)
                )
                
                current_date = date
                for schedule in earlier_stage_schedules:
                    
                    if(current_date <= today):
                        current_date = today
                    else:
                        current_date = self.substract_working_days(current_date, 1)
                        
                    schedule.schedule_to_specific_date(current_date, schedule.scheduled_order, updated_planned_date)
                
            self.schedule_to_specific_date(date, order, updated_planned_date)
            
            if self.scheduled_stage in ['final_assembly', 'quality_apporval', 'fg_credited']:
                later_stages = self.mrp_schedules_stages[current_stage_index + 1:]
                later_stage_schedules = schedules.filtered(lambda r: r.scheduled_stage in later_stages and not r.has_completed)
                
                later_stage_schedules = sorted(
                    later_stage_schedules,
                    key=lambda rec: later_stages.index(rec.scheduled_stage)
                )
                
                for schedule in later_stage_schedules:
                    if(schedule.scheduled_date == date):
                        continue
                    
                    schedule.schedule_to_specific_date(date, schedule.scheduled_order, updated_planned_date)


    def schedule_to_specific_date(self, date, order, updated_planned_date=False):
        if not (date and self.mrp_id):
            return

        stage = self.scheduled_stage
        self.sync_material_requirement_date_summary(link_schedule = False)
        self.decrement_mrp_schedules(self.scheduled_stage, self.scheduled_date, self.scheduled_order)
        last_schedule = self.sudo().search([
            ('scheduled_stage', '=', stage),
            ('scheduled_date', '=', date)
        ], order="scheduled_order desc", limit=1)

        if not last_schedule:
            order = 1
        
        if(order > last_schedule.scheduled_order):
            order = last_schedule.scheduled_order + 1

        self.write({
            'scheduled_date': date,
            'scheduled_order': order,
            'planned_date': date if updated_planned_date else self.planned_date,
        })
        self.increment_mrp_schedules(self.scheduled_stage, date, order)
        self.sync_material_requirement_date_summary()
        
        
    def sync_material_requirement_date_summary(self, link_schedule = True):
        DateSummary = self.env['material.requirement.date.summary'].sudo()
        MReq = self.env['mrp.production.material.requirements'].sudo()
        stage = self.scheduled_stage
        status_map = getattr(self.env['mrp.production'], 'status_map', {})

        date = self.scheduled_date
        if date:
            requirements = MReq.search([('mrp_id', '=', self.mrp_id.id)])
            for req in requirements:
                if status_map.get(req.consumed_in) != stage or not req.product_template_id:
                    continue

                summary = DateSummary.search([
                    ('consumed_date', '=', date),
                    ('product_template_id', '=', req.product_template_id.id)
                ], limit=1)

                if summary and not link_schedule:
                    summary.write({
                        'mrp_requirement_ids': [(3, req.id)],
                    })

                    if not summary.mrp_requirement_ids:
                        summary.unlink()
                elif summary and link_schedule:
                    summary.write({
                        'mrp_requirement_ids': [(4, req.id)],
                    })
                elif not summary and link_schedule:
                    summary = DateSummary.create({
                        'consumed_date': date,
                        'product_template_id': req.product_template_id.id,
                        'sap_code': req.sap_code or '',
                        'units': req.units or 'units',
                        'mrp_requirement_ids': [(4, req.id)],
                    })

    def button_mrp_override_schedules(self):
        schedules = self.sudo().search([('mrp_id', '=', self.mrp_id.id), ('has_completed', '=', False)])
        if not schedules:
            raise ValidationError(_("No schedules found for this MRP."))
        
        # Create the wizard record
        wizard = self.env['mrp.schedule.override'].create({
            'mrp_id': self.mrp_id.id,
        })
        
        # Create line records for each schedule
        for schedule in schedules:
            self.env['mrp.schedule.override.line'].create({
                'wizard_id': wizard.id,
                'schedule_id': schedule.id,
                'new_scheduled_order': schedule.scheduled_order,
                'new_scheduled_date': schedule.scheduled_date,
            })
        
        return {
            'name': _('Override Schedules'),
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'mrp.schedule.override',
            'target': 'new',
            'res_id': wizard.id,
        }
        
    @api.model
    def action_bulk_mark_done(self):
        for record in self:
            if not record.has_completed:
               record.button_mrp_done()
        
    def button_mrp_done(self):
        skip_validation = self.env['ir.config_parameter'].sudo().get_param('ind_mrp_extend.skip_stage_wise_validation')
        if skip_validation != 'True':
            current_stage_index = self.mrp_schedules_stages.index(self.scheduled_stage)
    
        # Check if this is not the first stage and previous stage exists
        if current_stage_index > 0:
            previous_stage = self.mrp_schedules_stages[current_stage_index - 1]
            previous_schedule = self.search([
                ('mrp_id', '=', self.mrp_id.id),
                ('scheduled_stage', '=', previous_stage)
            ], limit=1)
            
            if previous_schedule and not previous_schedule.has_completed:
                raise ValidationError(_(
                    "Cannot complete this stage. Previous stage '%s' is not completed yet." % 
                    dict(self._fields['scheduled_stage'].selection).get(previous_stage)
                ))
        
        if self.has_completed == True:
            raise ValidationError(_("The MRP is already completed."))
   
        stage = self.scheduled_stage
      
        if not self.mrp_id:
            raise ValidationError(_("The associated Manufacturing Order does not exist or has been deleted."))
        
        production = self.env['mrp.production'].browse(self.mrp_id.id)
        if not production.exists():
            raise ValidationError(_("The manufacturing order does not exist."))
        
        mrp_view = {
            'type': "ir.actions.act_window",
            'name': _('Manufacturing Order'),
            'res_model': "mrp.production",
            'res_id': self.mrp_id.id,
            'views': [(False, "form")], 
            'target': "current",
            "context":{"active_id": self.mrp_id.id}
        }
        
        if stage == 'design':
            if self.mrp_id.state != 'design_stage':
                self.mrp_id.state_design()
            self.mrp_id.state_design_completed()  # updating the has_completed field in mrp.extend model
        elif stage == 'planning':
            if self.mrp_id.state != 'design_completed':
                self.mrp_id.state_design_completed() 
                
            return mrp_view
        elif stage == 'punching':
            if self.mrp_id.state != 'ready_for_punching':
                self.mrp_id.state_punching()
            self.mrp_id.state_punching_done()
        elif stage == 'bending':
            self.mrp_id.state_bending_done()
        elif stage == 'sub_assembly':
            self.mrp_id.state_sub_assembly()
        elif stage == 'coloring':
            self.mrp_id.state_color_sent()
        elif stage == 'coloring_sent':
            if self.mrp_id.state != 'coloring_set':
                self.mrp_id.state_color_set()
            if self.mrp_id.state != 'coloring_sent' and self.mrp_id.state != 'color_sent':
                self.mrp_id.state_color_sent()
            self.mrp_id.state_color_completed()
        elif stage == 'coloring_quality_approval':
            return mrp_view
        elif stage == 'final_assembly':
            if self.mrp_id.state != 'final_assembly':
                self.mrp_id.state_final_assembly()
        elif stage == 'quality_apporval':
            return mrp_view
        elif stage == 'fg_credited':
            return mrp_view
        
    
    def increment_mrp_schedules(self, stage, date, from_scheduled_order, increment_value = 1):
        query = """update mrp_schedule SET scheduled_order = scheduled_order + """ + str(increment_value) + """ WHERE scheduled_date = '""" + date.strftime('%Y-%m-%d') + """' AND scheduled_stage = '""" + stage + """'"""
        
        if(self.id):
            query += """ AND id != """ + str(self.id)
        
        query += """ AND scheduled_order >= """ + str(from_scheduled_order)
        
        self.env.cr.execute(query)
        self.env.cr.commit()
                
    def decrement_mrp_schedules(self, stage, date, from_scheduled_order, decrement_value = 1):
        query = """update mrp_schedule SET scheduled_order = scheduled_order - """ + str(decrement_value) + """ WHERE scheduled_date = '""" + date.strftime('%Y-%m-%d') + """' AND scheduled_stage = '""" + stage + """'"""
        
        if(self.id):
            query += """ AND id != """ + str(self.id)
        
        query += """ AND scheduled_order >= """ + str(from_scheduled_order)
            
        self.env.cr.execute(query)
        self.env.cr.commit()
    
    def get_working_days_between(self, start_date, end_date):
        if not start_date or not end_date:
            return 0

        if start_date > end_date:
            start_date, end_date = end_date, start_date

        current_date = start_date
        working_days = 0

        while current_date < end_date:
            weekday = current_date.weekday()
            holiday = self.env["holiday.master"].sudo().search([("date", "=", current_date)], limit=1)
            if weekday <= 5 and not holiday:
                working_days += 1
            current_date += datetime.timedelta(days=1)

        return working_days           
        
    def add_working_days(self,from_date, days):
        current_date = from_date
        if not current_date:
            return current_date
        while days > 0:
            current_date += datetime.timedelta(days=1)
            weekday = current_date.weekday()
            holiday_master = self.env["holiday.master"].sudo().search([("date", "=", current_date)])
            if weekday > 5 or holiday_master:
                continue
            days -= 1
        return current_date
    
    def substract_working_days(self, from_date, days):
        current_date = from_date
        if not current_date:
            return current_date
        while days > 0:
            current_date -= datetime.timedelta(days=1)
            weekday = current_date.weekday()
            holiday_master = self.env["holiday.master"].sudo().search([("date", "=", current_date)])
            if weekday > 5 or holiday_master:
                continue
            days -= 1
        return current_date
    
    def handle_past_schedules(self, mrp_schedule_stage, today):
        not_completed_schedules = self.sudo().search([
            ('has_completed', '=', False),
            ('scheduled_stage', '=', mrp_schedule_stage),
            ('scheduled_date', '<', today)
        ], order="scheduled_order asc")
        
        if(not not_completed_schedules):
            return

        
        pushed_schedules_count = 1
        for schedule in not_completed_schedules:
            schedule.prepone_or_postpone_schedule(today, pushed_schedules_count, False)        
            pushed_schedules_count += 1
    
    def cron_schedule_manufacturing_orders(self, handle_past_schedules = True):
        
        #remove archived orders schedules
        self.remove_archived_orders_schedules()
        
        today = odoo_fields.Date.today()
        #Do not run on non working days
        weekday = today.weekday()
        holiday_master = self.env["holiday.master"].sudo().search([("date", "=", today)])
        if weekday > 5 or holiday_master:
            return
        
        day_capacity = self.env['capacity.details'].search([]).capacity
        
        for mrp_state in reversed(self.mrp_schedules_stages):
            # First push past days not completed schedules of current state to today's date
            if handle_past_schedules:
                self.handle_past_schedules(mrp_state, today)
                
        mrp_orders = self.env['mrp.production'].search([
            ('mrp_queue_no', '>', 0), 
            ('state', '!=', 'done'), 
            ('order_id', '!=', False), 
            ('state', 'not in', ['cancel', 'done', 'planned', 'progress']), 
            ('type_of_order', '!=', False), 
            ('is_archived', '=', False), 
            ('order_id.active', '=', True), 
            ('order_id.state', 'in', ['sale']), 
            ('order_id.is_archived', '=', False), 
            ('is_mrp_scheduled', '=', False)
        ], order='mrp_queue_no asc, serial_no asc')

        if mrp_orders:
            for mrp in mrp_orders:
                self.schedule_mrp_production(mrp, day_capacity, today)
            
            mrp_orders.update({
                'is_mrp_scheduled': True
            })
        
        self.action_fill_all_stages()
        
        return True
    
    def remove_archived_orders_schedules(self):
        archived_orders_schedules = self.sudo().search([('order_id.active', '=', False), ('has_completed', '=', False)])
        _logger.error(f"Archived orders schedules: {archived_orders_schedules.mapped('order_id.name')}")
        scheduled_dates = []
        for schedule in archived_orders_schedules:
            if schedule.scheduled_date not in scheduled_dates:
                scheduled_dates.append(schedule.scheduled_date)
            schedule.unlink()
        
        _logger.error(f"Archived orders schedules: {scheduled_dates}")
        
        for scheduled_date in scheduled_dates:
            schedules = self.sudo().search([('scheduled_date', '=', scheduled_date)], order="scheduled_date asc, scheduled_order asc")
            order = 1
            for schedule in schedules:
                schedule.write({'scheduled_order': order})
                order += 1
        
        self.action_fill_all_stages(365)
        return True
    
    def schedule_mrp_production(self, mrp, day_capacity, today):
        mrp_schedule_stage = 'final_assembly'
        schedule = self.sudo().search([
            ('mrp_id', '=', mrp.id),
            ('scheduled_stage', '=', mrp_schedule_stage)
        ], limit = 1)
        
        if(schedule):
            scheduled_date = schedule.scheduled_date
        else:
            scheduled_date, scheduled_order = self.find_scheduled_date_and_order(mrp, mrp_schedule_stage, day_capacity, today)
            self.provide_slot_for_the_schedule(mrp, mrp_schedule_stage, scheduled_date, scheduled_order, day_capacity)
            self.create_schedules_for_final_assembly(mrp, scheduled_date)
        return True
    
    def find_scheduled_date_and_order(self, mrp, mrp_schedule_stage, day_capacity, current_date):
        nearset_schedule = self.find_schedule_based_on_queue(mrp, mrp_schedule_stage, current_date)
        
        if(nearset_schedule):
            
            expected_date = nearset_schedule.scheduled_date
            scheduled_order = nearset_schedule.scheduled_order + 1
            uncompleted_schedules = self.sudo().search([('scheduled_stage', '=', mrp_schedule_stage),('scheduled_date', '=', expected_date), ('has_completed', '=', False)], order='scheduled_order desc')
            uncompleted_count = sum(uncompleted_schedules.mapped('quantity'))
            
            #check if the nearset schedule is at the end and the daily capacity is already full
            last_mrp_schedule = self.sudo().search([('scheduled_stage', '=', mrp_schedule_stage),('scheduled_date', '=', expected_date)], order="scheduled_order desc",limit=1)
            if(last_mrp_schedule and last_mrp_schedule.id == nearset_schedule.id and uncompleted_count >= day_capacity):
                expected_date = self.add_working_days(expected_date, 1)
                scheduled_order = 1
           
            return expected_date, scheduled_order
        else:
            while(True):
                last_mrp_schedule = self.sudo().search([('scheduled_stage', '=', mrp_schedule_stage),('scheduled_date', '=', current_date)], order="scheduled_order desc",limit=1)
                
                if(not last_mrp_schedule):
                    return current_date, 1

                uncompleted_orders = self.sudo().search([('scheduled_stage', '=', mrp_schedule_stage),('scheduled_date', '=', current_date), ('has_completed', '=', False)])
                uncompleted_count = sum(uncompleted_orders.mapped('quantity'))

                if(uncompleted_count < day_capacity):
                    return current_date, last_mrp_schedule.scheduled_order + 1
                
                current_date = self.add_working_days(current_date, 1)
    
    def provide_slot_for_the_schedule(self, mrp, mrp_schedule_stage, date, order, day_capacity):
        self.increment_mrp_schedules(mrp_schedule_stage, date, order)
        uncompleted_count = mrp.product_qty
        
        
        while(True):
            uncompleted_schedules = self.sudo().search([('scheduled_stage', '=', mrp_schedule_stage),('scheduled_date', '=', date), ('has_completed', '=', False)], order='scheduled_order desc')
            uncompleted_count += sum(uncompleted_schedules.mapped('quantity'))
            
            if uncompleted_count <= day_capacity:
                break
            
            date = self.add_working_days(date, 1)
            for schedule in uncompleted_schedules:
                
                if uncompleted_count - schedule.quantity <= day_capacity:
                    uncompleted_count = 0
                    break
                
                schedule.prepone_or_postpone_schedule(date, 1, False, True)
                uncompleted_count -= schedule.quantity
            
                
    def find_schedule_based_on_queue(self, mrp, mrp_schedule_stage, current_date):
        
        schedule = self.sudo().search([
            ('scheduled_stage', '=', mrp_schedule_stage),
            ('queue_no', '<=', mrp.mrp_queue_no),
            ('scheduled_date', '>=', current_date),
        ], limit=1, order='queue_no desc, scheduled_date desc, scheduled_order desc')
        
        if schedule:
            return schedule
        
        return False
        
           
    def create_schedule_from_mrp(self, mrp, mrp_schedule_stage, expected_schedule_date, scheduled_date, scheduled_order):
        self.create({
            'planned_date': expected_schedule_date,
            'scheduled_date': scheduled_date,
            'scheduled_order': scheduled_order,
            'mrp_id': mrp.id,
            'scheduled_stage': mrp_schedule_stage,
        })  
    
    def get_mrp_state_index(self, mrp_state):
        for index, state in enumerate(self.mrp_production_states):
            if isinstance(state, list):
                if mrp_state in state:
                    return index
            else:
                if mrp_state == state:
                    return index
        return -1
    
    def get_mrp_schedules_stage(self, mrp_state):
        state = mrp_state[0] if isinstance(mrp_state, list) and mrp_state else mrp_state
        
        return self.status_map[state]
                
    @api.model
    def create_schedules_for_final_assembly(self, mrp, final_assembly_date):
        """Auto-create schedules with final assembly fixed at planned date"""
        
        today = odoo_fields.Date.today()
        schedules = []
        final_assembly_index = self.mrp_schedules_stages.index('final_assembly')
        
        current_stage = mrp.state
        scheduled_stage = self.status_map.get(current_stage, 'design')
        
        current_stage_index = self.mrp_schedules_stages.index(scheduled_stage) if scheduled_stage in self.mrp_schedules_stages else 0

        for idx, stage in enumerate(self.mrp_schedules_stages):
            if(idx < current_stage_index):
                continue
            
            if idx < final_assembly_index:
                scheduled_date = self.substract_working_days(final_assembly_date, final_assembly_index - idx)
            elif idx >= final_assembly_index:
                scheduled_date = final_assembly_date

            # Prevent past dates unless explicitly allowed
            planned_date = max(scheduled_date, today)

            schedules.append({
                'mrp_id': mrp.id,
                'scheduled_stage': stage,
                'scheduled_date': planned_date,
                'planned_date': scheduled_date,
                'queue_no': mrp.mrp_queue_no
            })

        self.push_to_schedules(schedules)
        
        return True
    
    def action_fill_all_stages(self, days_to_check = 7):
        day_capacity = self.env['capacity.details'].search([]).capacity
        check_dates = []
        current_date = odoo_fields.Date.today()

        while len(check_dates) < days_to_check:
            if current_date:
                check_dates.append(current_date)
            current_date = self.add_working_days(current_date, 1)
        
        
        # For each stage except fg_credited
        for stage in self.mrp_schedules_stages:
            # Check capacity for each target date
            for target_date in check_dates:
               
                schedules = self.sudo().search([
                    ('scheduled_stage', '=', stage),
                    ('scheduled_date', '=', target_date),
                    ('has_completed', '=', False)
                ])
                
                current_qty = sum(schedules.mapped('quantity'))
                
                schedules_count = self.sudo().search_count([
                    ('scheduled_stage', '=', stage),
                    ('scheduled_date', '=', target_date)
                ])
                
                if current_qty >= day_capacity:
                    continue  
                    
                available_slots = day_capacity - current_qty
                
                # _logger.error(f"Target date: {target_date}")
                # _logger.error(f"Stage: {stage}")
                # _logger.error(f"Current quantity: {current_qty}")
                # _logger.error(f"Day capacity: {day_capacity}")
                # _logger.error(f"Available slots: {available_slots}")
                
                # Find schedules that can be preponed
                schedules_to_prepone = self.sudo().search([
                    ('scheduled_stage', '=', stage),
                    ('scheduled_date', '>=', self.add_working_days(target_date, 1)),
                    ('has_completed', '=', False)
                ], limit=available_slots, order='queue_no asc, scheduled_date asc, scheduled_order asc')
                
                # _logger.error(f"Schedules to prepone: {schedules_to_prepone}")
            
                # Prepone each schedule
                new_order = schedules_count + 1
                for schedule in schedules_to_prepone:
                    try:
                        schedule.prepone_or_postpone_schedule(target_date, new_order, False)
                        new_order += 1
                    except Exception as e:
                        _logger.error(
                            "Error preponing schedule %s to date %s: %s", 
                            schedule.id, target_date, str(e)
                            )
                    current_qty += schedule.quantity
                    if current_qty > day_capacity:
                        break
    
    def push_to_schedules(self, schedules):
        """
            Push new schedules to database with proper ordering.
            Fetches existing schedules for the same (planned_date, stage) combinations,
            re-orders all together, and updates scheduled_order accordingly.
        """
       
        grouped_new = defaultdict(list)
        
        for schedule in schedules:
            key = (schedule['scheduled_date'], schedule['scheduled_stage'])
            grouped_new[key].append(schedule)
        
        for (planned_date, stage), new_schedules in grouped_new.items():
            # Fetch existing schedules for this (planned_date, stage) combination
            existing_schedules = self.env['mrp.schedule'].search([
                ('scheduled_date', '=', planned_date),
                ('scheduled_stage', '=', stage)
            ])
            
            existing_list = []
            for existing in existing_schedules:
                existing_list.append({
                    'id': existing.id,
                    'mrp_id': existing.mrp_id.id,
                    'scheduled_stage': existing.scheduled_stage,
                    'scheduled_date': existing.scheduled_date,
                    'planned_date': existing.planned_date,
                    'queue_no': existing.queue_no,
                    '_is_existing': True
                })
            
            # Mark new schedules
            for schedule in new_schedules:
                schedule['_is_existing'] = False
            
            # Combine all schedules
            all_schedules = existing_list + new_schedules
            
            # Calculate delay and sort
            for schedule in all_schedules:
                expected_date = schedule['planned_date']
                delay = (planned_date - expected_date).days if planned_date and expected_date else 0
                schedule['_delay'] = delay
            
            # Sort by: expected date (ascending), then delay (descending)
            all_schedules_sorted = sorted(
                all_schedules,
                key=lambda x: (x['planned_date'], x.get('queue_no', 0), -x['_delay'])
            )
            
            # Assign new scheduled_order
            for order, schedule in enumerate(all_schedules_sorted, start=1):
                if schedule['_is_existing']:
                    # Update existing record
                    existing_record = self.env['mrp.schedule'].browse(schedule['id'])
                    existing_record.write({'scheduled_order': order})
                else:
                    # Create new record with scheduled_order
                    schedule['scheduled_order'] = order
                    # Clean up temporary fields
                    del schedule['_is_existing']
                    del schedule['_delay']
                    self.env['mrp.schedule'].create(schedule)
        
        return True
    

class MrpScheduleMultiReschedule(models.TransientModel):
    _name = 'mrp.schedule.multi.reschedule'
    _description = 'Reschedule Multiple Manufacturing Orders'

    schedule_ids = odoo_fields.Many2many('mrp.schedule', string='Selected Schedules')
    new_scheduled_date = odoo_fields.Date(string="New Schedule Date", required=True)
    warning_message = odoo_fields.Text(string="Warning", readonly=True)
    
    def reschedule_selected(self):
        if not self.new_scheduled_date:
            raise ValidationError(_("Please select a new schedule date."))

        # Check if date is valid
        weekday = self.new_scheduled_date.weekday()
        holiday = self.env["holiday.master"].sudo().search([("date", "=", self.new_scheduled_date)])
        if weekday > 5 or holiday:
            raise ValidationError(_("Selected date is a holiday or weekend"))
     
        for i, schedule in enumerate(self.schedule_ids):
            if schedule.has_completed:
                continue
           
            schedule.prepone_or_postpone_schedule(self.new_scheduled_date, schedule.scheduled_order)
        
        return { 'type': 'ir.actions.act_window_close' }
    
    
class MrpScheduleOverride(models.TransientModel):
    _name = 'mrp.schedule.override'
    _description = 'MRP Schedule Override Wizard'

    user_id = odoo_fields.Many2one('res.users', string='User', default=lambda self: self.env.user)
    mrp_id = odoo_fields.Many2one('mrp.production', string='Manufacturing Order')
    mrp_schedules = odoo_fields.One2many('mrp.schedule.override.line', 'wizard_id', string='Schedules')
    order_id = odoo_fields.Many2one('sale.order', string='Order', related="mrp_id.order_id")
    sap_item_code = odoo_fields.Char('SAP Item code',related="mrp_id.sap_code_sale_char", store=True)

    def submit_override_schedules_wizard(self):
        mrp_schedules_stages = [
            'design',
            'planning',
            'punching',
            'bending',
            'sub_assembly',
            'coloring',
            'coloring_sent',
            'coloring_quality_approval',
            'final_assembly',
            'quality_apporval',
            'fg_credited',
        ]
        
        # check if any schedule new_scheduled_date should not be less than today
        today = odoo_fields.Date.today()
        for line in self.mrp_schedules:
            if line.new_scheduled_date < today:
                raise ValidationError(_("You cannot set a date before today."))
            
        # check if any schedule new_scheduled_order should not be less than 1
        for line in self.mrp_schedules:
            if line.new_scheduled_order < 1:
                raise ValidationError(_("You cannot set a date before today."))
            
        # Ensure new schedule date is not less than its previous stage schedule date
        for line in self.mrp_schedules:
            schedule = line.schedule_id
            current_stage_index = mrp_schedules_stages.index(schedule.scheduled_stage)
            
            if current_stage_index > 0:  # Check only if there is a previous stage
                previous_stage = mrp_schedules_stages[current_stage_index - 1]
                previous_stage_schedule = self.env['mrp.schedule'].search([
                    ('mrp_id', '=', schedule.mrp_id.id),
                    ('scheduled_stage', '=', previous_stage)
                ], limit=1)
                
                if previous_stage_schedule and line.new_scheduled_date < previous_stage_schedule.scheduled_date:
                    raise ValidationError(_(
                    "The new schedule date for stage '%s' cannot be earlier than the schedule date of its previous stage '%s'."
                    ) % (schedule.scheduled_stage, previous_stage))
                
                schedule.schedule_to_specific_date(line.new_scheduled_date, line.new_scheduled_order)
                schedule.update({
                    'manually_rescheduled': True,
                })
                  

class MrpScheduleOverrideLine(models.TransientModel):
    _name = 'mrp.schedule.override.line'
    _description = 'MRP Schedule Override Line'

    wizard_id = odoo_fields.Many2one('mrp.schedule.override', string='Wizard')
    schedule_id = odoo_fields.Many2one('mrp.schedule', string='Schedule')
    scheduled_stage = odoo_fields.Selection('Stage', related="schedule_id.scheduled_stage")
    planned_date = odoo_fields.Date(string='Planned Date', related="schedule_id.planned_date")
    scheduled_order = odoo_fields.Integer(string='Current S.No', related="schedule_id.scheduled_order")
    has_completed = odoo_fields.Boolean(string='Has Completed', related="schedule_id.has_completed")
    new_scheduled_order = odoo_fields.Integer(string='New S.No', default=0)
    scheduled_date = odoo_fields.Date(string='Current Date', related="schedule_id.scheduled_date")
    new_scheduled_date = odoo_fields.Date(string='New Date')
    

    