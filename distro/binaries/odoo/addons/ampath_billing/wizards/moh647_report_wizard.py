# -*- coding: utf-8 -*-

import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError

try:
    from openpyxl import Workbook
except ImportError:  # pragma: no cover
    Workbook = None


class AmpathMoh647ReportWizard(models.TransientModel):
    _name = 'ampath.moh647.report.wizard'
    _description = 'MOH 647 Facility Tracer HPT Report'
    _inherit = ['ampath.fcdr.stock.mixin']

    company_id = fields.Many2one(
        'res.company',
        string='Health Facility',
        required=True,
        default=lambda self: self.env.company,
    )
    date_from = fields.Date(
        string='Period Beginning',
        required=True,
        default=lambda self: fields.Date.today().replace(day=1),
    )
    date_to = fields.Date(
        string='Period Ending',
        required=True,
        default=fields.Date.today,
    )
    reporting_officer_name = fields.Char(string='Reporting officer name')
    reporting_officer_designation = fields.Char(string='Reporting officer designation')
    reporting_officer_email = fields.Char(string='Reporting officer email')
    reporting_officer_phone = fields.Char(string='Reporting officer telephone')
    approving_officer_name = fields.Char(string='Approving officer name')
    approving_officer_designation = fields.Char(string='Approving officer designation')
    approving_officer_email = fields.Char(string='Approving officer email')
    approving_officer_phone = fields.Char(string='Approving officer telephone')
    state = fields.Selection(
        [
            ('criteria', 'Criteria'),
            ('preview', 'Preview'),
        ],
        default='criteria',
        required=True,
    )
    preview_html = fields.Html(
        string='Report preview',
        sanitize=False,
        readonly=True,
    )
    report_pdf = fields.Binary(string='PDF', attachment=False)
    report_pdf_name = fields.Char()
    report_xlsx = fields.Binary(string='Excel', attachment=False)
    report_xlsx_name = fields.Char()

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for wizard in self:
            if wizard.date_from and wizard.date_to and wizard.date_from > wizard.date_to:
                raise UserError(_('Period Beginning must be on or before Period Ending.'))

    def _compute_lines(self):
        """Delegate to shared FCDRR report service (same source as JSON API)."""
        self.ensure_one()
        payload = self.env['ampath.fcdr.report.service'].build_report(
            'moh647',
            self.company_id,
            self.date_from,
            self.date_to,
        )
        lines = []
        for line in payload['lines']:
            if line.get('is_section'):
                lines.append(
                    {
                        'is_section': True,
                        'section': line.get('section'),
                        'section_label': line.get('name'),
                    }
                )
                continue
            lines.append(
                {
                    'is_section': False,
                    'sequence': line.get('sequence'),
                    'name': line.get('name'),
                    'unit_of_issue': line.get('unit_of_issue'),
                    'section': line.get('section'),
                    'mapped': line.get('mapped'),
                    'A': line.get('A'),
                    'B': line.get('B'),
                    'C': line.get('C'),
                    'D': line.get('D'),
                    'E': line.get('E'),
                    'F': line.get('F'),
                    'G': line.get('G'),
                    'H': line.get('H'),
                    'I': line.get('I'),
                    'J': line.get('J'),
                }
            )
        return lines

    def _report_context(self):
        self.ensure_one()
        return {
            'wizard': self,
            'company': self.company_id,
            'lines': self._compute_lines(),
            'date_from': self.date_from,
            'date_to': self.date_to,
        }

    def _reopen_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('MOH 647 Report'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
            'views': [
                (
                    self.env.ref(
                        'ampath_billing.view_moh647_report_wizard_form'
                    ).id,
                    'form',
                )
            ],
        }

    def _render_preview_html(self):
        """Render report body as an Html fragment (not a full document)."""
        self.ensure_one()
        values = self.env['report.ampath_billing.report_moh647_document']._get_report_values(
            self.ids
        )
        html_content = self.env['ir.qweb']._render(
            'ampath_billing.report_moh647_body',
            values,
        )
        if isinstance(html_content, bytes):
            html_content = html_content.decode('utf-8')
        return html_content

    def action_preview(self):
        self.ensure_one()
        html_content = self._render_preview_html()
        if not html_content or not str(html_content).strip():
            raise UserError(_('Could not render the MOH 647 report preview.'))
        self.write(
            {
                'preview_html': html_content,
                'state': 'preview',
            }
        )
        return self._reopen_wizard()

    def action_back_to_criteria(self):
        self.ensure_one()
        self.write(
            {
                'state': 'criteria',
                'preview_html': False,
                'report_pdf': False,
                'report_pdf_name': False,
                'report_xlsx': False,
                'report_xlsx_name': False,
            }
        )
        return self._reopen_wizard()

    def action_print_pdf(self):
        self.ensure_one()
        report = self.env.ref('ampath_billing.action_report_moh647')
        pdf_content, _ctype = (
            self.env['ir.actions.report']
            .with_context(report_pdf_no_attachment=True)
            ._render_qweb_pdf(report, self.ids, data=None)
        )
        fname = 'MOH647-%s-%s-%s.pdf' % (
            (self.company_id.name or 'facility').replace('/', '-')[:40],
            self.date_from,
            self.date_to,
        )
        self.write(
            {
                'report_pdf': base64.b64encode(pdf_content),
                'report_pdf_name': fname,
            }
        )
        att = self.env['ir.attachment'].sudo().create(
            {
                'name': fname,
                'type': 'binary',
                'datas': self.report_pdf,
                'mimetype': 'application/pdf',
                'res_model': self._name,
                'res_id': self.id,
            }
        )
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % att.id,
            'target': 'new',
        }

    def action_export_excel(self):
        self.ensure_one()
        lines = self._compute_lines()
        headers = [
            'No',
            'INN',
            'Unit of Issue',
            'A Beginning Balance',
            'B Quantity Received',
            'C Total Quantity Issued',
            'D Losses',
            'E Positive Adjustments',
            'F Negative Adjustments',
            'G Physical Count',
            'H Near Expiry Qty',
            'I Earliest Expiry',
            'J Days out of Stock',
        ]
        rows = []
        for line in lines:
            if line.get('is_section'):
                rows.append([line.get('section_label') or ''] + [''] * (len(headers) - 1))
                continue
            rows.append(
                [
                    line['sequence'],
                    line['name'],
                    line['unit_of_issue'],
                    line['A'],
                    line['B'],
                    line['C'],
                    line['D'],
                    line['E'],
                    line['F'],
                    line['G'],
                    line['H'],
                    line['I'],
                    line['J'],
                ]
            )

        fname_base = 'MOH647-%s-%s-%s' % (
            (self.company_id.name or 'facility').replace('/', '-')[:40],
            self.date_from,
            self.date_to,
        )
        if Workbook is not None:
            wb = Workbook()
            ws = wb.active
            ws.title = 'MOH 647'
            ws.append(headers)
            for row in rows:
                ws.append(row)
            buf = io.BytesIO()
            wb.save(buf)
            data = base64.b64encode(buf.getvalue())
            fname = fname_base + '.xlsx'
            mimetype = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        else:
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(headers)
            writer.writerows(rows)
            data = base64.b64encode(buf.getvalue().encode('utf-8'))
            fname = fname_base + '.csv'
            mimetype = 'text/csv'

        self.write({'report_xlsx': data, 'report_xlsx_name': fname})
        att = self.env['ir.attachment'].sudo().create(
            {
                'name': fname,
                'type': 'binary',
                'datas': data,
                'mimetype': mimetype,
                'res_model': self._name,
                'res_id': self.id,
            }
        )
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % att.id,
            'target': 'new',
        }
