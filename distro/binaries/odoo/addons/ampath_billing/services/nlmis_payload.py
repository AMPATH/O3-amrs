# -*- coding: utf-8 -*-
"""Pure helpers for the NLMIS v1.1.5 JSON contract.

Quantities that leave Odoo are integers in packs. ``genericCode`` is the
daily-stock name and ``genericConceptCode`` is the requisition name for the
same GE code.
"""
from datetime import datetime, timezone


def product_code(default_code):
    """``PH23089-1`` is the package SKU. NLMIS wants ``PH23089``."""
    code = (default_code or '').strip()
    if '-' not in code:
        return code
    head, tail = code.rsplit('-', 1)
    if head and tail.isdigit():
        return head
    return code


def generic_code(concept_code):
    return (concept_code or '').strip()


def pack_size(size):
    try:
        value = float(size or 0)
    except (TypeError, ValueError):
        return 1.0
    return value if value > 0 else 1.0


def units_to_packs(quantity, size):
    packs = float(quantity or 0) / pack_size(size)
    return int(round(packs))


def packs_to_units(packs, size):
    return float(packs or 0) * pack_size(size)


def signed_adjustment(quantity, sign):
    """Loss types are negative. A positive entry on a loss type is flipped."""
    qty = float(quantity or 0)
    try:
        sign = int(sign or 0)
    except (TypeError, ValueError):
        sign = 0
    if sign < 0 and qty > 0:
        return -qty
    if sign > 0 and qty < 0:
        return abs(qty)
    return qty


def isoformat(value):
    if not value:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return value.strftime('%Y-%m-%dT%H:%M:%SZ')


def source_order_id(facility_code, order_name):
    facility = (facility_code or 'FAC').strip()
    name = (order_name or 'PO').strip()
    return 'AMRS-%s-%s' % (facility, name)


def build_daily_stock(hfr_code, program, source_application, when, lines):
    return {
        'hfrCode': hfr_code,
        'program': program,
        'sourceApplication': source_application,
        'lastUpdatedDateTime': isoformat(when),
        'lineItems': lines,
    }


def build_requisition(header, products):
    body = {
        'sourceOrderId': header['sourceOrderId'],
        'facilityCode': header['facilityCode'],
        'programCode': header['programCode'],
        'periodId': header['periodId'],
        'clientSubmittedTime': isoformat(header['clientSubmittedTime']),
        'requiredBy': isoformat(header.get('requiredBy')),
        'sourceApplication': header['sourceApplication'],
        'emergency': bool(header.get('emergency')),
        'isRequesting': True,
        'status': 'AUTHORIZED',
        'products': products,
    }
    return body


def build_pod(supplier_order_id, rnr_id, supplier_code, facility_code,
              delivered_by, delivered_date, packing_list):
    return {
        'supplierOrderId': supplier_order_id,
        'rnrId': rnr_id,
        'supplierCode': supplier_code,
        'facilityCode': facility_code,
        'deliveryStatus': 'DELIVERED',
        'deliveredBy': delivered_by or '',
        'deliveredDate': isoformat(delivered_date),
        'packingList': packing_list,
    }
