# -*- coding: utf-8 -*-

from odoo import api, fields, models


REPORT_CODES = [
    ('moh647', 'MOH 647'),
    ('moh710_logistics', 'MOH 710 Logistics'),
    ('moh730b', 'MOH 730B'),
    ('tb_fcdrr', 'TB FCDRR'),
    ('moh743', 'MOH 743 Rev 2026'),
    ('moh643b', 'MOH 643B'),
    ('moh747a', 'MOH 747A'),
    ('moh734', 'MOH 734'),
]


class AmpathFcdrCommodity(models.Model):
    _name = 'ampath.fcdr.commodity'
    _description = 'FCDRR Report Commodity Row'
    _order = 'report_code, sequence, id'

    report_code = fields.Selection(REPORT_CODES, required=True, index=True)
    sequence = fields.Integer(required=True, default=10, index=True)
    code = fields.Char(required=True, index=True)
    name = fields.Char(required=True)
    section = fields.Char()
    unit_of_issue = fields.Char()
    khis_id = fields.Char(string='KHIS data element id', index=True)
    active = fields.Boolean(default=True)
    product_line_ids = fields.One2many(
        'ampath.fcdr.commodity.product',
        'commodity_id',
        string='Product mappings',
    )
    is_mapped = fields.Boolean(compute='_compute_is_mapped', store=True)

    _sql_constraints = [
        (
            'ampath_fcdr_commodity_report_code_uniq',
            'unique(report_code, code)',
            'Commodity code must be unique per report.',
        ),
    ]

    @api.depends('product_line_ids', 'product_line_ids.product_id')
    def _compute_is_mapped(self):
        for row in self:
            row.is_mapped = bool(row.product_line_ids.filtered('product_id'))

    def name_get(self):
        result = []
        for row in self:
            result.append((row.id, '%s [%s]' % (row.name, row.report_code)))
        return result


class AmpathFcdrCommodityProduct(models.Model):
    _name = 'ampath.fcdr.commodity.product'
    _description = 'FCDRR Commodity Product Mapping'
    _order = 'id'

    commodity_id = fields.Many2one(
        'ampath.fcdr.commodity',
        required=True,
        ondelete='cascade',
        index=True,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Product',
        required=True,
        ondelete='restrict',
        index=True,
    )
    uom_id = fields.Many2one(
        'uom.uom',
        string='Report UoM override',
    )

    _sql_constraints = [
        (
            'ampath_fcdr_commodity_product_uniq',
            'unique(commodity_id, product_id)',
            'A product can only be mapped once per commodity.',
        ),
    ]
