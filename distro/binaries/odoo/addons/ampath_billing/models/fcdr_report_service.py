# -*- coding: utf-8 -*-
"""Report aggregators: shared builders for JSON APIs and thin PDF wizards."""

from odoo import api, models

from .fcdr_stock_mixin import UNMAPPED

# JSON report keys (URL slug) → internal report_code / builder
REPORT_SLUGS = {
    'moh647': 'moh647',
    'moh710-logistics': 'moh710_logistics',
    'moh730b': 'moh730b',
    'tb-fcdrr': 'tb_fcdrr',
    'moh743': 'moh743',
    'moh643b': 'moh643b',
    'moh747a': 'moh747a',
    'moh734': 'moh734',
}

REPORT_TITLES = {
    'moh647': 'MOH 647 Facility Tracer HPT',
    'moh710_logistics': 'MOH 710 Vaccines Logistics',
    'moh730b': 'MOH 730B Facility CDRR',
    'tb_fcdrr': 'TB FCDRR',
    'moh743': 'MOH 743 Malaria Commodities Rev 2026',
    'moh643b': 'MOH 643B Lab FCDRR',
    'moh747a': 'MOH 747A Contraceptives FCDRR',
    'moh734': 'MOH 734 Nutrition FCDRR',
}

# Antigen label → match tokens against vaccine product display names
MOH710_ANTIGENS = [
    {'code': 'BCG', 'name': 'BCG', 'tokens': ('bcg',)},
    {'code': 'OPV', 'name': 'OPV', 'tokens': ('opv',)},
    {'code': 'IPV', 'name': 'IPV', 'tokens': ('ipv',)},
    {
        'code': 'PENTA',
        'name': 'DPT+HIB+HEP B',
        'tokens': ('penta', 'dpt', 'hib', 'hep b', 'hexavalent'),
    },
    {
        'code': 'PCV',
        'name': 'Pneumococcal',
        'tokens': ('pneumococal', 'pneumococcal', 'pcv'),
    },
    {'code': 'ROTA', 'name': 'Rotavirus', 'tokens': ('rota',)},
    {'code': 'MEASLES', 'name': 'Measles', 'tokens': ('measles', 'mr ', ' mmr')},
    {'code': 'YF', 'name': 'Yellow Fever', 'tokens': ('yellow fever', 'yf')},
    {'code': 'TT', 'name': 'Tetanus Toxoid', 'tokens': ('tetanus', 'tt ', 'td ')},
    {
        'code': 'VITA100',
        'name': 'Vitamin A 100,000 IU',
        'tokens': ('vitamin a 100', 'vit a 100', '100,000'),
    },
    {
        'code': 'VITA200',
        'name': 'Vitamin A 200,000 IU',
        'tokens': ('vitamin a 200', 'vit a 200', '200,000'),
    },
    {
        'code': 'VITA50',
        'name': 'Vitamin A 50,000 IU',
        'tokens': ('vitamin a 50', 'vit a 50', '50,000'),
    },
    {'code': 'HPV', 'name': 'HPV', 'tokens': ('hpv',)},
]


class AmpathFcdrReportService(models.AbstractModel):
    _name = 'ampath.fcdr.report.service'
    _description = 'FCDRR Report Aggregators'
    _inherit = ['ampath.fcdr.stock.mixin']

    def _company_external_id(self, company):
        imd = self.env['ir.model.data'].sudo().search(
            [
                ('model', '=', 'res.company'),
                ('res_id', '=', company.id),
                ('module', '=', 'init'),
            ],
            limit=1,
        )
        return imd.name if imd else False

    def _company_payload(self, company):
        return {
            'id': company.id,
            'external_id': self._company_external_id(company),
            'name': company.name,
            'mfl_code': company.x_mfl_code or False,
        }

    def _envelope(self, report_code, company, date_from, date_to, lines):
        return {
            'report': report_code.replace('_', '-') if report_code != 'moh710_logistics' else 'moh710-logistics',
            'title': REPORT_TITLES.get(report_code, report_code),
            'company': self._company_payload(company),
            'date_from': fields_date(date_from),
            'date_to': fields_date(date_to),
            'lines': lines,
        }

    def _as_date(self, value):
        from odoo import fields as odoo_fields
        if not value:
            return value
        if hasattr(value, 'year') and not isinstance(value, str):
            return value
        return odoo_fields.Date.to_date(value)

    @api.model
    def build_report(self, report_code, company, date_from, date_to):
        """Build a full report envelope for any supported report_code."""
        date_from = self._as_date(date_from)
        date_to = self._as_date(date_to)
        builders = {
            'moh647': self._build_moh647,
            'moh710_logistics': self._build_moh710_logistics,
            'moh730b': self._build_commodity_fcdr,
            'tb_fcdrr': self._build_commodity_fcdr,
            'moh743': self._build_commodity_fcdr,
            'moh643b': self._build_commodity_fcdr,
            'moh747a': self._build_commodity_fcdr,
            'moh734': self._build_commodity_fcdr,
        }
        builder = builders.get(report_code)
        if not builder:
            raise ValueError('Unsupported report_code: %s' % report_code)
        if report_code in (
            'moh730b',
            'tb_fcdrr',
            'moh743',
            'moh643b',
            'moh747a',
            'moh734',
        ):
            lines = builder(report_code, company, date_from, date_to)
        else:
            lines = builder(company, date_from, date_to)
        return self._envelope(report_code, company, date_from, date_to, lines)

    def _build_moh647(self, company, date_from, date_to):
        tracers = self.env['ampath.moh647.tracer'].search(
            [('active', '=', True)],
            order='sequence',
        )
        location_ids = self._fcdr_company_internal_locations(company).ids
        lines = []
        current_section = None
        section_labels = dict(
            self.env['ampath.moh647.tracer']._fields['section'].selection
        )
        for tracer in tracers:
            if tracer.section != current_section:
                current_section = tracer.section
                lines.append(
                    {
                        'is_section': True,
                        'code': current_section,
                        'name': section_labels.get(current_section, current_section),
                        'section': current_section,
                        'mapped': False,
                        'A': None,
                        'B': None,
                        'C': None,
                        'D': None,
                        'E': None,
                        'F': None,
                        'G': None,
                        'H': None,
                        'I': None,
                        'J': None,
                        'extras': {},
                    }
                )
            products = tracer.product_line_ids.mapped('product_id')
            metrics = self._fcdr_compute_aj(
                company, date_from, date_to, products, location_ids=location_ids
            )
            lines.append(
                {
                    'is_section': False,
                    'code': str(tracer.sequence),
                    'name': tracer.name,
                    'unit_of_issue': tracer.unit_of_issue,
                    'section': tracer.section,
                    'sequence': tracer.sequence,
                    'mapped': metrics['mapped'],
                    'A': metrics['A'],
                    'B': metrics['B'],
                    'C': metrics['C'],
                    'D': metrics['D'],
                    'E': metrics['E'],
                    'F': metrics['F'],
                    'G': metrics['G'],
                    'H': metrics['H'],
                    'I': metrics['I'],
                    'J': metrics['J'],
                    'extras': {},
                }
            )
        return lines

    def _build_commodity_fcdr(self, report_code, company, date_from, date_to):
        commodities = self.env['ampath.fcdr.commodity'].search(
            [('report_code', '=', report_code), ('active', '=', True)],
            order='sequence, id',
        )
        location_ids = self._fcdr_company_internal_locations(company).ids
        lines = []
        current_section = object()
        for commodity in commodities:
            section = commodity.section or False
            if section and section != current_section:
                current_section = section
                lines.append(
                    {
                        'is_section': True,
                        'code': section,
                        'name': section,
                        'section': section,
                        'mapped': False,
                        'A': None,
                        'B': None,
                        'C': None,
                        'D': None,
                        'E': None,
                        'F': None,
                        'G': None,
                        'H': None,
                        'I': None,
                        'J': None,
                        'extras': {},
                    }
                )
            products = commodity.product_line_ids.mapped('product_id')
            metrics = self._fcdr_compute_aj(
                company, date_from, date_to, products, location_ids=location_ids
            )
            extras = {
                'khis_id': commodity.khis_id or False,
                'unit_of_issue': commodity.unit_of_issue or False,
            }
            if report_code == 'moh730b':
                extras['K'] = None  # re-supply placeholder
            line = {
                'is_section': False,
                'code': commodity.code,
                'name': commodity.name,
                'section': section,
                'sequence': commodity.sequence,
                'mapped': metrics['mapped'],
                'A': metrics['A'],
                'B': metrics['B'],
                'C': metrics['C'],
                'D': metrics['D'],
                'E': metrics['E'],
                'F': metrics['F'],
                'G': metrics['G'],
                'H': metrics['H'],
                'I': metrics['I'],
                'J': metrics['J'],
                'extras': extras,
            }
            lines.append(line)
        return lines

    def _vaccine_products(self, company):
        Product = self.env['product.product']
        domain = [('type', '=', 'product')]
        if 'x_ampath_vaccine' in Product._fields:
            domain = [
                ('type', '=', 'product'),
                '|',
                ('x_ampath_vaccine', '=', True),
                ('categ_id.x_ampath_vaccine_category', '=', True),
            ]
        return Product.search(domain)

    def _match_antigen_products(self, products, tokens):
        matched = self.env['product.product']
        for product in products:
            label = (product.display_name or product.name or '').lower()
            if any(tok in label for tok in tokens):
                matched |= product
        return matched

    def _vaccine_opening_balance(self, company, product, date_from):
        lines = self.env['ampath.vaccine.picking.line'].search(
            [
                ('picking_id.state', '=', 'done'),
                ('picking_id.company_id', '=', company.id),
                ('picking_id.date', '<', date_from),
                ('product_id', '=', product.id),
            ]
        )
        balance = 0.0
        for line in lines:
            mt = line.picking_id.movement_type
            if mt == 'receipt':
                balance += line.qty
            else:
                balance -= line.qty
        return balance

    def _vaccine_period_totals(self, company, products, date_from, date_to):
        lines = self.env['ampath.vaccine.picking.line'].search(
            [
                ('picking_id.state', '=', 'done'),
                ('picking_id.company_id', '=', company.id),
                ('picking_id.date', '>=', date_from),
                ('picking_id.date', '<=', date_to),
                ('product_id', 'in', products.ids),
            ]
        )
        received = issued = losses = 0.0
        for line in lines:
            mt = line.picking_id.movement_type
            if mt == 'receipt':
                received += line.qty
            elif mt == 'issue':
                issued += line.qty
            else:
                losses += line.qty
        return received, issued, losses

    def _build_moh710_logistics(self, company, date_from, date_to):
        products = self._vaccine_products(company)
        lines = []
        for antigen in MOH710_ANTIGENS:
            matched = self._match_antigen_products(products, antigen['tokens'])
            if not matched:
                lines.append(
                    {
                        'is_section': False,
                        'code': antigen['code'],
                        'name': antigen['name'],
                        'mapped': False,
                        'A': UNMAPPED,
                        'B': UNMAPPED,
                        'C': UNMAPPED,
                        'D': UNMAPPED,
                        'E': UNMAPPED,
                        'F': UNMAPPED,
                        'G': UNMAPPED,
                        'H': UNMAPPED,
                        'I': UNMAPPED,
                        'J': UNMAPPED,
                        'extras': {
                            'beginning': UNMAPPED,
                            'received': UNMAPPED,
                            'remaining': UNMAPPED,
                            'issued': UNMAPPED,
                            'losses': UNMAPPED,
                        },
                    }
                )
                continue
            beginning = sum(
                self._vaccine_opening_balance(company, p, date_from) for p in matched
            )
            received, issued, losses = self._vaccine_period_totals(
                company, matched, date_from, date_to
            )
            remaining = beginning + received - issued - losses
            # Map logistics onto A/B/C/D/G for a consistent table shape
            lines.append(
                {
                    'is_section': False,
                    'code': antigen['code'],
                    'name': antigen['name'],
                    'mapped': True,
                    'A': self._fcdr_round_qty(beginning),
                    'B': self._fcdr_round_qty(received),
                    'C': self._fcdr_round_qty(issued),
                    'D': self._fcdr_round_qty(losses),
                    'E': 0.0,
                    'F': 0.0,
                    'G': self._fcdr_round_qty(remaining),
                    'H': UNMAPPED,
                    'I': UNMAPPED,
                    'J': UNMAPPED,
                    'extras': {
                        'beginning': self._fcdr_round_qty(beginning),
                        'received': self._fcdr_round_qty(received),
                        'remaining': self._fcdr_round_qty(remaining),
                        'issued': self._fcdr_round_qty(issued),
                        'losses': self._fcdr_round_qty(losses),
                        'product_ids': matched.ids,
                    },
                }
            )
        return lines


def fields_date(value):
    if hasattr(value, 'isoformat'):
        return value.isoformat()
    return str(value) if value else False
