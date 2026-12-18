# KHIS dataset snapshots (Group 4 Phase 1)

Canonical Aggregate `dataSet` metadata from [hiskenya.dha.go.ke](https://hiskenya.dha.go.ke/) used to template Inventory (Odoo) and Consumption (`ampath-esm-reports`) work.

## Files

See `index.json` for the list of snapshots. Each dataset has:

- `{slug}.json` — sections + dataElement id/name/code/valueType
- `{slug}-dataElements.csv` — flat DE list for spreadsheets

## Re-export

Use a DHIS2 personal access token locally (never commit it):

```bash
export KHIS_API_TOKEN='…'
curl -g -sS -H "Authorization: ApiToken $KHIS_API_TOKEN" \
  "https://hiskenya.dha.go.ke/api/dataSets/<id>.json?fields=id,displayName,sections[id,displayName,dataElements[id,displayName]]"
```

## Versions chosen

| Report | dataSet id | Notes |
| --- | --- | --- |
| MOH 710 | `WtgleFiaJqO` | Current (prefer over Rev 2020) |
| MOH 743 | `pUEyYJjnHTo` | Rev 2026 |
| MOH 747A | `g3RQRuh8ikd` | Facility Contraceptives CCRR Rev 2023 |
| MOH 730B | `UDZ4RKvvYRt` | Facility CDRR Rev 2023 |
| MOH 734 | `OmiPalU4t06` | Integrated Nutrition Commodities Rev 2023 |
| MOH 643B | `NQNojl5zVko` | FCDRR Revision 2023 |
| TB FCDRR | `iGa7exujrpJ` | TB_FCDRR Revision 2017 (+ later DEs) |
