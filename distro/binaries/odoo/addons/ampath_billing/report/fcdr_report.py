# -*- coding: utf-8 -*-

from odoo import api, models


class ReportFcdr(models.AbstractModel):
    _name = 'report.ampath_billing.report_fcdr_document'
    _description = 'FCDRR / Logistics Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        wizards = self.env['ampath.fcdr.report.wizard'].browse(docids)
        docs_data = []
        for wizard in wizards:
            docs_data.append(wizard._report_context())
        return {
            'doc_ids': docids,
            'doc_model': 'ampath.fcdr.report.wizard',
            'docs': wizards,
            'docs_data': docs_data,
        }
