# -*- coding: utf-8 -*-
import json

from odoo import http
from odoo.http import request

from ..services import nlmis_client


class NlmisController(http.Controller):

    @http.route(
        '/ampath/nlmis/requisition-status',
        type='http',
        auth='public',
        methods=['POST'],
        csrf=False,
    )
    def requisition_status(self, **kwargs):
        """Inbound NLMIS status callback.

        The route stays closed until ``ampath_nlmis.callback_token`` or
        ``AMPATH_NLMIS_CALLBACK_TOKEN`` is set.
        """
        expected = nlmis_client.callback_token(request.env)
        if not expected:
            return _json({'error': 'callback token is not configured'}, 403)
        supplied = _supplied_token()
        if supplied != expected:
            return _json({'error': 'unauthorized'}, 401)
        try:
            payload = json.loads(request.httprequest.data or b'{}')
        except json.JSONDecodeError:
            return _json({'error': 'invalid json'}, 400)
        source_id = _source_order_id(payload)
        if not source_id:
            return _json({'error': 'sourceOrderId is required'}, 400)
        order = request.env['purchase.order'].sudo().search([
            ('x_nlmis_source_order_id', '=', source_id),
        ], limit=1)
        if not order:
            return _json({'error': 'unknown requisition'}, 404)
        request.env['ampath.nlmis.message'].sudo().create({
            'direction': 'inbound',
            'purpose': 'status',
            'endpoint': '/ampath/nlmis/requisition-status',
            'http_method': 'POST',
            'payload': json.dumps(payload),
            'response': '{"status": "ok"}',
            'state': 'sent',
            'res_model': 'purchase.order',
            'res_id': order.id,
            'company_id': order.company_id.id,
        })
        order.sudo()._apply_nlmis_status(payload)
        return _json({'status': 'ok'}, 200)


def _supplied_token():
    header = request.httprequest.headers.get('Authorization', '')
    if header.startswith('Bearer '):
        return header[7:].strip()
    return (request.httprequest.headers.get('X-Callback-Token') or '').strip()


def _source_order_id(payload):
    requisition = ((payload or {}).get('data') or {}).get('requisition') or {}
    return requisition.get('sourceOrderId') or (payload or {}).get('sourceOrderId')


def _json(payload, status):
    return request.make_response(
        json.dumps(payload),
        headers=[('Content-Type', 'application/json')],
        status=status,
    )
