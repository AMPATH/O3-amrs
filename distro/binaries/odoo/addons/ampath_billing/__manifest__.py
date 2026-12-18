{
    'name': 'AMPATH Billing',
    'version': '1.0.98',
    'summary': 'Billing and inventory APIs for AMPATH',
    'category': 'Healthcare/Accounting',
    'author': 'AMPATH',
    'depends': ['web', 'sale', 'sale_stock', 'stock', 'stock_account', 'account', 'purchase', 'purchase_stock', 'product_expiry'],
    'data': [
        'security/nlmis_security.xml',
        'security/ir.model.access.csv',
        'data/landing_page.xml',
        'data/moh647_tracers.xml',
        'data/fcdr/fcdr_commodities.xml',
        'data/stock_voucher_data.xml',
        'views/ampath_payload_preview_wizard_views.xml',
        'views/ampath_claim_submit_result_wizard_views.xml',
        'views/res_company_views.xml',
        'views/moh647_tracer_views.xml',
        'report/sale_order_prescription_report.xml',
        'report/moh647_report.xml',
        'report/fcdr_report.xml',
        'report/stock_voucher_report.xml',
        'views/stock_voucher_views.xml',
        'views/stock_menu_renames.xml',
        'views/vaccine_picking_views.xml',
        'wizards/views/prescription_print_wizard_views.xml',
        'wizards/views/moh647_report_wizard_views.xml',
        'wizards/views/fcdr_report_wizard_views.xml',
        'wizards/views/vaccine_ledger_wizard_views.xml',
        'views/sale_order_views.xml',
        'views/account_move_views.xml',
        'views/product_template_views.xml',
        'views/stock_picking_views.xml',
        'data/nlmis_data.xml',
        'views/nlmis_views.xml',
    ],
    # Login / public pages use web.assets_frontend, which pulls primary_variables via
    # web._assets_helpers → web._assets_primary_variables — not web.assets_backend.
    # Patch the shared bundle so backend, login, and other consumers all see AMPATH colours.
    'assets': {
        'web._assets_primary_variables': [
            (
                'before',
                'web/static/src/scss/primary_variables.scss',
                'ampath_billing/static/src/scss/ampath_brand_variables.scss',
            ),
            # After core primary_variables so Mekom/other *.variables.scss cannot
            # leave community purple as the effective brand for derived maps.
            (
                'after',
                'web/static/src/scss/primary_variables.scss',
                'ampath_billing/static/src/scss/ampath_brand_override_primary.scss',
            ),
        ],
        # Explicit rules for public login (/web/login); survives variable merge issues.
        'web.assets_frontend': [
            'ampath_billing/static/src/scss/ampath_brand_login.scss',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': True,
    'auto_install': True,
    'license': 'LGPL-3',
}
