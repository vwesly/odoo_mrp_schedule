# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': 'Manufacturing Schedule',
    'version': '1.0',
    'author' : 'Bhea Technologies Pvt Ltd',
    'website': 'https://bhea.com',
    'category': 'Manufacture',
    'summary': 'Scheduling in Manufacturing',
    'description': """
This module implemets the feature of scheduling in Manufacturing
    """,
    'depends': ['base', 'mrp', 'ind_mrp_extend', 'ind_sales_mrp'],
    'data': [
        'security/ir.model.access.csv',
        'security/schedule_security.xml',
        'views/manufacturing_schedule_views.xml',
        'views/mrp_views.xml',
        'report/mrp_schedule.xml',
        "views/mrp_plan_views.xml",
        'data/cron.xml'
    ],
    'qweb': [
        'static/src/xml/custom_serach_panel.xml'
    ],
    'installable': True,
    'auto_install': False
}
