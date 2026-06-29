from odoo import fields, models


class SaleOrderInherit(models.Model):
    _inherit = "sale.order"
    
    mrp_schedules = fields.One2many('mrp.schedule', 'order_id', string='Schedules')
    
    def cron_handle_mrp_schedules(self):
        orders = self.env['sale.order'].sudo().search([('queue_no_updated', '=', True),('is_archived', '=', False)])
        for order in orders:
            for schedule in order.mrp_schedules:
                if not schedule.has_completed:
                    schedule.decrement_mrp_schedules(schedule.scheduled_stage, schedule.scheduled_date, schedule.scheduled_order)
                    schedule.unlink()
       
            mrps = self.env['mrp.production'].sudo().search([('origin', '=', order.name),('is_archived', '=', False)])
        
            mrps.update({
                'is_mrp_scheduled':  False
            })
            
            order.update({
                'queue_no_updated':  False
            })
            
        # self.env['mrp.schedule'].sudo().cron_schedule_manufacturing_orders(handle_past_schedules = False)
        self.env['sale.order'].sudo().cron_set_tentive_delivery_date(False)