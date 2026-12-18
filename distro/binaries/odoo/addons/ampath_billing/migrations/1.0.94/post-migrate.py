# -*- coding: utf-8 -*-
import logging

_logger = logging.getLogger(__name__)

# Hide extra Reporting menus so only Stock Visibility + Transaction Analysis remain.
_HIDE_XMLIDS = (
    ('stock', 'stock_move_line_menu'),  # Transactions / Moves History
    ('stock', 'menu_valuation'),  # Locations
    ('stock_account', 'menu_valuation'),  # Valuation
    ('stock_account', 'menu_inventory_aging'),  # Inventory Aging
)


def migrate(cr, version):
    for module, name in _HIDE_XMLIDS:
        cr.execute(
            """
            UPDATE ir_ui_menu AS m
               SET active = false
              FROM ir_model_data AS d
             WHERE d.model = 'ir.ui.menu'
               AND d.res_id = m.id
               AND d.module = %s
               AND d.name = %s
               AND COALESCE(m.active, true) = true
            """,
            (module, name),
        )
        if cr.rowcount:
            _logger.info(
                'ampath_billing 1.0.94: hid Reporting menu %s.%s',
                module,
                name,
            )
