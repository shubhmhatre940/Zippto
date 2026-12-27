# Phase 2 — Data Quality & Cleaning Report

> Generated directly from `outputs/cleaning_audit.json` (produced by `sql/01_clean_orders.sql`, `sql/02_build_marts.sql`, and `src/clean_data.py`). Every count and rupee total below is code-backed and verified by `tests/test_cleaning.py`.

## 1. Data-Quality Issues, Rows Affected & Fixes Applied

| Issue | Rows Affected | Fix Applied | Before -> After Verification |
| --- | --- | --- | --- |
| 1. Mixed UTC & IST timestamps (`D4`) | 102,224 raw rows (`source_system = 'legacy_pos'`, 100% trailing `Z`) | Read `created_at` as raw `VARCHAR`; add `+ INTERVAL '5 hours 30 minutes'` to `legacy_pos` / `Z` rows and parse `app` rows as naive IST (`created_at_ist`). | Before: `102,224` UTC + `238,025` IST (`0` mismatches). After: `0` parse nulls, `0` delivered orders in closed IST hours `04–05`, `0` rows dropped. |
| 2. City spelling, case & whitespace variants (`D3`) | 102,359 raw rows (`20,665` with trailing whitespace; `13` raw strings) | Trim & lowercase `city` and map all 13 raw variants to the 4 canonical names in `stores.csv` (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`); fail on any unmapped value. | Before: `13` city strings. After: `4` canonical cities, `0` mismatches vs `stores.city`, `0` rows dropped. |
| 3. Exact & cross-source/city-variant duplicates (`D1`) | 3,702 extra duplicate `order_id` rows (`1,133` raw exact; `2,155` after IST+city; `1,547` cross-source `app`/`legacy_pos`) | Deduplicate all raw rows on `order_id` after IST & city standardization, ignoring `source_system` (deterministic tie-break: prefer `app`, then canonical city). | Before: `340,249` rows. After: `336,547` rows (`-3,702`: `3,477` DELIVERED, `123` REFUNDED, `102` CANCELLED; incl. `17` test dups). |
| 4. QA / test orders & impossible `discount > gmv` / orphan customer (`D2`) | 917 raw rows / `900` unique test orders (`is_test = TRUE`, `T`-prefix, `C_TEST_QA`, `gmv = 1.0`); caused all `171` raw `discount > gmv` and `917` orphan customer rows | Filter `WHERE NOT is_test` after deduplication. | Before: `336,547` rows. After: `335,647` rows (`-900`: `870` DELIVERED, `30` CANCELLED). `discount > gmv` -> `0`; orphan customers -> `0`. |
| 5. Refund negative rows with `-R` suffix & `+6.0h` timestamp lag (`D5`) | 10,005 unique `REFUNDED` rows (incl. `36` lagged rows on `2026-11-23`) | Strip `-R` suffix (`base_order_id`) and left-join 1-to-1 onto parent `DELIVERED` orders; attribute every refund to the parent order's `created_at_ist`. | Matched: `10,005 / 10,005` (100%, `0` orphans). Since launch: `4,320` day + `1,357` night (`4,328` pre-launch). Delivered orders on `2026-11-23` = `0`. |
| 6. Cancelled orders & missing `delivered_minutes` (`D6`, `D10`) | 8,661 unique non-test `CANCELLED` rows (100% missing `delivered_minutes`) | Exclude `CANCELLED` rows from primary delivered mart `orders_delivered.parquet` (retained in `orders_all_cleaned.parquet` for audit); incur `₹0` rider/packaging cost. | Delivered mart = `316,981` rows (`0` missing `delivered_minutes`). |
| 7. Night store-night calendar & cost parameterization (`D9`, `D10`) | `896` enabled store-nights (`2026-09-28` to `2026-11-22`) | Copy `cost_sheet.json` to `data/processed/cost_sheet.json`; read all cost rates dynamically in SQL (`read_json_auto`); build explicit `16 × 56` store-night calendar spine from launch to last delivered date. | `896` store-nights (`0` zero-order); total night store cost = `₹2,060,800.00` (matches allocated sum `₹2,060,800.00`). |

## 2. Row Counts Before and After Each Cleaning Step

| Step | Rows Before | Rows After | Delta | DELIVERED | REFUNDED | CANCELLED | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0. Raw `data/raw/orders.csv` | — | 340,249 | 0 | 321,328 | 10,128 | 8,793 | Includes `917` `is_test = TRUE` raw rows. |
| 1. UTC -> IST timestamp conversion (`D4`) | 340,249 | 340,249 | 0 | 321,328 | 10,128 | 8,793 | `102,224` UTC rows shifted `+05:30`; `0` nulls. |
| 2. City name standardization (`D3`) | 340,249 | 340,249 | 0 | 321,328 | 10,128 | 8,793 | `102,359` rows standardized (`13 -> 4` cities). |
| 3. Deduplicate on `order_id` (`D1`, Q10) | 340,249 | 336,547 | -3,702 | 317,851 | 10,005 | 8,691 | Removed `3,477` DELIV, `123` REF, `102` CANC. |
| 4. Remove `is_test = TRUE` -> `orders_all_cleaned.parquet` (`D2`) | 336,547 | 335,647 | -900 | 316,981 | 10,005 | 8,661 | Removed `870` test DELIV + `30` test CANC. |
| 5. Scope to `DELIVERED` & attach linked refunds + dimensions + costs -> `orders_delivered.parquet` (`D5–D10`, Q1) | 335,647 | 316,981 | -18,666 non-delivered rows (`10,005` refunds attached as columns) | 316,981 | Attached (`10,005`) | Excluded (`8,661`) | Pre-launch: `143,255`; Since launch: `173,726` (`144,383` Day + `29,343` Night). |

## 3. Delivered Row Preservation Across Every Join

| Join Check | Row Count | Delta vs Base |
| --- | --- | --- |
| Base `orders_all_cleaned WHERE status = 'DELIVERED'` | 316,981 | 0 |
| + `LEFT JOIN refunds_linked` (on `order_id = base_order_id`) | 316,981 | 0 |
| + `LEFT JOIN dim_stores` (on `store_id`) | 316,981 | 0 |
| + `LEFT JOIN dim_customers` (on `customer_id`) | 316,981 | 0 |
| + `LEFT JOIN dim_riders` (on `rider_id`) | 316,981 | 0 |
| + `LEFT JOIN dim_experiment` (on `customer_id`) | 316,981 | 0 |
| + `LEFT JOIN dim_cost_rider_by_hour` (on `order_hour_ist`) | 316,981 | 0 |
| + `LEFT JOIN store_nights` (on `store_id, order_date_ist` for SL night) | 316,981 | 0 |
| Final `orders_delivered.parquet` (all joins combined) | 316,981 | 0 |

## 4. Money Conservation Checks (Tolerance: ₹0.01)

Cost parameters loaded dynamically from `data/processed/cost_sheet.json`: `gross_margin_on_goods = 0.22`, `packaging_cost_per_order = ₹7.00`, `night_store_cost_per_store_per_night_inr = ₹2,300.00`.

| Monetary Check | Expected / Pre-Join | Actual / Post-Join | Abs Diff (<= ₹0.01) |
| --- | --- | --- | --- |
| Delivered Gross GMV (all 16w): pre-join vs `orders_delivered` | ₹179,631,206.20 | ₹179,631,206.20 | ₹0.00 |
| Delivered Discount (all 16w): pre-join vs `orders_delivered` | ₹3,707,360.81 | ₹3,707,360.81 | ₹0.00 |
| Delivered Delivery Fee (all 16w): pre-join vs `orders_delivered` | ₹4,654,295.00 | ₹4,654,295.00 | ₹0.00 |
| Refunded GMV (all 16w): `-SUM(gmv)` in `REFUNDED` vs `SUM(refund_gmv_abs)` in `orders_delivered` | ₹3,374,553.45 | ₹3,374,553.45 | ₹0.00 |
| Net GMV (all 16w): `GMV - Refund` vs `SUM(net_gmv)` | ₹176,256,652.75 | ₹176,256,652.75 | ₹0.00 |
| Night Store Cost (since launch): `store_nights` spine (`896 × ₹2,300`) vs `SUM(night_store_cost_allocated)` | ₹2,060,800.00 | ₹2,060,800.00 | ₹0.00 |

## 5. Processed Outputs (`data/processed/`)

| File | Size (Bytes) | Size (MB) | SHA-256 (prefix) |
| --- | --- | --- | --- |
| `data/processed/cost_rider_by_hour.parquet` | 529 | 0.001 MB | `52a60097c930...` |
| `data/processed/cost_sheet.json` | 324 | 0.000 MB | `fc6edd8559a5...` |
| `data/processed/customers.parquet` | 76,038 | 0.072 MB | `d8d1b40aff81...` |
| `data/processed/experiment_assignment.parquet` | 21,958 | 0.021 MB | `e989fd6cc15b...` |
| `data/processed/orders_all_cleaned.parquet` | 7,589,873 | 7.238 MB | `7738c8143ef6...` |
| `data/processed/orders_delivered.parquet` | 12,601,918 | 12.018 MB | `b714dddc1b00...` |
| `data/processed/riders.parquet` | 737 | 0.001 MB | `4528e6a8e6e5...` |
| `data/processed/store_nights.parquet` | 11,754 | 0.011 MB | `a8a0fe9c3eef...` |
| `data/processed/stores.parquet` | 700 | 0.001 MB | `feefa8908c65...` |
| **Total** | **20,303,831** | **19.363 MB** | — |

