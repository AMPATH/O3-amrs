# -*- coding: utf-8 -*-
"""Shared MOH FCDRR A–J stock engine for wizards and JSON report APIs."""

from collections import defaultdict
from datetime import datetime, time, timedelta

from odoo import fields, models
from odoo.tools.float_utils import float_round

UNMAPPED = '-'


class AmpathFcdrStockMixin(models.AbstractModel):
    _name = 'ampath.fcdr.stock.mixin'
    _description = 'FCDRR A–J Stock Engine'

    def _fcdr_dt_start(self, day):
        return fields.Datetime.to_string(datetime.combine(day, time.min))

    def _fcdr_dt_end(self, day):
        return fields.Datetime.to_string(datetime.combine(day, time.max))

    @staticmethod
    def _fcdr_as_datetime(value):
        if value is None or value is False:
            return False
        return fields.Datetime.to_datetime(value)

    def _fcdr_company_internal_locations(self, company):
        Location = self.env['stock.location']
        warehouses = self.env['stock.warehouse'].search(
            [('company_id', '=', company.id)]
        )
        locations = warehouses.mapped('lot_stock_id')
        if not locations:
            locations = Location.search(
                [
                    ('company_id', '=', company.id),
                    ('usage', '=', 'internal'),
                ]
            )
        else:
            locations |= Location.search(
                [
                    ('id', 'child_of', locations.ids),
                    ('usage', '=', 'internal'),
                ]
            )
        return locations

    def _fcdr_move_qty_product_uom(self, move):
        raw = move.quantity if 'quantity' in move._fields else move.quantity_done
        return move.product_uom._compute_quantity(
            raw, move.product_id.uom_id, rounding_method='HALF-UP'
        )

    def _fcdr_is_scrap_location(self, location):
        return bool(location) and bool(getattr(location, 'scrap_location', False))

    def _fcdr_is_scrap_move(self, move):
        return self._fcdr_is_scrap_location(move.location_id) or self._fcdr_is_scrap_location(
            move.location_dest_id
        )

    def _fcdr_is_physical_inventory_move(self, move):
        if self._fcdr_is_scrap_move(move):
            return False
        return move.location_id.usage == 'inventory' or move.location_dest_id.usage == 'inventory'

    def _fcdr_is_other_facility_location(self, location, company):
        if not location or location.usage not in ('internal', 'transit'):
            return False
        if not location.company_id:
            return False
        return location.company_id != company

    def _fcdr_picking_type_code(self, move):
        picking = move.picking_id
        if not picking or not picking.picking_type_id:
            return False
        return picking.picking_type_id.code

    def _fcdr_product_qty_at(self, products, location_ids, at_dt, include_inventory=True):
        Quant = self.env['stock.quant']
        Move = self.env['stock.move']
        quants = Quant.search(
            [
                ('product_id', 'in', products.ids),
                ('location_id', 'in', location_ids),
            ]
        )
        qty_by_product = defaultdict(float)
        for quant in quants:
            qty_by_product[quant.product_id.id] += quant.quantity

        moves_after = Move.search(
            [
                ('product_id', 'in', products.ids),
                ('state', '=', 'done'),
                ('date', '>', at_dt),
                '|',
                ('location_id', 'in', location_ids),
                ('location_dest_id', 'in', location_ids),
            ]
        )
        for move in moves_after:
            if not include_inventory and self._fcdr_is_physical_inventory_move(move):
                continue
            qty = self._fcdr_move_qty_product_uom(move)
            if move.location_dest_id.id in location_ids and move.location_id.id not in location_ids:
                qty_by_product[move.product_id.id] -= qty
            elif move.location_id.id in location_ids and move.location_dest_id.id not in location_ids:
                qty_by_product[move.product_id.id] += qty
        return qty_by_product

    def _fcdr_classify_move_qty(self, move, location_ids, company, exclude_moh710=True):
        """Return (bucket, qty) for report columns B–F."""
        loc_in = move.location_id
        loc_out = move.location_dest_id
        qty = self._fcdr_move_qty_product_uom(move)
        into = loc_out.id in location_ids and loc_in.id not in location_ids
        out_of = loc_in.id in location_ids and loc_out.id not in location_ids
        if not into and not out_of:
            return None, 0.0

        if self._fcdr_is_physical_inventory_move(move):
            return None, 0.0
        if self._fcdr_is_scrap_move(move):
            return 'D', qty

        if into and self._fcdr_is_other_facility_location(loc_in, company):
            return 'E', qty
        if out_of and self._fcdr_is_other_facility_location(loc_out, company):
            return 'F', qty

        moh647_flow = (
            move.picking_id.x_moh647_flow
            if move.picking_id and 'x_moh647_flow' in move.picking_id._fields
            else False
        )
        if into and moh647_flow == 'external_in':
            return 'E', qty
        if out_of and moh647_flow == 'external_out':
            return 'F', qty

        picking = move.picking_id
        if (
            exclude_moh710
            and picking
            and 'x_moh710_flow' in picking._fields
            and picking.x_moh710_flow
        ):
            return None, 0.0

        picking_code = self._fcdr_picking_type_code(move)
        if into and picking_code == 'incoming':
            return 'B', qty
        if out_of and loc_out.usage in ('customer', 'production'):
            return 'C', qty
        if out_of and picking_code == 'outgoing':
            return 'C', qty
        return None, 0.0

    def _fcdr_near_expiry(self, products, location_ids, date_to):
        Lot = self.env['stock.lot']
        if 'expiration_date' not in Lot._fields:
            return 0.0, False
        Quant = self.env['stock.quant']
        limit = date_to + timedelta(days=183)
        quants = Quant.search(
            [
                ('product_id', 'in', products.ids),
                ('location_id', 'in', location_ids),
                ('quantity', '>', 0),
                ('lot_id', '!=', False),
                ('lot_id.expiration_date', '!=', False),
                ('lot_id.expiration_date', '<=', fields.Datetime.to_string(
                    datetime.combine(limit, time.max)
                )),
                ('lot_id.expiration_date', '>=', fields.Datetime.to_string(
                    datetime.combine(date_to, time.min)
                )),
            ]
        )
        qty = 0.0
        earliest = False
        for quant in quants:
            qty += quant.quantity
            exp = quant.lot_id.expiration_date
            if exp:
                exp_date = fields.Datetime.to_datetime(exp).date() if isinstance(exp, str) else (
                    exp.date() if hasattr(exp, 'date') else exp
                )
                if not earliest or exp_date < earliest:
                    earliest = exp_date
        return qty, earliest

    def _fcdr_days_out_of_stock(self, products, location_ids, date_from, date_to):
        if not products:
            return UNMAPPED
        Move = self.env['stock.move']
        start_qty = self._fcdr_product_qty_at(
            products, location_ids, self._fcdr_dt_start(date_from), include_inventory=False
        )
        total_start = sum(start_qty.values())
        moves = Move.search(
            [
                ('product_id', 'in', products.ids),
                ('state', '=', 'done'),
                ('date', '>=', self._fcdr_dt_start(date_from)),
                ('date', '<=', self._fcdr_dt_end(date_to)),
                '|',
                ('location_id', 'in', location_ids),
                ('location_dest_id', 'in', location_ids),
            ],
            order='date asc',
        )
        if not moves and total_start > 0:
            return 0
        day = date_from
        on_hand = total_start
        days_oos = 0
        move_idx = 0
        move_list = list(moves)
        while day <= date_to:
            day_end = self._fcdr_as_datetime(self._fcdr_dt_end(day))
            while (
                move_idx < len(move_list)
                and self._fcdr_as_datetime(move_list[move_idx].date) <= day_end
            ):
                move = move_list[move_idx]
                move_idx += 1
                if self._fcdr_is_physical_inventory_move(move):
                    continue
                loc_ids = set(location_ids)
                q = self._fcdr_move_qty_product_uom(move)
                if move.location_dest_id.id in loc_ids and move.location_id.id not in loc_ids:
                    on_hand += q
                elif move.location_id.id in loc_ids and move.location_dest_id.id not in loc_ids:
                    on_hand -= q
            if on_hand <= 0:
                days_oos += 1
            day += timedelta(days=1)
        return days_oos

    def _fcdr_round_qty(self, qty):
        return float_round(qty, precision_digits=2)

    def _fcdr_unmapped_metrics(self):
        return {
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
        }

    def _fcdr_compute_aj(
        self,
        company,
        date_from,
        date_to,
        products,
        location_ids=None,
        exclude_moh710=True,
    ):
        """Compute A–J for a product set at a company over a period."""
        if not products:
            return self._fcdr_unmapped_metrics()
        if location_ids is None:
            location_ids = self._fcdr_company_internal_locations(company).ids
        if not location_ids:
            return self._fcdr_unmapped_metrics()

        start_dt = self._fcdr_dt_start(date_from)
        end_dt = self._fcdr_dt_end(date_to)
        begin = self._fcdr_product_qty_at(
            products, location_ids, start_dt, include_inventory=False
        )
        A = sum(begin.values())

        Move = self.env['stock.move']
        moves = Move.search(
            [
                ('product_id', 'in', products.ids),
                ('state', '=', 'done'),
                ('date', '>=', start_dt),
                ('date', '<=', end_dt),
                '|',
                ('location_id', 'in', location_ids),
                ('location_dest_id', 'in', location_ids),
            ]
        )
        B = C = D = E = F = 0.0
        for move in moves:
            bucket, qty = self._fcdr_classify_move_qty(
                move, location_ids, company, exclude_moh710=exclude_moh710
            )
            if bucket == 'B':
                B += qty
            elif bucket == 'C':
                C += qty
            elif bucket == 'D':
                D += qty
            elif bucket == 'E':
                E += qty
            elif bucket == 'F':
                F += qty

        closing = self._fcdr_product_qty_at(
            products, location_ids, end_dt, include_inventory=True
        )
        G = sum(closing.values())
        H_qty, I_date = self._fcdr_near_expiry(products, location_ids, date_to)
        J = self._fcdr_days_out_of_stock(products, location_ids, date_from, date_to)

        return {
            'mapped': True,
            'A': self._fcdr_round_qty(A),
            'B': self._fcdr_round_qty(B),
            'C': self._fcdr_round_qty(C),
            'D': self._fcdr_round_qty(D),
            'E': self._fcdr_round_qty(E),
            'F': self._fcdr_round_qty(F),
            'G': self._fcdr_round_qty(G),
            'H': self._fcdr_round_qty(H_qty),
            'I': I_date.isoformat() if I_date else UNMAPPED,
            'J': J if J != UNMAPPED else UNMAPPED,
        }
