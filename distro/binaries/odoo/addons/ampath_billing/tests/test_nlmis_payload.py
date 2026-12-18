# -*- coding: utf-8 -*-
import importlib.util
import unittest
from datetime import datetime, timezone
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parents[1] / 'services' / 'nlmis_payload.py'
    spec = importlib.util.spec_from_file_location('nlmis_payload', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


payload = _load()


class NlmisPayloadTest(unittest.TestCase):
    def test_product_code_strips_package_suffix(self):
        self.assertEqual(payload.product_code('PH23089-1'), 'PH23089')
        self.assertEqual(payload.product_code('PH23089'), 'PH23089')
        self.assertEqual(payload.product_code('PH23089-A'), 'PH23089-A')

    def test_pack_conversion(self):
        self.assertEqual(payload.units_to_packs(100, 10), 10)
        self.assertEqual(payload.units_to_packs(5, 0), 5)
        self.assertEqual(payload.packs_to_units(10, 10), 100)

    def test_loss_quantity_is_negative(self):
        self.assertEqual(payload.signed_adjustment(2, -1), -2)
        self.assertEqual(payload.signed_adjustment(3, 1), 3)
        self.assertEqual(payload.signed_adjustment(-4, -1), -4)

    def test_requisition_includes_is_requesting_and_iso_time(self):
        when = datetime(2026, 8, 19, 13, 14, 32, tzinfo=timezone.utc)
        body = payload.build_requisition({
            'sourceOrderId': 'AMRS-FID-PO001',
            'facilityCode': 'FID-42-117617-3',
            'programCode': 'ess',
            'periodId': '24E58C4A-1ED0-4FC6-A479-A695600242C0',
            'clientSubmittedTime': when,
            'requiredBy': when,
            'sourceApplication': 'AMRS',
            'emergency': False,
        }, [{
            'productCode': 'PH10797',
            'genericConceptCode': 'GE10002',
            'quantityRequested': 300,
        }])
        self.assertTrue(body['isRequesting'])
        self.assertEqual(body['status'], 'AUTHORIZED')
        self.assertEqual(body['clientSubmittedTime'], '2026-08-19T13:14:32Z')
        self.assertEqual(body['products'][0]['productCode'], 'PH10797')

    def test_daily_stock_uses_generic_code(self):
        body = payload.build_daily_stock(
            'FID-43-122231-5',
            'ess',
            'AMRS',
            datetime(2026, 6, 11, 10, 8, 15, tzinfo=timezone.utc),
            [{
                'productCode': 'PH7839',
                'genericCode': 'GE10228',
                'stockOnHand': 15,
                'quantityReceived': 0,
                'quantityDispensed': 1,
            }],
        )
        self.assertEqual(body['program'], 'ess')
        self.assertEqual(body['lineItems'][0]['genericCode'], 'GE10228')
        self.assertNotIn('genericConceptCode', body['lineItems'][0])

    def test_pod_uses_line_order_id_as_rnr(self):
        body = payload.build_pod(
            '0000020882',
            '222eb883-b856-4b41-bb94-94ec34e2c29c',
            'KEMSA',
            'FID-42-117617-3',
            'Driver',
            datetime(2026, 6, 11, 10, 8, 15, tzinfo=timezone.utc),
            [{
                'productCode': 'PH23089',
                'quantityOrdered': 70,
                'quantityShipped': 70,
                'batchNumber': 'BATCH-0007-001',
            }],
        )
        self.assertEqual(body['rnrId'], '222eb883-b856-4b41-bb94-94ec34e2c29c')
        self.assertEqual(body['deliveryStatus'], 'DELIVERED')


if __name__ == '__main__':
    unittest.main()
