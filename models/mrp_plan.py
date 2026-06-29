from odoo import api, fields, models, _
from odoo.exceptions import UserError
from datetime import datetime, timedelta
import logging

_logger = logging.getLogger(__name__)

class MrpPlan(models.Model):
    _name = 'mrp.plan'
    _description = "Mrp Plan"
    
    _rec_name = 'date'
    
    status = fields.Selection([
        ('draft', 'Draft'),
        ('done', 'Done'),
        ('approved', 'Approved')
    ], "Status", default="draft")
       
    date = fields.Date(string="Date")
    mrp_ids = fields.One2many('mrp.production', 'mrp_plan_id', string="Manufacturing Orders")
    planned_count = fields.Integer(string="Planned Qty", compute="_compute_planned_count")
    is_past_plan = fields.Boolean(string="Is Past Plan", compute="_compute_is_past_plan")
    
    _sql_constraints = [
        ('unique_date', 'unique(date)', 'The date must be unique for each plan.')
    ]
    
    def _compute_is_past_plan(self):
        for record in self:
            if record.date and record.date < datetime.today().date():
                record.is_past_plan = True
            else:
                record.is_past_plan = False
    
    
    def _compute_planned_count(self):
        for record in self:
            record.planned_count = sum(record.mrp_ids.mapped('product_qty'))

    def _is_holiday_or_weekend(self, date):
        # Replace with your holiday model if needed
        holidays = self.env['holiday.master'].search([('date', '=', date)])
        if isinstance(date, str):
            date = datetime.strptime(date, "%Y-%m-%d")
        weekday = date.weekday()
        return bool(holidays) or weekday >= 6  #6=Sunday

    @api.model
    def create(self, vals):
        date = vals.get('date')
        
        if date and isinstance(date, str):
            date = datetime.strptime(date, "%Y-%m-%d").date()
        
        if date and date < datetime.today().date():
            raise UserError(_("The date cannot be in the past. Please choose a future date."))
        
        if date and self._is_holiday_or_weekend(date):
            raise UserError(_("Selected date is a holiday or weekend. Please choose another date."))
        mrp_ids = vals.get('mrp_ids', [])
        
        if mrp_ids:
            mrp_ids_data = self.env['mrp.production'].browse(
                [id for x in mrp_ids if x[0] == 6 and isinstance(x[2], list) for id in x[2]]
            )
            for mrp in mrp_ids_data:
                if mrp.mrp_plan_id and mrp.mrp_plan_id.id != self.id:
                    raise UserError(_("Manufacturing Order %s is already linked to another plan dated %s. Please remove it from the other plan before updating here.") % (mrp.name, mrp.mrp_plan_id.date.strftime('%Y-%m-%d') if mrp.mrp_plan_id.date else 'N/A'))
        return super(MrpPlan, self).create(vals)

    def write(self, vals):
        date = vals.get('date', self.date)
        
        if date and isinstance(date, str):
            date = datetime.strptime(date, "%Y-%m-%d").date()
        
        if date and date < datetime.today().date():
            raise UserError(_("The date cannot be in the past. Please choose a future date."))
        
        if date and self._is_holiday_or_weekend(date):
            raise UserError(_("Selected date is a holiday or weekend. Please choose another date."))
        mrp_ids = vals.get('mrp_ids')
        if mrp_ids:
            new_mrp_ids = []
            for x in mrp_ids:
                if x[0] == 4:  # (4, id) is link to existing
                    new_mrp_ids.append(x[1])  # x[1] contains the id in this case
                elif x[0] == 6:  # (6, False, [ids]) is replace with these ids
                    new_mrp_ids.extend(x[2])  # x[2] contains the list of ids
            mrp_ids_data = self.env['mrp.production'].browse(new_mrp_ids)
            for mrp in mrp_ids_data:
                if mrp.mrp_plan_id and mrp.mrp_plan_id.id != self.id:
                    raise UserError(_("Manufacturing Order %s is already linked to another plan dated %s. Please remove it from the other plan before updating here.") % (mrp.name, mrp.mrp_plan_id.date.strftime('%Y-%m-%d') if mrp.mrp_plan_id.date else 'N/A'))
        return super(MrpPlan, self).write(vals)
    
    def action_mark_as_done(self):
        # day_capacity = self.env['capacity.details'].search([]).capacity
        
        for rec in self:
            
            #cannot mark as done if the date is in the past
            if rec.date < datetime.today().date():
                raise UserError(_("Cannot mark as done. The plan date is in the past."))
            
            if not rec.mrp_ids:
                raise UserError(_("Please add Manufacturing Orders"))
            
            total_qty = sum(rec.mrp_ids.mapped('product_qty'))
            
            # if total_qty > day_capacity:
            #     raise UserError(_("Total quantity of Manufacturing Orders exceeds the day's capacity. Please adjust the orders accordingly."))
            
            if total_qty == 0:
                raise UserError(_("Total quantity of Manufacturing Orders cannot be zero. Please add valid orders."))
            
            rec.status = 'done'
            
    def action_approve(self):
        # day_capacity = self.env['capacity.details'].search([]).capacity
        
        for rec in self:
            #cannot approve if the date is in the past
            if rec.date < datetime.today().date():
                raise UserError(_("Cannot approve. The plan date is in the past."))
            
            if not rec.mrp_ids:
                raise UserError(_("Please add Manufacturing Orders"))
            
            total_qty = sum(rec.mrp_ids.mapped('product_qty'))
            
            # if total_qty > day_capacity:
            #     raise UserError(_("Total quantity of Manufacturing Orders exceeds the day's capacity. Please adjust the orders accordingly."))
            
            if total_qty == 0:
                raise UserError(_("Total quantity of Manufacturing Orders cannot be zero. Please add valid orders."))
            
            for mo in rec.mrp_ids.sorted('schedule_sequence'):
                mo.action_schedule_items(rec.date)
            rec.status = 'approved'
            
    def action_set_to_draft(self):
        for rec in self:
            #cannot set to draft if the date is in the past\
            if rec.date < datetime.today().date():
                raise UserError(_("Cannot set to draft. The plan date is in the past."))
            
            rec.status = 'draft'
            rec.mrp_ids.action_unlink_schedules()

    def _get_next_working_day(self, start_date, days_ahead=1):
        """Get the next working day after the given number of days"""
        from datetime import timedelta
        
        current_date = start_date
        days_count = 0
        
        while days_count < days_ahead:
            current_date += timedelta(days=1)
            if not self._is_holiday_or_weekend(current_date):
                days_count += 1
        
        return current_date

    @api.model
    def _cron_auto_create_daily_plan(self):
        
        today = fields.Date.today()
        
        # Skip if it's a holiday or weekend
        if self._is_holiday_or_weekend(today):
            return
        
        # Get day capacity
        day_capacity_record = self.env['capacity.details'].search([], limit=1)
        day_capacity = day_capacity_record.capacity if day_capacity_record else 40

        # Fetch all available MRP orders that need to be scheduled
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
            ('mrp_plan_id', '=', False)
        ], order='mrp_queue_no asc, serial_no asc')

        if not mrp_orders:
            return True

        mrp_orders = list(mrp_orders)
        total_orders = len(mrp_orders)
        mo_index = 0
        plan_date = today

        while mo_index < total_orders:
            
            # Check if plan already exists for this date
            mrp_plan = self.search([('date', '=', plan_date)], limit=1)
            if not mrp_plan:
                day_accumulated_qty = 0
                selected_mos = []
                sequence = 1
                while mo_index < total_orders and day_accumulated_qty < day_capacity:
                    mo = mrp_orders[mo_index]
                    mo.schedule_sequence = sequence
                    selected_mos.append(mo.id)
                    
                    sequence += 1
                    day_accumulated_qty += mo.product_qty
                    mo_index += 1
                    
                    if day_accumulated_qty > day_capacity and day_accumulated_qty > 0:
                        break

                if selected_mos:
                    mrp_plan = self.create({
                        'date': plan_date,
                        'status': 'approved',
                        'mrp_ids': [(6, 0, selected_mos)],
                    })
            
            if mrp_plan and mrp_plan.status == 'approved':
                for mo in mrp_plan.mrp_ids.sorted('schedule_sequence'):
                    mo.action_schedule_items(mrp_plan.date)
                
            plan_date = self._get_next_working_day(plan_date, 1)
            
        self.env['mrp.schedule'].action_fill_all_stages()

        return True
