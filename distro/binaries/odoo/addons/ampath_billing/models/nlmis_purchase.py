# -*- coding: utf-8 -*-
import json
import logging
import urllib.parse
from datetime import datetime

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import nlmis_client, nlmis_payload

_logger = logging.getLogger(__name__)


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    x_nlmis_requisition = fields.Boolean(
        string='NLMIS requisition',
        copy=False,
        help='Set when the vendor is an NLMIS supplier.',
    )
    x_nlmis_program_id = fields.Many2one(
        'ampath.nlmis.program',
        string='NLMIS program',
    )
    x_nlmis_period_id = fields.Many2one(
        'ampath.nlmis.period',
        string='NLMIS period',
    )
    x_nlmis_required_by = fields.Datetime(string='Required by')
    x_nlmis_emergency = fields.Boolean(string='Emergency requisition')
    x_nlmis_source_order_id = fields.Char(
        string='NLMIS source order',
        copy=False,
        index=True,
    )
    x_nlmis_status = fields.Char(string='NLMIS status', copy=False)
    x_nlmis_rnr_id = fields.Char(string='NLMIS requisition id', copy=False)
    x_nlmis_approval_state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('facility_authorized', 'Facility authorized'),
            ('county_approved', 'County approved'),
            ('submitted', 'Submitted'),
            ('returned', 'Returned'),
            ('rejected', 'Rejected'),
        ],
        string='NLMIS approval',
        default='draft',
        copy=False,
        tracking=True,
    )
    x_nlmis_return_reason = fields.Char(string='Return / reject reason', copy=False)
    x_nlmis_facility_by = fields.Many2one('res.users', copy=False)
    x_nlmis_facility_date = fields.Datetime(copy=False)
    x_nlmis_county_by = fields.Many2one('res.users', copy=False)
    x_nlmis_county_date = fields.Datetime(copy=False)

    @api.onchange('partner_id')
    def _onchange_partner_nlmis(self):
        if self.partner_id and self.partner_id.x_nlmis_supplier:
            self.x_nlmis_requisition = True
        if self.x_nlmis_requisition and not self.x_nlmis_program_id:
            self.x_nlmis_program_id = self.company_id.x_nlmis_program_id

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        for order in orders:
            if order.partner_id.x_nlmis_supplier and not order.x_nlmis_requisition:
                order.x_nlmis_requisition = True
            if order.x_nlmis_requisition and not order.x_nlmis_program_id:
                order.x_nlmis_program_id = order.company_id.x_nlmis_program_id
        return orders

    def _nlmis_county_required(self):
        self.ensure_one()
        if not nlmis_client.require_county_approval(self.env):
            return False
        return bool(self.company_id.parent_id)

    def _nlmis_next_approval_state(self):
        """Next local state before enqueue. County approval happens in NLMIS."""
        self.ensure_one()
        current = self.x_nlmis_approval_state or 'draft'
        if current in ('draft', 'returned'):
            if self._nlmis_county_required():
                return 'facility_authorized'
            # Ready to submit: transient county_approved then submit marks submitted
            return 'county_approved'
        if current == 'facility_authorized':
            return 'county_approved'
        return current

    def _nlmis_source_order_id(self):
        self.ensure_one()
        return nlmis_payload.source_order_id(
            self.company_id.x_nlmis_facility_code,
            self.name,
        )

    def action_nlmis_compute_figures(self):
        for order in self:
            if order.x_nlmis_approval_state in (
                'county_approved',
                'submitted',
                'rejected',
            ):
                raise UserError(_('NLMIS figures are locked after submit to NLMIS.'))
            order.order_line._nlmis_compute_figures(order)
        return True

    def action_nlmis_facility_authorize(self):
        """Facility raises the requisition and submits it to NLMIS."""
        for order in self:
            order._nlmis_check_facility_user()
            order._nlmis_check_ready()
            nxt = order._nlmis_next_approval_state()
            order.write({
                'x_nlmis_approval_state': nxt,
                'x_nlmis_facility_by': self.env.user.id,
                'x_nlmis_facility_date': fields.Datetime.now(),
            })
            order.message_post(body=_('NLMIS requisition submitted by facility.'))
            if nxt == 'county_approved':
                order._nlmis_enqueue_submit()
            elif nxt == 'facility_authorized':
                order.message_post(
                    body=_(
                        'Odoo county step is enabled; waiting for county approval '
                        'before NLMIS submit.'
                    )
                )
        return True

    def action_nlmis_county_approve(self):
        raise UserError(_('County approval is done in NLMIS, not in Odoo.'))

    def action_nlmis_return(self):
        raise UserError(_('County return is done in NLMIS, not in Odoo.'))

    def action_nlmis_reject(self):
        raise UserError(_('County reject is done in NLMIS, not in Odoo.'))

    def _nlmis_check_ready(self):
        self.ensure_one()
        if not self.x_nlmis_requisition:
            raise UserError(_('This purchase order is not an NLMIS requisition.'))
        if not self.company_id.x_nlmis_facility_code:
            raise UserError(_('Set the NLMIS facility code on the company first.'))
        if not self.x_nlmis_program_id or not self.x_nlmis_period_id:
            raise UserError(_('Choose an NLMIS program and period.'))
        if not self.order_line:
            raise UserError(_('Add a product line before authorizing.'))

    def _nlmis_check_facility_user(self):
        self.ensure_one()
        user = self.env.user
        if not user.has_group('ampath_billing.group_nlmis_facility_authorizer'):
            raise UserError(_('You are not an NLMIS facility authorizer.'))
        if self.company_id not in user.company_ids:
            raise UserError(_('This requisition belongs to another facility.'))

    def _nlmis_check_county_user(self):
        self.ensure_one()
        user = self.env.user
        if not user.has_group('ampath_billing.group_nlmis_county_approver'):
            raise UserError(_('You are not an NLMIS county approver.'))
        parent = self.company_id.parent_id
        if parent and parent not in user.company_ids and self.company_id not in user.company_ids:
            raise UserError(_('This requisition is outside your county.'))

    def _nlmis_enqueue_submit(self):
        self.ensure_one()
        Message = self.env['ampath.nlmis.message']
        already = Message.search([
            ('res_model', '=', 'purchase.order'),
            ('res_id', '=', self.id),
            ('purpose', '=', 'submit'),
            ('state', '=', 'sent'),
        ], limit=1)
        if already:
            return already
        source_id = self._nlmis_source_order_id()
        self.x_nlmis_source_order_id = source_id
        payload = nlmis_payload.build_requisition(
            {
                'sourceOrderId': source_id,
                'facilityCode': self.company_id.x_nlmis_facility_code,
                'programCode': self.x_nlmis_program_id.code,
                'periodId': self.x_nlmis_period_id.nlmis_id,
                'clientSubmittedTime': fields.Datetime.now(),
                'requiredBy': self.x_nlmis_required_by or fields.Datetime.now(),
                'sourceApplication': nlmis_client.source_application(self.env),
                'emergency': self.x_nlmis_emergency,
            },
            [line._nlmis_product_payload() for line in self.order_line],
        )
        message = Message.create({
            'purpose': 'submit',
            'endpoint': '/api/hmis-requisition/submit',
            'http_method': 'POST',
            'payload': json.dumps(payload),
            'res_model': 'purchase.order',
            'res_id': self.id,
            'company_id': self.company_id.id,
        })
        message.action_send()
        return message

    def _nlmis_mark_submitted(self, parsed):
        self.ensure_one()
        vals = {'x_nlmis_approval_state': 'submitted'}
        rnr = _find_key(parsed, 'rnrId')
        if rnr:
            vals['x_nlmis_rnr_id'] = rnr
        status = _find_key(parsed, 'status')
        if status and status not in ('SUCCESS', 'AUTHORIZED'):
            vals['x_nlmis_status'] = status
        self.write(vals)
        self.message_post(body=_('NLMIS requisition submitted.'))

    def _nlmis_enqueue_status_poll(self):
        self.ensure_one()
        if not self.x_nlmis_source_order_id or not self.company_id.x_nlmis_facility_code:
            return False
        query = urllib.parse.urlencode({
            'sourceOrderId': self.x_nlmis_source_order_id,
            'facilityCode': self.company_id.x_nlmis_facility_code,
        })
        message = self.env['ampath.nlmis.message'].create({
            'purpose': 'status',
            'endpoint': '/api/hmis-requisition/status?%s' % query,
            'http_method': 'GET',
            'res_model': 'purchase.order',
            'res_id': self.id,
            'company_id': self.company_id.id,
        })
        message.action_send()
        return message

    def _apply_nlmis_status(self, parsed):
        self.ensure_one()
        requisition = ((parsed or {}).get('data') or {}).get('requisition') or {}
        if not requisition and isinstance(parsed, dict) and parsed.get('sourceOrderId'):
            requisition = parsed
        status = requisition.get('status')
        vals = {}
        if status:
            vals['x_nlmis_status'] = status
        if requisition.get('rnrId'):
            vals['x_nlmis_rnr_id'] = requisition['rnrId']
        if vals:
            self.write(vals)
        for item in requisition.get('items') or []:
            self._nlmis_apply_item(item)
        if status:
            self.message_post(body=_('NLMIS status is %s.') % status)
        return True

    def _nlmis_apply_item(self, item):
        code = item.get('productCode')
        line = self.order_line.filtered(
            lambda ln: nlmis_payload.product_code(ln.product_id.default_code) == code
        )[:1]
        if not line:
            _logger.info('NLMIS status product %s is not on %s', code, self.name)
            return
        approved = item.get('quantityApproved')
        if approved is not None:
            size = line.product_id.x_hie_pack_size
            line.product_qty = nlmis_payload.packs_to_units(approved, size)
            line.x_nlmis_qty_approved = approved
        supplier = item.get('supplier') or {}
        if supplier.get('code'):
            line.x_nlmis_supplier_code = supplier['code']
            line.x_nlmis_supplier_order_id = supplier.get('supplierOrderId')
            self._nlmis_match_supplier(supplier)
        if item.get('orderId'):
            line.x_nlmis_order_id = item['orderId']
        if item.get('price') is not None:
            line.x_nlmis_price = item['price']
            line.price_unit = item['price']
        line._nlmis_store_batches(item.get('batches') or [])

    def _nlmis_match_supplier(self, supplier):
        Partner = self.env['res.partner'].sudo()
        code = supplier.get('code')
        partner = Partner.search([('x_nlmis_supplier_code', '=', code)], limit=1)
        if not partner:
            partner = Partner.create({
                'name': supplier.get('name') or code,
                'x_nlmis_supplier': True,
                'x_nlmis_supplier_code': code,
                'company_type': 'company',
            })
        if self.state in ('draft', 'sent', 'to approve'):
            self.partner_id = partner


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    x_nlmis_beginning_balance = fields.Integer(string='Beginning balance (packs)')
    x_nlmis_qty_received = fields.Integer(string='Received (packs)')
    x_nlmis_qty_dispensed = fields.Integer(string='Dispensed (packs)')
    x_nlmis_stock_in_hand = fields.Integer(string='Stock in hand (packs)')
    x_nlmis_stock_out_days = fields.Integer(string='Stock-out days')
    x_nlmis_reason = fields.Char(string='Reason for requested quantity')
    x_nlmis_qty_approved = fields.Integer(string='Approved (packs)', copy=False)
    x_nlmis_order_id = fields.Char(string='NLMIS line order id', copy=False)
    x_nlmis_price = fields.Float(string='NLMIS price', copy=False)
    x_nlmis_supplier_code = fields.Char(copy=False)
    x_nlmis_supplier_order_id = fields.Char(copy=False)
    x_nlmis_adjustment_ids = fields.One2many(
        'ampath.nlmis.line.adjustment',
        'line_id',
        string='Losses and adjustments',
    )
    x_nlmis_batch_ids = fields.One2many(
        'ampath.nlmis.batch',
        'line_id',
        string='NLMIS batches',
    )

    def _nlmis_product_payload(self):
        self.ensure_one()
        product = self.product_id
        adjustments = []
        for adj in self.x_nlmis_adjustment_ids:
            adjustments.append({
                'quantity': nlmis_payload.signed_adjustment(adj.quantity, adj.type_id.sign),
                'typeCode': adj.type_id.code,
                'typeName': adj.type_id.name,
            })
        return {
            'productCode': nlmis_payload.product_code(product.default_code),
            'genericConceptCode': nlmis_payload.generic_code(product.x_concept_code),
            'quantityDispensed': self.x_nlmis_qty_dispensed,
            'quantityReceived': self.x_nlmis_qty_received,
            'beginningBalance': self.x_nlmis_beginning_balance,
            'stockInHand': self.x_nlmis_stock_in_hand,
            'stockOutDays': self.x_nlmis_stock_out_days,
            'lossesAndAdjustments': adjustments,
            'quantityRequested': nlmis_payload.units_to_packs(
                self.product_qty, product.x_hie_pack_size
            ),
            'reasonForRequestedQuantity': self.x_nlmis_reason or '',
        }

    def _nlmis_compute_figures(self, order):
        period = order.x_nlmis_period_id
        if not period:
            raise UserError(_('Choose an NLMIS period before computing figures.'))
        start = datetime.combine(period.start_date, datetime.min.time())
        end = datetime.combine(period.end_date, datetime.max.time())
        for line in self:
            figures = self.env['ampath.nlmis.watermark']._figures_for_product(
                order.company_id, line.product_id, start, end
            )
            signed = 0
            for adj in line.x_nlmis_adjustment_ids:
                signed += nlmis_payload.signed_adjustment(adj.quantity, adj.type_id.sign)
            stock_in_hand = (
                figures['beginning'] + figures['received']
                - figures['dispensed'] + int(round(signed))
            )
            line.write({
                'x_nlmis_beginning_balance': figures['beginning'],
                'x_nlmis_qty_received': figures['received'],
                'x_nlmis_qty_dispensed': figures['dispensed'],
                'x_nlmis_stock_in_hand': stock_in_hand,
            })

    def _nlmis_store_batches(self, batches):
        self.ensure_one()
        Batch = self.env['ampath.nlmis.batch']
        self.x_nlmis_batch_ids.unlink()
        Lot = self.env['stock.lot'].sudo()
        has_expiry = 'expiration_date' in Lot._fields
        for batch in batches:
            number = batch.get('batchNumber')
            if not number:
                continue
            expiry = (batch.get('expiryDate') or '')[:10] or False
            lot_vals = {
                'name': number,
                'product_id': self.product_id.id,
                'company_id': self.order_id.company_id.id,
            }
            if has_expiry and expiry:
                lot_vals['expiration_date'] = expiry
            lot = Lot.search([
                ('name', '=', number),
                ('product_id', '=', self.product_id.id),
                ('company_id', '=', self.order_id.company_id.id),
            ], limit=1)
            if lot:
                if has_expiry and expiry:
                    lot.expiration_date = expiry
            else:
                lot = Lot.create(lot_vals)
            Batch.create({
                'line_id': self.id,
                'lot_id': lot.id,
                'quantity': batch.get('quantity') or 0,
                'expiry_date': expiry,
                'source': batch.get('source'),
            })


class NlmisLineAdjustment(models.Model):
    _name = 'ampath.nlmis.line.adjustment'
    _description = 'NLMIS requisition adjustment'

    line_id = fields.Many2one(
        'purchase.order.line',
        required=True,
        ondelete='cascade',
    )
    type_id = fields.Many2one(
        'ampath.nlmis.adjustment.type',
        required=True,
    )
    quantity = fields.Float(required=True)


class NlmisBatch(models.Model):
    _name = 'ampath.nlmis.batch'
    _description = 'NLMIS approved batch'

    line_id = fields.Many2one(
        'purchase.order.line',
        required=True,
        ondelete='cascade',
    )
    lot_id = fields.Many2one('stock.lot')
    quantity = fields.Float()
    expiry_date = fields.Date()
    source = fields.Char()


def _find_key(value, key):
    if isinstance(value, dict):
        if key in value and value[key]:
            return value[key]
        for child in value.values():
            found = _find_key(child, key)
            if found:
                return found
    elif isinstance(value, list):
        for child in value:
            found = _find_key(child, key)
            if found:
                return found
    return None
