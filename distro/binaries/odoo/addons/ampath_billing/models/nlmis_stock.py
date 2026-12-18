# -*- coding: utf-8 -*-
import json
import logging
from collections import defaultdict
from datetime import datetime

from odoo import api, fields, models

from ..services import nlmis_client, nlmis_payload

_logger = logging.getLogger(__name__)


class NlmisWatermark(models.Model):
    _inherit = 'ampath.nlmis.watermark'

    @api.model
    def _mark_daily_success(self, message):
        payload = json.loads(message.payload or '{}')
        program = self.env['ampath.nlmis.program'].search([
            ('code', '=', payload.get('program')),
        ], limit=1)
        if not program or not message.company_id:
            return
        mark = self.search([
            ('company_id', '=', message.company_id.id),
            ('program_id', '=', program.id),
        ], limit=1)
        vals = {'last_success': fields.Datetime.now()}
        if mark:
            mark.write(vals)
        else:
            self.create({
                'company_id': message.company_id.id,
                'program_id': program.id,
                **vals,
            })

    @api.model
    def cron_push_daily_stock(self):
        if not nlmis_client.token(self.env):
            _logger.info('NLMIS daily stock skipped: no token')
            return True
        companies = self.env['res.company'].search([
            ('x_nlmis_facility_code', '!=', False),
        ])
        for company in companies:
            groups = self._daily_groups(company)
            for program, lines in groups.items():
                if not lines:
                    continue
                payload = nlmis_payload.build_daily_stock(
                    company.x_nlmis_facility_code,
                    program.code,
                    nlmis_client.source_application(self.env),
                    fields.Datetime.now(),
                    lines,
                )
                self.env['ampath.nlmis.message'].create({
                    'purpose': 'daily',
                    'endpoint': '/api/dailyStockStatus',
                    'http_method': 'POST',
                    'payload': json.dumps(payload),
                    'company_id': company.id,
                }).action_send()
        return True

    @api.model
    def _daily_groups(self, company):
        now = fields.Datetime.now()
        products = self.env['product.product'].search([
            ('default_code', '!=', False),
            '|', ('company_id', '=', False), ('company_id', '=', company.id),
        ])
        grouped = defaultdict(list)
        by_program = defaultdict(list)
        for product in products:
            program = (
                product.categ_id.x_nlmis_program_id
                or company.x_nlmis_program_id
            )
            if not program:
                continue
            by_program[program].append(product)
        for program, program_products in by_program.items():
            mark = self.search([
                ('company_id', '=', company.id),
                ('program_id', '=', program.id),
            ], limit=1)
            start = mark.last_success or datetime(2000, 1, 1)
            buckets = defaultdict(list)
            for product in program_products:
                buckets[nlmis_payload.product_code(product.default_code)].append(product)
            for code, variants in buckets.items():
                line = self._daily_line(company, variants, start, now)
                if line:
                    line['productCode'] = code
                    grouped[program].append(line)
        return grouped

    @api.model
    def _daily_line(self, company, variants, start, end):
        representative = min(
            variants,
            key=lambda product: _suffix_rank(product.default_code),
        )
        size = representative.x_hie_pack_size
        soh = received = dispensed = 0.0
        received_batches = []
        dispensed_batches = []
        from_facility = ''
        for product in variants:
            soh += self._qty_on_hand(company, product)
            rec, rec_batches, facility = self._move_qty(
                company, product, start, end, kind='in'
            )
            dis, dis_batches, _facility = self._move_qty(
                company, product, start, end, kind='dispense'
            )
            received += rec
            dispensed += dis
            received_batches.extend(rec_batches)
            dispensed_batches.extend(dis_batches)
            from_facility = from_facility or facility
        if not (soh or received or dispensed):
            return None
        generic = nlmis_payload.generic_code(representative.x_concept_code)
        line = {
            'genericCode': generic,
            'stockOnHand': nlmis_payload.units_to_packs(soh, size),
            'quantityReceived': nlmis_payload.units_to_packs(received, size),
            'quantityDispensed': nlmis_payload.units_to_packs(dispensed, size),
            'fromFacilityId': from_facility,
            'notes': '',
        }
        if received_batches:
            line['quantityReceivedData'] = _pack_batches(received_batches, size, 'quantityReceived')
        if dispensed_batches:
            line['quantityDispensedData'] = _pack_batches(
                dispensed_batches, size, 'quantityDispensed'
            )
        return line

    @api.model
    def _figures_for_product(self, company, product, start, end):
        size = product.x_hie_pack_size
        beginning = self._net_qty(company, product, datetime(2000, 1, 1), start)
        received, _batches, _facility = self._move_qty(company, product, start, end, kind='in')
        dispensed, _batches, _facility = self._move_qty(
            company, product, start, end, kind='dispense'
        )
        return {
            'beginning': nlmis_payload.units_to_packs(beginning, size),
            'received': nlmis_payload.units_to_packs(received, size),
            'dispensed': nlmis_payload.units_to_packs(dispensed, size),
        }

    def _qty_on_hand(self, company, product):
        Quant = self.env['stock.quant'].sudo()
        quants = Quant.search([
            ('product_id', '=', product.id),
            ('company_id', '=', company.id),
            ('location_id.usage', '=', 'internal'),
        ])
        return sum(quants.mapped('quantity'))

    def _net_qty(self, company, product, start, end):
        incoming, _b, _f = self._move_qty(company, product, start, end, kind='in')
        outgoing, _b, _f = self._move_qty(company, product, start, end, kind='out')
        return incoming - outgoing

    def _move_qty(self, company, product, start, end, kind):
        Move = self.env['stock.move'].sudo()
        moves = Move.search([
            ('state', '=', 'done'),
            ('company_id', '=', company.id),
            ('product_id', '=', product.id),
            ('date', '>=', start),
            ('date', '<=', end),
        ])
        total = 0.0
        batches = []
        facility = ''
        for move in moves:
            if kind == 'in' and not _is_inbound(move):
                continue
            if kind == 'out' and not _is_outbound(move):
                continue
            if kind == 'dispense' and not _is_dispense(move):
                continue
            qty = move.quantity if 'quantity' in move._fields else move.product_uom_qty
            total += qty
            if kind == 'in':
                other = move.location_id.company_id
                if other and other != company and other.x_nlmis_facility_code:
                    facility = other.x_nlmis_facility_code
            for line in move.move_line_ids:
                lot_name = line.lot_id.name if line.lot_id else ''
                if not lot_name:
                    continue
                line_qty = line.quantity if 'quantity' in line._fields else qty
                expiry = ''
                if line.lot_id and 'expiration_date' in line.lot_id._fields and line.lot_id.expiration_date:
                    expiry = str(line.lot_id.expiration_date)[:10]
                batches.append({
                    'batchNumber': lot_name,
                    'quantity': line_qty,
                    'expiryDate': expiry,
                    'costPrice': product.standard_price,
                    'sellingPrice': product.list_price,
                })
        return total, batches, facility


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _nlmis_queue_pod(self):
        self.ensure_one()
        if self.picking_type_code != 'incoming' or 'purchase_id' not in self._fields:
            return False
        order = self.purchase_id
        if not order or not order.x_nlmis_requisition:
            return False
        if not order.company_id.x_nlmis_facility_code:
            return False
        groups = defaultdict(list)
        for move in self.move_ids.filtered(lambda item: item.state == 'done'):
            line = move.purchase_line_id if 'purchase_line_id' in move._fields else self.env['purchase.order.line']
            if not line:
                continue
            key = (
                line.x_nlmis_supplier_order_id or order.name,
                line.x_nlmis_order_id or order.x_nlmis_rnr_id or '',
                line.x_nlmis_supplier_code or order.partner_id.x_nlmis_supplier_code or '',
            )
            groups[key].append((move, line))
        Message = self.env['ampath.nlmis.message']
        for (supplier_order, rnr_id, supplier_code), rows in groups.items():
            packing = []
            for move, line in rows:
                size = line.product_id.x_hie_pack_size
                qty = move.quantity if 'quantity' in move._fields else move.product_uom_qty
                lot = move.move_line_ids.filtered('lot_id')[:1].lot_id
                entry = {
                    'productCode': nlmis_payload.product_code(line.product_id.default_code),
                    'quantityOrdered': line.x_nlmis_qty_approved or nlmis_payload.units_to_packs(
                        line.product_qty, size
                    ),
                    'quantityShipped': nlmis_payload.units_to_packs(qty, size),
                }
                if lot:
                    entry['batchNumber'] = lot.name
                    if 'expiration_date' in lot._fields and lot.expiration_date:
                        entry['expiryDate'] = '%sT00:00:00.000Z' % str(lot.expiration_date)[:10]
                packing.append(entry)
            payload = nlmis_payload.build_pod(
                supplier_order,
                rnr_id,
                supplier_code,
                order.company_id.x_nlmis_facility_code,
                self.x_delivery_driver or self.env.user.name,
                self.date_done or fields.Datetime.now(),
                packing,
            )
            Message.create({
                'purpose': 'pod',
                'endpoint': '/api/receivingPods',
                'http_method': 'POST',
                'payload': json.dumps(payload),
                'res_model': 'stock.picking',
                'res_id': self.id,
                'company_id': order.company_id.id,
            }).action_send()
        return True


class StockScrap(models.Model):
    _inherit = 'stock.scrap'

    x_nlmis_adjustment_type_id = fields.Many2one(
        'ampath.nlmis.adjustment.type',
        string='NLMIS adjustment reason',
    )


class ResCompany(models.Model):
    _inherit = 'res.company'

    x_nlmis_facility_code = fields.Char(
        string='NLMIS facility code',
        help='HFR / FID code sent as hfrCode and facilityCode. '
             'Companies without a code are left out of NLMIS.',
    )
    x_nlmis_program_id = fields.Many2one(
        'ampath.nlmis.program',
        string='Default NLMIS program',
    )


class ResPartner(models.Model):
    _inherit = 'res.partner'

    x_nlmis_supplier = fields.Boolean(string='NLMIS supplier')
    x_nlmis_supplier_code = fields.Char(string='NLMIS supplier code')


class ProductProduct(models.Model):
    _inherit = 'product.product'

    x_hie_pack_size = fields.Float(
        string='HIE pack size',
        digits=(16, 3),
        help='Units in one NLMIS pack. Empty or zero is treated as 1.',
    )


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    x_hie_pack_size = fields.Float(
        string='HIE pack size',
        compute='_compute_x_hie_pack_size',
        inverse='_set_x_hie_pack_size',
        digits=(16, 3),
    )

    @api.depends('product_variant_ids.x_hie_pack_size')
    def _compute_x_hie_pack_size(self):
        self._compute_template_field_from_variant_field('x_hie_pack_size')

    def _set_x_hie_pack_size(self):
        self._set_product_variant_field('x_hie_pack_size')


class ProductCategory(models.Model):
    _inherit = 'product.category'

    x_nlmis_program_id = fields.Many2one(
        'ampath.nlmis.program',
        string='NLMIS program',
        help='Products in this category are reported under this program. '
             'Otherwise the company default is used.',
    )


def _suffix_rank(default_code):
    code = default_code or ''
    if '-' not in code:
        return 0
    tail = code.rsplit('-', 1)[1]
    return int(tail) if tail.isdigit() else 0


def _is_inbound(move):
    return move.location_dest_id.usage == 'internal' and move.location_id.usage != 'internal'


def _is_outbound(move):
    return move.location_id.usage == 'internal' and move.location_dest_id.usage != 'internal'


def _is_dispense(move):
    origin = (move.picking_id.origin or '') if move.picking_id else ''
    return _is_outbound(move) and origin.startswith('Pharmacy dispense')


def _pack_batches(batches, size, quantity_key):
    merged = {}
    for batch in batches:
        key = batch['batchNumber']
        current = merged.setdefault(key, {
            'batchNumber': key,
            'costPrice': batch['costPrice'],
            'sellingPrice': batch['sellingPrice'],
            'expiryDate': batch['expiryDate'],
            quantity_key: 0.0,
        })
        current[quantity_key] += batch['quantity']
    result = []
    for row in merged.values():
        row[quantity_key] = nlmis_payload.units_to_packs(row[quantity_key], size)
        result.append(row)
    return result
