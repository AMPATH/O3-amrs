# -*- coding: utf-8 -*-
import json
import logging

from odoo import api, fields, models

from ..services import nlmis_client

_logger = logging.getLogger(__name__)

FINAL_STATUSES = ('FACILITY_POD', 'REJECTED')


class NlmisProgram(models.Model):
    _name = 'ampath.nlmis.program'
    _description = 'NLMIS program'
    _order = 'code'

    name = fields.Char(required=True)
    code = fields.Char(required=True, index=True)
    nlmis_id = fields.Char(string='NLMIS id', index=True)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('code_unique', 'unique(code)', 'NLMIS program code must be unique.'),
    ]

    @api.model
    def sync_from_nlmis(self):
        rows = nlmis_client.fetch_all_pages(self.env, '/api/programs')
        for row in rows:
            code = (row.get('code') or '').strip()
            if not code:
                continue
            vals = {
                'name': row.get('name') or code,
                'code': code,
                'nlmis_id': row.get('id') or False,
                'active': bool(row.get('active', True)),
            }
            existing = self.search([('code', '=', code)], limit=1)
            if existing:
                existing.write(vals)
            else:
                self.create(vals)
        return True


class NlmisPeriod(models.Model):
    _name = 'ampath.nlmis.period'
    _description = 'NLMIS processing period'
    _order = 'start_date desc'

    name = fields.Char(required=True)
    nlmis_id = fields.Char(string='NLMIS id', required=True, index=True)
    start_date = fields.Date(required=True)
    end_date = fields.Date(required=True)
    schedule_code = fields.Char()

    _sql_constraints = [
        ('nlmis_id_unique', 'unique(nlmis_id)', 'NLMIS period id must be unique.'),
    ]

    @api.model
    def sync_from_nlmis(self):
        rows = nlmis_client.fetch_all_pages(self.env, '/api/processingPeriods')
        for row in rows:
            nlmis_id = row.get('id')
            if not nlmis_id:
                continue
            schedule = row.get('processingSchedule') or {}
            vals = {
                'name': row.get('name') or nlmis_id,
                'nlmis_id': nlmis_id,
                'start_date': row.get('startDate'),
                'end_date': row.get('endDate'),
                'schedule_code': schedule.get('code') or False,
            }
            existing = self.search([('nlmis_id', '=', nlmis_id)], limit=1)
            if existing:
                existing.write(vals)
            else:
                self.create(vals)
        return True


class NlmisAdjustmentType(models.Model):
    _name = 'ampath.nlmis.adjustment.type'
    _description = 'NLMIS adjustment reason'
    _order = 'code'

    name = fields.Char(required=True)
    code = fields.Char(required=True, index=True)
    sign = fields.Integer(
        default=-1,
        help='-1 sends a loss. +1 sends a gain.',
    )

    _sql_constraints = [
        ('code_unique', 'unique(code)', 'NLMIS adjustment code must be unique.'),
    ]


class NlmisWatermark(models.Model):
    _name = 'ampath.nlmis.watermark'
    _description = 'NLMIS daily stock watermark'
    _rec_name = 'program_id'

    company_id = fields.Many2one('res.company', required=True, index=True)
    program_id = fields.Many2one('ampath.nlmis.program', required=True, index=True)
    last_success = fields.Datetime()

    _sql_constraints = [
        (
            'company_program_unique',
            'unique(company_id, program_id)',
            'One watermark per company and program.',
        ),
    ]


class NlmisMessage(models.Model):
    _name = 'ampath.nlmis.message'
    _description = 'NLMIS message log'
    _order = 'id desc'

    direction = fields.Selection(
        [('outbound', 'Outbound'), ('inbound', 'Inbound')],
        required=True,
        default='outbound',
    )
    purpose = fields.Selection(
        [
            ('daily', 'Daily stock'),
            ('submit', 'Requisition submit'),
            ('status', 'Requisition status'),
            ('pod', 'Proof of delivery'),
        ],
        required=True,
    )
    endpoint = fields.Char(required=True)
    http_method = fields.Selection(
        [('GET', 'GET'), ('POST', 'POST')],
        required=True,
        default='POST',
    )
    payload = fields.Text()
    response = fields.Text()
    state = fields.Selection(
        [
            ('pending', 'Pending'),
            ('sent', 'Sent'),
            ('failed', 'Failed'),
        ],
        required=True,
        default='pending',
        index=True,
    )
    attempts = fields.Integer(default=0)
    res_model = fields.Char(index=True)
    res_id = fields.Integer(index=True)
    company_id = fields.Many2one('res.company')

    def action_send(self):
        for message in self:
            message._send_one()
        return True

    def _send_one(self):
        self.ensure_one()
        if self.state == 'sent':
            return True
        attempts = self.attempts + 1
        try:
            payload = json.loads(self.payload) if self.payload else None
            if self.http_method == 'GET':
                status, parsed, raw = nlmis_client.get_json(self.env, self.endpoint)
            else:
                status, parsed, raw = nlmis_client.post_json(
                    self.env, self.endpoint, payload
                )
            self.write({
                'state': 'sent',
                'attempts': attempts,
                'response': raw,
            })
            self._on_success(parsed)
            _logger.info('NLMIS %s %s -> %s', self.purpose, self.endpoint, status)
            return True
        except Exception as exc:
            body = getattr(exc, 'body', None) or str(exc)
            self.write({
                'state': 'failed',
                'attempts': attempts,
                'response': body,
            })
            _logger.warning('NLMIS %s failed: %s', self.purpose, body[:300])
            return False

    def _on_success(self, parsed):
        self.ensure_one()
        if self.purpose == 'submit' and self.res_model == 'purchase.order':
            order = self.env['purchase.order'].browse(self.res_id).exists()
            if order:
                order._nlmis_mark_submitted(parsed)
        elif self.purpose == 'status' and self.res_model == 'purchase.order':
            order = self.env['purchase.order'].browse(self.res_id).exists()
            if order:
                order._apply_nlmis_status(parsed)
        elif self.purpose == 'daily':
            self.env['ampath.nlmis.watermark']._mark_daily_success(self)

    @api.model
    def cron_retry(self):
        pending = self.search([
            ('state', 'in', ('pending', 'failed')),
            ('attempts', '<', 8),
            ('direction', '=', 'outbound'),
        ], limit=50)
        pending.action_send()
        return True

    @api.model
    def cron_sync_master(self):
        if not nlmis_client.token(self.env):
            _logger.info('NLMIS master sync skipped: no token')
            return True
        self.env['ampath.nlmis.program'].sync_from_nlmis()
        self.env['ampath.nlmis.period'].sync_from_nlmis()
        return True

    @api.model
    def cron_daily_stock(self):
        self.env['ampath.nlmis.watermark'].cron_push_daily_stock()
        return True

    @api.model
    def cron_poll_status(self):
        if 'purchase.order' not in self.env:
            return True
        orders = self.env['purchase.order'].search([
            ('x_nlmis_requisition', '=', True),
            ('x_nlmis_approval_state', '=', 'submitted'),
            ('x_nlmis_status', 'not in', list(FINAL_STATUSES)),
        ])
        for order in orders:
            order._nlmis_enqueue_status_poll()
        return True
