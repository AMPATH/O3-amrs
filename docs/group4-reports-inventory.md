# Group 4 reports inventory (Phase 1)

Catalog of **Inventory** (Odoo `ampath_billing`) vs **Consumption** (`ampath-esm-reports`) reports from Group 4 feedback and KHIS Aggregate metadata.

**Decisions locked**

| Item | Decision |
| --- | --- |
| Vaccine **tally sheet** | Separate workstream — **out of phase 1** |
| **S11** | **Done** under Inventory → Stock vouchers → Department Issues (`ampath.department.issue`, print `S11-%s`, sequence `S11/%(year)s/`) |
| Official templates | KHIS at [hiskenya.dha.go.ke](https://hiskenya.dha.go.ke/) — snapshots in [`docs/khis-datasets/`](khis-datasets/) (no API tokens in git) |

```mermaid
flowchart LR
  khis[KHIS dataSet metadata]
  clinical[OpenMRS ETL]
  odooStock[Odoo vouchers ledgers 647]
  esm[ampath-esm-reports]
  odooUI[Odoo inventory UI]
  khis --> esm
  khis --> odooUI
  clinical --> esm
  odooStock --> odooUI
  odooStock -->|"phase 2 REST"| esm
```

---

## Lane split

| Lane | Destination | Answers |
| --- | --- | --- |
| **Inventory** | Odoo `ampath_billing` | Balances, receipts, SDP issues, ± adjustments, ledgers, FCDRR stock columns A/B/D–J |
| **Consumption** | `ampath-esm-reports` | Clinical use / tests / dispensed (ETL); stock cells filled later via **Odoo JSON** |

---

## Canonical KHIS templates

Source: [`docs/khis-datasets/index.json`](khis-datasets/index.json). Prefer these versions over older Rev 2020 datasets.

| Report | Lane | KHIS displayName | dataSet id | DEs | Snapshot |
| --- | --- | --- | --- | --- | --- |
| MOH 710 | Hybrid | MOH 710 Vaccines and Immunisation | `WtgleFiaJqO` | 84 (7 sections) | [moh-710.json](khis-datasets/moh-710.json) |
| MOH 743 | Hybrid | MOH 743 Malaria Commodities Form Rev **2026** | `pUEyYJjnHTo` | 62 | [moh-743-rev-2026.json](khis-datasets/moh-743-rev-2026.json) |
| MOH 747A | Hybrid | Facility Contraceptives CCRR Rev 2023 | `g3RQRuh8ikd` | 42 | [moh-747a.json](khis-datasets/moh-747a.json) |
| MOH 730B | Inventory-heavy | MoH 730B Facility CDRR Rev 2023 | `UDZ4RKvvYRt` | 78 | [moh-730b.json](khis-datasets/moh-730b.json) |
| MOH 734 | Hybrid | Integrated Nutrition Commodities Rev 2023 | `OmiPalU4t06` | 50 | [moh-734.json](khis-datasets/moh-734.json) |
| MOH 643B | Hybrid | MOH 643B FCDRR Revision 2023 | `NQNojl5zVko` | 46 (7 sections) | [moh-643b.json](khis-datasets/moh-643b.json) |
| TB FCDRR | Inventory | TB_FCDRR Revision 2017 | `iGa7exujrpJ` | 84 | [tb-fcdrr.json](khis-datasets/tb-fcdrr.json) |

MOH 710 KHIS sections of note: clinical A–E (child imm, Vit A/MR, TT, AEFI, HPV) plus **Section B Logistics Dose Balance** (33 DEs) and **HPV Logistics Dose Balance** (3 DEs).

Also available later (not snapshotted): MOH 643C EID/VL `Tf93vuu9qr5`, MoH 643C Conventional Molecular Rev 2026 `BJ6nEu4wGp2`, Lab FCDRR `yuJjpVsTqPE`.

---

## Baseline already in code

| Item | Where | Status |
| --- | --- | --- |
| MOH 647 A–J | Inventory → MOH Reports → MOH 647 | Done |
| S11 / Internal Issues | Operations → Adjustments; `data/stock_voucher_data.xml`; report `S11-%s` | Done |
| ± adjustments (Positive / Negative adjustments) | Operations → Adjustments | Done (v1.0.93 rename polish) |
| Vaccine pickings | Stock vouchers → vaccine picking | Done |
| Vaccine ledger | `ampath.vaccine.ledger.wizard` | Done (feeds future 710 logistics / C) |
| ESM MOH 710 | `ampath-esm-reports` `/moh-710` | Section A from ETL; **logistics cells empty** |
| ESM MOH 643 | `/moh-643` | `qty_used` / `tests_done` from ETL; **other stock cols empty** |
| ESM MOH 743 / 645 | `/moh-743`, `/moh-645` | Dispensed / patient bands from ETL; **A/B/D–J stock empty**; still 2020-shaped rows |
| ESM 747 / 730 / 734 / TB FCDRR | — | Missing |
| MOH 730B (Odoo) | Inventory → MOH Reports → MOH 730B | **Done (v1.0.91)** — Ver. July 2023 paper form (55 rows); H=days OOS; I=(C×3)−G; see [`docs/moh-forms/MoH-730B-Facility-ARV-CDRR-July-2023.pdf`](moh-forms/MoH-730B-Facility-ARV-CDRR-July-2023.pdf) |
| TB FCDRR (Odoo) | Inventory → MOH Reports → TB FCDRR | **Done (v1.0.88+)** — KHIS rows (strength in name) + A–J; K blank |

### Phase 2a (inventory-only Odoo PDF/Excel)

- KHIS supplies **commodity rows only** (`UDZ4RKvvYRt`, `iGa7exujrpJ` snapshots under [`docs/khis-datasets/`](khis-datasets/)).
- Odoo fills **A–J** from warehouse stock (shared `ampath.fcdr.stock.mixin`, same semantics as MOH 647).
- Menus: **Inventory → MOH Reports** → MOH 647 / MOH 730B / TB FCDRR (Generate Report + mapping).
- Not included: ESM wiring, re-supply formulas, patient packs / TB4–TB5.

---

## Inventory → Odoo (catalog)

| Tool | Template | Extra data still needed | Build note |
| --- | --- | --- | --- |
| Vaccines ledger / order | KHIS 710 logistics DEs + Annex 7 / VP vouchers | Antigen↔product map; count **doses** not vials | Extend ledger toward 710 Section B / C |
| MOH 647 | Existing Odoo wizard | Tracer↔product audit; GF $0 cost flag | Ops polish |
| **S11 / Adjustments** | — | — | **Done** under Stock vouchers |
| Bin cards / Physical count | Facility samples (not KHIS dataSets) | Brand vs INN SOP | Optional later |
| **MOH 730B** | KHIS `UDZ4RKvvYRt` | Product maps; re-supply formulas (Prisca) for column K | **Odoo PDF/Excel done**; K blank until formulas |
| **TB FCDRR** | KHIS `iGa7exujrpJ` | Product maps; patient pack/box; TB4/TB5 | **Odoo PDF/Excel done**; packs/TB4–5 still separate |
| Stock Visibility renames | N/A | Catalogue ARV completeness | UI/ops |

---

## Consumption → ESM (+ Odoo stock later)

| Report | Clinical today | Stock from Odoo (phase 2) | Template | Extra collection |
| --- | --- | --- | --- | --- |
| MOH 710 | ETL Section A | Logistics Section B / HPV (vaccine ledger) | `WtgleFiaJqO` | Tally sheet **separate**; immunisation form already in chart |
| MOH 643B | ETL qty used / tests | Beginning/received/QA/losses/adj/physical/OOS | `NQNojl5zVko` | QC kit deduction; HTS rights (lab vs chart) |
| MOH 743 Rev 2026 | ETL dispensed (2020-shaped) | A/B/D–J + ASPY/DHAP rows | `pUEyYJjnHTo` | Upgrade ESM from 2020; LLIN medical-supply; MRDT lab; IPT 1–3; adjusted consumption blank |
| MOH 747A | 711/512 service counts | Full FCDRR balances | `g3RQRuh8ikd` | FP order basket; 1 vial = 1 patient |
| MOH 734 | Partial 733 | Therapeutic/supp foods balances | `OmiPalU4t06` | Nutritionist basket rights; SAM/MAM/at-risk |

---

## Existing gaps → planned endpoint families

Cross-links from current empty UI cells / Odoo features to **phase 2** Odoo JSON families (no implementation in phase 1).

### ESM empty stock cells

| ESM surface (ampath-esm-reports) | What is filled | What is blank | Planned Odoo family |
| --- | --- | --- | --- |
| `src/reports/moh-710/moh-710.component.tsx` logistics rows | Clinical A (ETL) | Beginning / received / remaining dose balances; HPV logistics | **Vaccine ledger / 710 logistics JSON** (from vaccine pickings + ledger wizard; doses) |
| `src/reports/moh-643/moh-643.component.tsx` | `qty_used_*`, `tests_*` | `beginning`, received, QA/QC, losses, ±adj, physical, expiring, stockout, qty requested (`moh-643.rows.ts` `STOCK_COLUMNS`) | **Lab FCDRR / 643-shaped aggregate** (later; may reuse 647 A–J patterns for non-lab tracers) |
| `src/reports/moh-645/moh-645.component.tsx` / MOH 743 | Column C dispensed + patient weight bands | Columns A, B, D–J | **743-shaped aggregate** (align to Rev 2026 DE list); interim pattern reuse **MOH 647 A–J JSON** |
| MOH 747A / 730B / 734 / TB | Not in ESM catalog | Entire reports | Later: **747 / 730 / 734 / TB-shaped aggregates** |

### Odoo sources already available

| Source | Code | Feeds |
| --- | --- | --- |
| MOH 647 A–J | `wizards/moh647_report_wizard.py`, tracers in `data/moh647_tracers.xml` | Tracer HPT stock columns; pattern for other FCDRRs |
| Vaccine pickings | `models/vaccine_picking.py` (`x_moh710_flow`; excluded from 647 B/C) | 710 logistics movements |
| Vaccine ledger | `wizards/vaccine_ledger_wizard.py` | Per-antigen ledger → 710 Section B/C |
| S11 Department Issues | `models/department_issue.py`, Stock vouchers menu | SDP issues / internal issues |
| ± adjustments | Facility exchange External Receipts / Issues | Positive / negative adjustments |
| Product-level stock REST (today) | `/ampath/inventory/stock`, `/batches`, `/quantity`, `/dispense` in `controllers/inventory.py` | Point-in-time SOH — **not** monthly FCDRR A–J; phase 2 needs report-shaped endpoints |
| Report-shaped FCDRR JSON (done) | `/ampath/inventory/reports/*` + ETL proxy — see [`inventory-reports-etl-proxy.md`](inventory-reports-etl-proxy.md) | Monthly lines with snake_case stock keys (`beginning_balance`, …) |

### Planned endpoint families (phase 2 — catalog only)

1. **Reuse MOH 647 A–J JSON** — beginning, received, issued/dispensed, losses, ±adj, physical, days OOS for tracer products.
2. **Vaccine ledger / 710 logistics JSON** — dose balances per antigen for ESM 710 Section B / HPV logistics.
3. **Later shaped aggregates** — 743 Rev 2026, 747A, 730B, 734, TB FCDRR matching KHIS DE lists under `docs/khis-datasets/`.

---

## Ops / rename feedback vs net-new builds

Group 4 feedback mixes **already shipped**, **ops/UI rename**, and **net-new report work**. Do not treat rename items as missing report templates.

### Done (do not re-build)

| Feedback item | Reality |
| --- | --- |
| Build S11 form (serialised) | Implemented: sequence `S11/%(year)s/`, print name `S11-%s`, menu Department Issues |
| Stock vouchers for dept issues / ± adjustments | Under Inventory → Stock vouchers |
| MOH 647 facility tracer report | Odoo wizard + PDF |
| Vaccine ledger / vaccine pickings | Under Stock vouchers |
| Vaccines as doses (not 20-dose vial framing) | Product/vaccine picking design; keep in ledger extension |

### Ops / rename / catalogue (not new report builds)

| Feedback | Status |
| --- | --- |
| Rename Stock Voucher flows (Internal Issues, Disposal, Physical Stock count, Positive/Negative adjustments, Stock Visibility, Moves → Transactions, etc.) | **Done (v1.0.93)** — under Operations → Adjustments; Deliveries → Issues/Dispensed; Moves History → Transactions; Product Variants / Internal transfers / Issue Departments / Other Facilities menus hidden |
| Brand vs INN / PPB catalogue alignment | Ops with Pharmacy / PPB |
| Confirm ARVs uploaded; GF $0 cost flag | Catalogue / receiving ops |
| Reporting history colours (receipt green / reduce red) | Done on Transactions qty (green in / red out); finer dispensed-vs-adjustment colours still optional |
| Lab QC deduction, HTS medical-supply rights, VTP partner testing | HIV/lab **workflow** — out of phase 1 reports |
| Workflow reorder alerts / bin-card mapping | Inventory config — separate |

### Deferred separate workstream

| Item | Note |
| --- | --- |
| Vaccine **tally sheet** | Explicitly out of phase 1; SDP tally vs ledger comparison later |

### Net-new (after phase 1 catalog)

| Build | Lane | Blocker / input |
| --- | --- | --- |
| Fill ESM 710 logistics from Odoo | Hybrid | Vaccine ledger JSON + antigen map |
| Upgrade ESM 743 to Rev 2026 + stock cols | Hybrid | KHIS `pUEyYJjnHTo`; Odoo 743 aggregate |
| Fill ESM 643 stock cols | Hybrid | Lab inventory policy + 643-shaped JSON |
| MOH 747A report | Hybrid | FP basket; KHIS `g3RQRuh8ikd` |
| MOH 730B re-supply (K) + catalogue maps | Odoo | Prisca formulas; map ARV/OI products |
| MOH 734 report | Hybrid | Nutrition rights; SAM/MAM/at-risk; KHIS `OmiPalU4t06` |
| TB packs / TB4–TB5 + catalogue maps | Odoo / clinical | Patient pack/box UI; map TB products |

---

## Out of scope for phase 1

- Tally sheet UI
- Implementing Odoo report REST or filling ESM stock cells
- Building 747 / 730 / 734 / TB UIs
- HIV / lab workflow changes (QC, HTS rights, partner testing)

---

## Security

Re-export KHIS metadata with a local `KHIS_API_TOKEN` only. Never commit DHIS2 PATs. See [`docs/khis-datasets/README.md`](khis-datasets/README.md).
