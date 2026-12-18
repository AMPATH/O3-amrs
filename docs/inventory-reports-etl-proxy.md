# Inventory report JSON via ETL proxy

Facility FCDRR / logistics stock columns from Odoo, reached through the ETL Odoo proxy (session cookie after OpenMRS login).

## Flow

```
Client (browser / app)
  → GET /openmrs/etl/odoo/inventory/reports/<slug>
  → ETL adds Odoo login/password from config.odoo
  → GET {odoo.host}/ampath/inventory/reports/<slug>
```

Callers do **not** send Odoo credentials. ETL injects `login` / `password` headers from server config (`odoo.host`, `odoo.username`, `odoo.password`).

## Browser (AMPATH Kibana)

While logged in at `https://kibana.ampath.or.ke/openmrs/etl/`:

```
https://kibana.ampath.or.ke/openmrs/etl/odoo/inventory/reports/moh730b?company_external_id=<location-uuid>&date_from=2026-01-01&date_to=2026-01-31
```

Path after `/openmrs/etl/` is `odoo/inventory/reports/<slug>` (do not double `/etl`).

These proxy routes live in `AMPATH/etl-rest-server` (`app/routes/odoo-proxy.route.js`). They must be deployed on the Kibana ETL host before the URL returns JSON.

## Endpoints (all GET)

| Slug | Report |
|------|--------|
| `moh647` | MOH 647 |
| `moh710-logistics` | MOH 710 logistics |
| `moh730b` | MOH 730B |
| `tb-fcdrr` | TB FCDRR |
| `moh743` | MOH 743 |
| `moh643b` | MOH 643B |
| `moh747a` | MOH 747A |
| `moh734` | MOH 734 |

## Query params (required)

| Param | Meaning |
|-------|---------|
| `company_external_id` | OpenMRS location UUID (company external id) |
| `date_from` | Period start `YYYY-MM-DD` |
| `date_to` | Period end `YYYY-MM-DD` |

## Line column keys

JSON lines use descriptive snake_case keys (not letter columns). Odoo PDF/Excel wizards still show A–J.

| Key | MOH letter |
|-----|------------|
| `beginning_balance` | A |
| `quantity_received` | B |
| `total_quantity_issued` | C |
| `losses` | D |
| `positive_adjustments` | E |
| `negative_adjustments` | F |
| `physical_count` | G |
| `near_expiry_quantity` | H |
| `earliest_expiry` | I |
| `days_out_of_stock` | J |

Other line fields (`code`, `name`, `mapped`, `is_section`, `section`, `sequence`, `unit_of_issue`, `extras`) are unchanged. MOH 710 logistics may also include `extras.beginning` / `received` / `issued` / `losses` / `remaining`.

## Direct Odoo (bypass ETL)

Same paths on the gateway / Odoo host with headers `login` and `password`:

`GET /ampath/inventory/reports/<slug>?company_external_id=…&date_from=…&date_to=…`

## Related inventory proxies

Also under `/etl/odoo/inventory/`: `stock`, `batches`, `quantity`, `dispense`, `reverse` (product-level, not monthly FCDRR).
