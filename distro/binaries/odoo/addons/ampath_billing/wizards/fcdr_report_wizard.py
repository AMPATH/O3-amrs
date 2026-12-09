# -*- coding: utf-8 -*-
"""Thin company+period → PDF wizards for FCDRR / logistics reports."""

import base64
import html

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.fcdr_commodity import REPORT_CODES
from ..models.fcdr_report_service import REPORT_TITLES


class AmpathFcdrReportWizard(models.TransientModel):
    _name = 'ampath.fcdr.report.wizard'
    _description = 'FCDRR / Logistics Report Wizard'

    report_code = fields.Selection(
        REPORT_CODES,
        string='Report',
        required=True,
    )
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
    state = fields.Selection(
        [
            ('criteria', 'Criteria'),
            ('preview', 'Preview'),
        ],
        default='criteria',
        required=True,
    )
    preview_html = fields.Html(sanitize=False, readonly=True)
    report_pdf = fields.Binary(attachment=False)
    report_pdf_name = fields.Char()
    line_payload = fields.Text(readonly=True)

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for wizard in self:
            if wizard.date_from and wizard.date_to and wizard.date_from > wizard.date_to:
                raise UserError(_('Period Beginning must be on or before Period Ending.'))

    def _build_payload(self):
        self.ensure_one()
        return self.env['ampath.fcdr.report.service'].build_report(
            self.report_code,
            self.company_id,
            self.date_from,
            self.date_to,
        )

    def _report_context(self):
        self.ensure_one()
        payload = self._build_payload()
        return {
            'wizard': self,
            'company': self.company_id,
            'title': payload.get('title') or REPORT_TITLES.get(self.report_code),
            'lines': payload.get('lines') or [],
            'date_from': self.date_from,
            'date_to': self.date_to,
        }

    def _render_preview_html(self):
        self.ensure_one()
        ctx = self._report_context()
        title = html.escape(ctx['title'] or '')
        facility = html.escape(self.company_id.name or '')
        period = '%s → %s' % (self.date_from, self.date_to)
        rows = []
        for line in ctx['lines']:
            if line.get('is_section'):
                rows.append(
                    '<tr style="background:#eef;font-weight:bold;">'
                    '<td colspan="12">%s</td></tr>'
                    % html.escape(line.get('name') or '')
                )
                continue
            cells = [
                line.get('code') or '',
                line.get('name') or '',
                line.get('A'),
                line.get('B'),
                line.get('C'),
                line.get('D'),
                line.get('E'),
                line.get('F'),
                line.get('G'),
                line.get('H'),
                line.get('I'),
                line.get('J'),
            ]
            rows.append(
                '<tr>%s</tr>'
                % ''.join('<td>%s</td>' % html.escape('' if c is None else str(c)) for c in cells)
            )
        table = (
            '<table class="table table-sm table-bordered" style="font-size:11px;width:100%%;">'
            '<thead><tr>'
            '<th>Code</th><th>Commodity</th>'
            '<th>A</th><th>B</th><th>C</th><th>D</th><th>E</th>'
            '<th>F</th><th>G</th><th>H</th><th>I</th><th>J</th>'
            '</tr></thead><tbody>%s</tbody></table>'
            % ''.join(rows)
        )
        return (
            '<div><h3>%s</h3><p><strong>%s</strong> — %s</p>%s</div>'
            % (title, facility, html.escape(period), table)
        )

    def _reopen(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': REPORT_TITLES.get(self.report_code) or _('FCDRR Report'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
            'context': {'default_report_code': self.report_code},
            'views': [
                (self.env.ref('ampath_billing.view_fcdr_report_wizard_form').id, 'form')
            ],
        }

    def action_preview(self):
        self.ensure_one()
        html_content = self._render_preview_html()
        self.write({'preview_html': html_content, 'state': 'preview'})
        return self._reopen()

    def action_back_to_criteria(self):
        self.ensure_one()
        self.write(
            {
                'state': 'criteria',
                'preview_html': False,
                'report_pdf': False,
                'report_pdf_name': False,
            }
        )
        return self._reopen()

    def action_print_pdf(self):
        self.ensure_one()
        report = self.env.ref('ampath_billing.action_report_fcdr')
        pdf_content, _ctype = (
            self.env['ir.actions.report']
            .with_context(report_pdf_no_attachment=True)
            ._render_qweb_pdf(report, self.ids, data=None)
        )
        slug = (self.report_code or 'fcdr').replace('_', '-')
        fname = '%s-%s-%s-%s.pdf' % (
            slug.upper(),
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
