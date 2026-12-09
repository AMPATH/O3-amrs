# -*- coding: utf-8 -*-
import json
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Group 4 ops rename: Manufacturing → Compounding when MRP is installed."""
    cr.execute(
        """
        SELECT m.id, m.name
          FROM ir_ui_menu AS m
          JOIN ir_model_data AS d
            ON d.model = 'ir.ui.menu' AND d.res_id = m.id
         WHERE d.module = 'mrp' AND d.name = 'menu_mrp_root'
        """
    )
    row = cr.fetchone()
    if not row:
        _logger.info('ampath_billing 1.0.93: mrp.menu_mrp_root not found; skip')
        return
    menu_id, name = row
    if isinstance(name, dict):
        labels = dict(name)
    elif isinstance(name, str):
        try:
            labels = json.loads(name)
        except Exception:
            labels = {'en_US': name}
    else:
        labels = {'en_US': str(name)}
    if all(v == 'Compounding' for v in labels.values()):
        return
    for lang in list(labels.keys()) or ['en_US']:
        labels[lang] = 'Compounding'
    cr.execute(
        'UPDATE ir_ui_menu SET name = %s::jsonb WHERE id = %s',
        (json.dumps(labels), menu_id),
    )
    _logger.info('ampath_billing 1.0.93: renamed Manufacturing → Compounding')
