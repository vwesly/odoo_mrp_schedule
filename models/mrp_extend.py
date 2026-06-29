from odoo import fields, models, _
from odoo.exceptions import ValidationError
import logging
_logger = logging.getLogger(__name__)


class MrpProductionInherit(models.Model):
    """ Manufacturing Orders """
    _inherit = 'mrp.production'
    _description = 'Production Order'
    
    mrp_schedules = fields.One2many('mrp.schedule', 'mrp_id', string='Schedules')
    schedule_sequence = fields.Integer(string='Schedule Sequence', default=0)
    
    status_map = {
        'draft': 'design',
        'confirmed': 'design',
        'design_stage': 'design',
        'design_completed': 'design',
        'planning': 'planning',
        'planning_approved' :'planning',
        'ready_for_punching': 'punching',
        'punching_done': 'punching',
        'bending_done': 'bending',
        'sub_assembly': 'sub_assembly',
        'coloring_set': 'coloring',
        'coloring_sent': 'coloring_sent',
        'color_sent': 'coloring_sent',
        'coloring_completed': 'coloring_sent',
        'coloring_quality_approved': 'coloring_quality_approval',
        'final_assembly': 'final_assembly',
        'to_close': 'quality_apporval',
        'done': 'fg_credited',
    }
    
    def action_schedule_items(self, date):
        for record in self:
            self.env['mrp.schedule'].create_schedules_for_final_assembly(record, date)
            
    def action_unlink_schedules(self):
        for record in self:
            schedules = self.env['mrp.schedule'].search([('mrp_id', '=', record.id)])
            schedules.unlink()
            
        self.env['mrp.schedule'].repair_mrp_schedules()
        
    def check_stage(self, stage):
        skip_validation = self.env['ir.config_parameter'].sudo().get_param('ind_mrp_extend.skip_stage_wise_validation')
        if skip_validation == 'True':
            return True
        super(MrpProductionInherit, self).check_stage(stage)
        schedule_stage = self.status_map[stage]
        schedule = self.env['mrp.schedule'].search([('mrp_id', '=', self.id), ('scheduled_stage', '=', schedule_stage)], limit=1)
        if not schedule or schedule.scheduled_date != fields.Date.today():
            raise ValidationError(_("Cannot proceed to the next stage. Please schedule the manufacturing order for today."))
            


        