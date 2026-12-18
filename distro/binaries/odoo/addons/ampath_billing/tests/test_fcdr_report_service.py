# -*- coding: utf-8 -*-
"""Lightweight smoke tests for FCDRR report builders (no stock data required)."""

from odoo.tests.common import TransactionCase


class TestFcdrReportService(TransactionCase):

    def setUp(self):
        super().setUp()
        self.service = self.env['ampath.fcdr.report.service']
        self.company = self.env.company
        self.date_from = '2026-01-01'
        self.date_to = '2026-01-31'

    def test_moh647_envelope_shape(self):
        payload = self.service.build_report(
            'moh647', self.company, self.date_from, self.date_to
        )
        self.assertEqual(payload['report'], 'moh647')
        self.assertIn('company', payload)
        self.assertIn('lines', payload)
        self.assertTrue(isinstance(payload['lines'], list))

    def test_moh730b_has_commodity_rows(self):
        count = self.env['ampath.fcdr.commodity'].search_count(
            [('report_code', '=', 'moh730b')]
        )
        self.assertGreater(count, 0)
        payload = self.service.build_report(
            'moh730b', self.company, self.date_from, self.date_to
        )
        self.assertEqual(payload['report'], 'moh730b')
        data_lines = [l for l in payload['lines'] if not l.get('is_section')]
        self.assertEqual(len(data_lines), count)
        for line in data_lines:
            self.assertIn('A', line)
            self.assertIn('mapped', line)
            self.assertIn('extras', line)

    def test_moh710_logistics_antigens(self):
        payload = self.service.build_report(
            'moh710_logistics', self.company, self.date_from, self.date_to
        )
        self.assertEqual(payload['report'], 'moh710-logistics')
        codes = [l['code'] for l in payload['lines'] if not l.get('is_section')]
        self.assertIn('BCG', codes)
        self.assertIn('HPV', codes)

    def test_slug_reports_build(self):
        for code in (
            'tb_fcdrr',
            'moh743',
            'moh643b',
            'moh747a',
            'moh734',
        ):
            payload = self.service.build_report(
                code, self.company, self.date_from, self.date_to
            )
            self.assertTrue(payload['lines'] is not None)
            self.assertIn('date_from', payload)
