# -*- coding: utf-8 -*-
"""Report-shaped JSON APIs for Group 4 FCDRR / logistics (ESM + ops).

Auth: HTTP headers ``login`` / ``password`` (same as /ampath/inventory/*).

Query params (all required unless noted):
    company_external_id  – OpenMRS location UUID (ir.model.data init module)
    date_from            – YYYY-MM-DD
    date_to              – YYYY-MM-DD
"""
import logging
from datetime import datetime

from odoo import fields, http
from odoo.http import request

from .inventory import InventoryController

_logger = logging.getLogger(__name__)

# URL slug → ampath.fcdr.report.service report_code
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

# MOH 647 letter columns → descriptive keys for JSON consumers (PDF/Excel keep A–J).
COLUMN_LETTER_TO_NAME = {
    'A': 'beginning_balance',
    'B': 'quantity_received',
    'C': 'total_quantity_issued',
    'D': 'losses',
    'E': 'positive_adjustments',
    'F': 'negative_adjustments',
    'G': 'physical_count',
    'H': 'near_expiry_quantity',
    'I': 'earliest_expiry',
    'J': 'days_out_of_stock',
}


def lines_with_named_columns(lines):
    """Replace A–J letter keys with snake_case names; leave other fields intact."""
    named = []
    for line in lines or []:
        out = dict(line)
        for letter, key in COLUMN_LETTER_TO_NAME.items():
            if letter in out:
                out[key] = out.pop(letter)
        named.append(out)
    return named


class InventoryReportsController(InventoryController):

    def _parse_date(self, value, field_name):
        if not value:
            return None, self._json_response(
                {'error': '%s is required (YYYY-MM-DD).' % field_name},
                status=400,
            )
        try:
            return fields.Date.to_date(value), None
        except Exception:
            try:
                return datetime.strptime(value, '%Y-%m-%d').date(), None
            except ValueError:
                return None, self._json_response(
                    {'error': '%s must be YYYY-MM-DD.' % field_name},
                    status=400,
                )

    def _resolve_report_context(self, env, kw):
        company_external_id = (kw.get('company_external_id') or '').strip()
        if not company_external_id:
            return None, None, None, self._json_response(
                {'error': 'company_external_id (OpenMRS order location UUID) is required.'},
                status=400,
            )
        company = self._resolve_company(env, company_external_id)
        if not company:
            return None, None, None, self._json_response(
                {'error': 'No company found for external ID "%s".' % company_external_id},
                status=404,
            )
        date_from, err = self._parse_date(kw.get('date_from'), 'date_from')
        if err:
            return None, None, None, err
        date_to, err = self._parse_date(kw.get('date_to'), 'date_to')
        if err:
            return None, None, None, err
        if date_from > date_to:
            return None, None, None, self._json_response(
                {'error': 'date_from must be on or before date_to.'},
                status=400,
            )
        return company, date_from, date_to, None

    def _serve_report(self, slug, **kw):
        uid = self._authenticate()
        if not uid:
            return self._json_response(
                {'error': 'Authentication failed. Provide login and password headers.'},
                status=401,
            )
        report_code = REPORT_SLUGS.get(slug)
        if not report_code:
            return self._json_response(
                {'error': 'Unknown report "%s".' % slug},
                status=404,
            )
        env = request.env
        company, date_from, date_to, error = self._resolve_report_context(env, kw)
        if error:
            return error
        try:
            payload = env['ampath.fcdr.report.service'].sudo().build_report(
                report_code, company, date_from, date_to
            )
        except Exception:
            _logger.exception('Failed building report %s', slug)
            return self._json_response(
                {'error': 'Failed to build report "%s".' % slug},
                status=500,
            )
        if isinstance(payload, dict) and 'lines' in payload:
            payload = dict(payload)
            payload['lines'] = lines_with_named_columns(payload.get('lines'))
        return self._json_response(payload)

    @http.route(
        '/ampath/inventory/reports/moh647',
        type='http',
        auth='none',
        methods=['GET'],
        csrf=False,
    )
    def report_moh647(self, **kw):
        return self._serve_report('moh647', **kw)

    @http.route(
        '/ampath/inventory/reports/moh710-logistics',
        type='http',
        auth='none',
        methods=['GET'],
        csrf=False,
    )
    def report_moh710_logistics(self, **kw):
        return self._serve_report('moh710-logistics', **kw)

    @http.route(
        '/ampath/inventory/reports/moh730b',
        type='http',
        auth='none',
        methods=['GET'],
        csrf=False,
    )
    def report_moh730b(self, **kw):
        return self._serve_report('moh730b', **kw)

    @http.route(
        '/ampath/inventory/reports/tb-fcdrr',
        type='http',
        auth='none',
        methods=['GET'],
        csrf=False,
    )
    def report_tb_fcdrr(self, **kw):
        return self._serve_report('tb-fcdrr', **kw)

    @http.route(
        '/ampath/inventory/reports/moh743',
        type='http',
        auth='none',
        methods=['GET'],
        csrf=False,
    )
    def report_moh743(self, **kw):
        return self._serve_report('moh743', **kw)

    @http.route(
        '/ampath/inventory/reports/moh643b',
        type='http',
        auth='none',
        methods=['GET'],
        csrf=False,
    )
    def report_moh643b(self, **kw):
        return self._serve_report('moh643b', **kw)

    @http.route(
        '/ampath/inventory/reports/moh747a',
        type='http',
        auth='none',
        methods=['GET'],
        csrf=False,
    )
    def report_moh747a(self, **kw):
        return self._serve_report('moh747a', **kw)

    @http.route(
        '/ampath/inventory/reports/moh734',
        type='http',
        auth='none',
        methods=['GET'],
        csrf=False,
    )
    def report_moh734(self, **kw):
        return self._serve_report('moh734', **kw)
