# Phase 1 — Raw Data Profile (`data/raw/`)

> Generated strictly read-only from `data/raw/` by `src/profile_raw.py` -> `outputs/data_profile_metrics.json` -> `src/render_data_profile.py`. No files in `data/raw/` were modified and no data has been cleaned.

## 1. File Inventory (All 9 Files in `data/raw/`)

| File | Size (Bytes) | SHA-256 (prefix) | Role |
| --- | --- | --- | --- |
| `README.md` | 810 | `a26302af0458...` | Dataset overview (v1.1) and known mess summary |
| `cost_rider_by_hour.csv` | 208 | `4f8ba6517b8b...` | Lookup: rider cost per order by hour (`0-23`) |
| `cost_sheet.json` | 324 | `fc6edd8559a5...` | Config: margin, packaging, night store cost & formula notes |
| `customers.csv` | 1,172,579 | `27f8a912c857...` | Dimension: customer master (`city`, `signup_date`) |
| `experiment_assignment.csv` | 1,260,629 | `93f293de82d9...` | Experiment assignment (`free_delivery` vs `control`) |
| `orders.csv` | 36,922,116 | `edc4f4fe3445...` | Fact table: order events (delivered, cancelled, refunded) |
| `questions.md` | 1,811 | `182127572eda...` | The 12 business questions and stated metric definitions |
| `riders.csv` | 4,094 | `08f1467ad0ae...` | Dimension: delivery riders (`city`) |
| `stores.csv` | 628 | `1cb786716e2d...` | Dimension: dark stores (`city`, `night_enabled`) |

### 1.1 `cost_sheet.json` (Verbatim)
```json
{
  "gross_margin_on_goods": 0.22,
  "packaging_cost_per_order": 7.0,
  "night_store_cost_per_store_per_night_inr": 2300.0,
  "notes": "Net revenue = 22% of (GMV - discount) + delivery fee. Night store cost applies to night-enabled stores for every night (00:00-04:00 IST) since launch, spread over that store-night's orders."
}
```

### 1.2 `README.md` (11 lines)
```markdown
# Zippto Night Owl dataset (v1.1)

India AI Open, Round 2, Data Analyst (Build).

- `orders.csv`: about 340,000 raw order rows over 16 weeks (from 3 August 2026), with promo codes, delivery fees, promised and delivered minutes, refunds (negative rows, status REFUNDED) and real-world mess: duplicates, city spellings, UTC and IST timestamps mixed (`source_system`), test orders.
- `customers.csv`, `stores.csv`, `riders.csv`: dimensions.
- `experiment_assignment.csv`: each customer's group (`free_delivery` or `control`) for the night free-delivery experiment.
- `cost_sheet.json`, `cost_rider_by_hour.csv`: margin, packaging, night store and rider costs.
- `questions.md`: the 12 business questions and the definitions to use.

v1.1 adds `questions.md` and this README. The data files are unchanged from v1.
```

### 1.3 `questions.md` (22 lines)
```markdown
# Zippto Night Owl: the 12 business questions

Definitions used in every question:
- **Night** = orders placed between 00:00 and 04:00 **IST**. Everything else is **day**.
- **Since launch** = orders placed on or after **28 September 2026, 00:00 IST** (night delivery launched in week 9).
- Answer on **cleaned** data: delivered orders only, duplicates, test orders and city spellings fixed, timestamps in IST. Refunds are separate negative rows linked by `order_id`.
- Costs come from `cost_sheet.json` and `cost_rider_by_hour.csv`.

Put each answer, with the query that produced it, in your answer table.

1. How many **delivered orders** are there after cleaning (all 16 weeks)?
2. What is the **net GMV** (GMV minus refunds) by city since launch? Rank the cities.
3. What **share of orders** since launch are night orders (%)?
4. What is the **average order value** (GMV) of night orders and of day orders since launch?
5. What is the **on-time %** (delivered within the promised minutes) for night and for day orders since launch?
6. What is the **contribution margin per order** for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)?
7. Which **city** has the most negative contribution margin per night order?
8. What is the **night repeat rate**: of customers with at least one night order since launch, what % placed 2 or more?
9. What is the **refund rate** (refunded GMV as % of GMV) for night and for day orders since launch?
10. How many **duplicate order rows** did you remove?
11. How many **raw rows** have timestamps stamped in UTC?
12. Experiment: how many **night orders per assigned user** did the free-delivery group and the control group place since launch, and what is the % lift?
```

## 2. Per-Table Structural Profiles (All 6 CSV Tables)

| Table | Rows | Cols | Raw Exact Full-Row Dups | Key Candidate | Date Range |
| --- | --- | --- | --- | --- | --- |
| `orders.csv` | 340,249 | 15 | 1,133 | `order_id` (336,547 distinct / 340,249 rows — NOT unique) | IST: `2026-08-03 06:00:31` to `2026-11-23 05:03:47` |
| `customers.csv` | 42,000 | 3 | 0 | `customer_id` (unique: 42,000) | `2025-06-30` to `2026-08-03` |
| `stores.csv` | 28 | 3 | 0 | `store_id` (unique: 28) | N/A |
| `riders.csv` | 240 | 2 | 0 | `rider_id` (unique: 240) | N/A |
| `experiment_assignment.csv` | 42,000 | 3 | 0 | `customer_id` (unique: 42,000) | `2026-09-28` (single date) |
| `cost_rider_by_hour.csv` | 24 | 2 | 0 | `hour` (unique: `0..23`, 24 rows) | N/A |

### 2.1 `orders.csv` (340,249 rows, 15 columns)

| Column | DuckDB Type | Null / Empty (%) | Distinct (Non-Empty) | Range / Categorical Values / Notes |
| --- | --- | --- | --- | --- |
| `order_id` | `VARCHAR` | 0 (0.00%) | 336,547 | — |
| `customer_id` | `VARCHAR` | 0 (0.00%) | 40,403 | — |
| `store_id` | `VARCHAR` | 0 (0.00%) | 28 | — |
| `rider_id` | `VARCHAR` | 0 (0.00%) | 240 | — |
| `city` | `VARCHAR` | 0 (0.00%) | 13 | edge whitespace: 20,665; values: 'Bengaluru': 80,300, 'Mumbai': 72,839, 'Gurugram': 42,640, 'Hyderabad': 42,111, 'Bombay': 15,687, 'mumbai': 15,577, 'bengaluru ': 11,624, 'Bangalore': 11,578, 'BLR': 11,501, 'Gurgaon': 9,228, 'gurugram': 9,088, 'hyderabad ': 9,041, 'Hyd': 9,035 |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | 0 (0.00%) | 333,070 | IST `2026-08-03 06:00:31` .. `2026-11-23 05:03:47` |
| `source_system` | `VARCHAR` | 0 (0.00%) | 2 | values: 'app': 238,025, 'legacy_pos': 102,224 |
| `status` | `VARCHAR` | 0 (0.00%) | 3 | values: 'DELIVERED': 321,328, 'REFUNDED': 10,128, 'CANCELLED': 8,793 |
| `gmv` | `DOUBLE` | 0 (0.00%) | 105,242 | min=-3166.67, p50=501.25, max=4088.4 |
| `discount` | `DOUBLE` | 0 (0.00%) | 5,120 | min=0.0, p50=0.0, max=75.0 |
| `delivery_fee` | `DOUBLE` | 0 (0.00%) | 3 | min=0.0, p50=15.0, max=25.0; values: '15.0': 299,102, '0.0': 26,806, '25.0': 14,341 |
| `promo_code` | `VARCHAR` | 280,899 (82.56%) | 2 | values: '': 280,899, 'SAVE15': 53,726, 'NIGHT15': 5,624 |
| `promised_minutes` | `BIGINT` | 0 (0.00%) | 2 | min=10.0, p50=10.0, max=15.0; values: '10': 307,854, '15': 32,395 |
| `delivered_minutes` | `DOUBLE` | 18,921 (5.56%) | 24 | min=4.0, p50=9.0, max=27.0 |
| `is_test` | `BOOLEAN` | 0 (0.00%) | 2 | values: 'False': 339,332, 'True': 917 |

### 2.2 `customers.csv` (42,000 rows, 3 columns)

| Column | DuckDB Type | Null / Empty (%) | Distinct (Non-Empty) | Range / Categorical Values / Notes |
| --- | --- | --- | --- | --- |
| `customer_id` | `VARCHAR` | 0 (0.00%) | 42,000 | — |
| `city` | `VARCHAR` | 0 (0.00%) | 4 | values: 'Bengaluru': 14,374, 'Mumbai': 12,641, 'Gurugram': 7,527, 'Hyderabad': 7,458 |
| `signup_date` | `DATE` | 0 (0.00%) | 400 | `2025-06-30` .. `2026-08-03` |

### 2.3 `stores.csv` (28 rows, 3 columns)

| Column | DuckDB Type | Null / Empty (%) | Distinct (Non-Empty) | Range / Categorical Values / Notes |
| --- | --- | --- | --- | --- |
| `store_id` | `VARCHAR` | 0 (0.00%) | 28 | — |
| `city` | `VARCHAR` | 0 (0.00%) | 4 | values: 'Bengaluru': 7, 'Mumbai': 7, 'Gurugram': 7, 'Hyderabad': 7 |
| `night_enabled` | `BOOLEAN` | 0 (0.00%) | 2 | values: 'True': 16, 'False': 12 |

### 2.4 `riders.csv` (240 rows, 2 columns)

| Column | DuckDB Type | Null / Empty (%) | Distinct (Non-Empty) | Range / Categorical Values / Notes |
| --- | --- | --- | --- | --- |
| `rider_id` | `VARCHAR` | 0 (0.00%) | 240 | — |
| `city` | `VARCHAR` | 0 (0.00%) | 4 | values: 'Bengaluru': 60, 'Mumbai': 60, 'Gurugram': 60, 'Hyderabad': 60 |

### 2.5 `experiment_assignment.csv` (42,000 rows, 3 columns)

| Column | DuckDB Type | Null / Empty (%) | Distinct (Non-Empty) | Range / Categorical Values / Notes |
| --- | --- | --- | --- | --- |
| `customer_id` | `VARCHAR` | 0 (0.00%) | 42,000 | — |
| `experiment_group` | `VARCHAR` | 0 (0.00%) | 2 | values: 'free_delivery': 21,098, 'control': 20,902 |
| `assigned_at` | `DATE` | 0 (0.00%) | 1 | `2026-09-28` .. `2026-09-28`; values: '2026-09-28': 42,000 |

### 2.6 `cost_rider_by_hour.csv` (24 rows, 2 columns)

| Column | DuckDB Type | Null / Empty (%) | Distinct (Non-Empty) | Range / Categorical Values / Notes |
| --- | --- | --- | --- | --- |
| `hour` | `BIGINT` | 0 (0.00%) | 24 | min=0.0, p50=11.5, max=23.0 |
| `rider_cost_per_order` | `DOUBLE` | 0 (0.00%) | 3 | min=34.0, p50=34.0, max=58.0; values: '34.0': 16, '58.0': 4, '42.0': 4 |

## 3. Key Candidates & Join Coverage

| Join Relationship | Matched | Unmatched / Orphan | Coverage | Evidence / Notes |
| --- | --- | --- | --- | --- |
| `orders.customer_id` -> `customers.customer_id` | 339,332 | 917 | 99.73% | All 917 orphan rows belong to 1 ID: `C_TEST_QA` (`is_test = True`). 0 non-test orphans. |
| `orders.store_id` -> `stores.store_id` | 340,249 | 0 | 100.00% | All 28 stores matched; 0 empty, 0 orphans. |
| `orders.rider_id` -> `riders.rider_id` | 340,249 | 0 | 100.00% | All 240 riders matched; 0 empty `rider_id` even on CANCELLED/REFUNDED. |
| `orders.customer_id` -> `experiment_assignment.customer_id` | 339,332 | 917 | 99.73% | All 917 unmatched rows (`84` night since launch) are `C_TEST_QA`. |
| `customers.customer_id` <-> `experiment_assignment.customer_id` | 42,000 | 0 | 100.00% | Exact 1-to-1 bijection across all 42,000 customers. (`1,598` customers placed 0 orders of any status in 16 weeks; `1,666` placed 0 delivered orders.) |
| `orders` IST hour -> `cost_rider_by_hour.hour` | 340,249 | 0 | 100.00% | All hours `0..23` covered (`₹58` for 0–3, `₹42` for 4–5 & 22–23, `₹34` for 6–21). |

- **Cross-table city consistency (after normalizing `orders.city` in memory):** `orders.city` vs `stores.city` mismatches = **0**; vs `riders.city` = **0**; vs `customers.city` = **0**.

## 4. Data-Quality Hunts (Counts & Raw Examples)

### 4.1 Hunt 1 — Exact and Near Duplicates (Raw vs In-Memory IST + City Normalized)

- **Non-order tables (`customers`, `stores`, `riders`, `experiment_assignment`, `cost_rider_by_hour`):** **0** exact or key duplicates across all 5 tables.
- **`orders.csv`:** `340,249` raw rows contain `336,547` distinct `order_id`s -> **`3,702` duplicate `order_id` rows** (every duplicate `order_id` appears **exactly 2 times**; max multiplicity = 2; **0** cross-`order_id` near-duplicates sharing `(customer_id, created_at_ist, status)`).

| Duplicate Detection Basis (In Memory) | Extra Duplicate Rows | Delta vs Raw Exact | Breakdown / Why |
| --- | --- | --- | --- |
| 1. Raw exact full-row duplicates (all 15 raw columns) | 1,133 | Baseline | DELIVERED: 1,053, REFUNDED: 42, CANCELLED: 38 |
| 2. After converting `created_at` to IST ONLY (raw `city`, keeping `source_system`) | 1,133 | +0 vs raw | Every UTC/IST duplicate pair also differs in `source_system` (`legacy_pos` vs `app`). |
| 3. After normalizing `city` ONLY (raw `created_at`, keeping `source_system`) | 2,155 | +1,022 vs raw | Reveals 1,022 pairs differing only in city spelling/case/trailing space. |
| 4. After converting `created_at` to IST AND normalizing `city` (keeping `source_system`) | 2,155 | +1,022 vs raw | DELIVERED: 2,018, REFUNDED: 73, CANCELLED: 64 |
| 5. After IST + city normalization AND ignoring `source_system` (`app` vs `legacy_pos`) | 3,702 | +2,569 vs raw (+1,547 vs step 4) | Captures **100%** of all `3,702` duplicate `order_id` pairs (`3,685` non-test + `17` test). |

**Exact decomposition of all 3,702 duplicate `order_id` pairs (zero other columns ever differ):**

| Raw Columns Differing Within Duplicate `order_id` Pair | Pairs | % of All 3,702 Pairs |
| --- | --- | --- |
| EXACT_MATCH | 1,133 | 30.61% |
| city | 1,022 | 27.61% |
| created_at, source_system | 775 | 20.93% |
| city, created_at, source_system | 772 | 20.85% |

After converting `created_at` to IST and normalizing `city`, **0 pairs** differ on `created_at_ist`, `city_norm`, `customer_id`, `store_id`, `rider_id`, `status`, `gmv`, `discount`, `delivery_fee`, `promo_code`, `promised_minutes`, `delivered_minutes`, or `is_test`; the remaining **1,547** pairs (`775 + 772`) differ **exclusively** on `source_system` (`app` vs `legacy_pos`) because the same order was ingested once in IST (`app`) and once in UTC (`legacy_pos`).

**Duplicate `order_id` count by `is_test` and `status`:**

| `is_test` | `status` | Extra Duplicate Rows |
| --- | --- | --- |
| False | CANCELLED | 101 |
| False | DELIVERED | 3,461 |
| False | REFUNDED | 123 |
| True | CANCELLED | 1 |
| True | DELIVERED | 16 |

**Raw duplicate examples:**

*A. Raw exact duplicate pair (`O0000987`):*
| raw_row_num | order_id | city | created_at | source_system | status | gmv |
| --- | --- | --- | --- | --- | --- | --- |
| 43056 | O0000987 | 'Hyderabad' | 2026-08-05 20:18:58 | app | DELIVERED | 529.04 |
| 157416 | O0000987 | 'Hyderabad' | 2026-08-05 20:18:58 | app | DELIVERED | 529.04 |

*B. Newly exact after city normalization (`O0001556` — trailing space in `'hyderabad '`):*
| raw_row_num | order_id | city | created_at | source_system | status | gmv | created_at_ist_str | city_norm |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 45973 | O0001556 | 'hyderabad ' | 2026-08-04T12:57:01Z | legacy_pos | DELIVERED | 417.97 | 2026-08-04 18:27:01 | Hyderabad |
| 260781 | O0001556 | 'Hyderabad' | 2026-08-04T12:57:01Z | legacy_pos | DELIVERED | 417.97 | 2026-08-04 18:27:01 | Hyderabad |

*C. Cross-source duplicate (`O0000129` — differs in raw city `'mumbai'`/`'Mumbai'`, UTC vs IST timestamp for the exact same second `2026-08-03 07:09:24` IST, and `source_system`):*
| raw_row_num | order_id | city | created_at | source_system | status | gmv | created_at_ist_str | city_norm |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 86888 | O0000129 | 'mumbai' | 2026-08-03 07:09:24 | app | DELIVERED | 473.98 | 2026-08-03 07:09:24 | Mumbai |
| 162196 | O0000129 | 'Mumbai' | 2026-08-03T01:39:24Z | legacy_pos | DELIVERED | 473.98 | 2026-08-03 07:09:24 | Mumbai |

### 4.2 Hunt 2 — City Spelling and Case Variants

- `customers.csv`, `stores.csv`, and `riders.csv` contain **only the 4 canonical city spellings** (`Bengaluru`, `Gurugram`, `Hyderabad`, `Mumbai`) with 0 whitespace/case errors.
- `orders.csv` contains **13 distinct raw strings** mapping to the 4 canonical cities; **102,359 raw rows (30.08%)** use a non-canonical variant (including **20,665 rows** with trailing spaces: `'bengaluru '` and `'hyderabad '`).

| Raw `orders.city` (repr) | Canonical City | Raw Rows | % of Orders | Type |
| --- | --- | --- | --- | --- |
| 'Bengaluru' | Bengaluru | 80,300 | 23.60% | Canonical |
| 'bengaluru ' | Bengaluru | 11,624 | 3.42% | Variant |
| 'Bangalore' | Bengaluru | 11,578 | 3.40% | Variant |
| 'BLR' | Bengaluru | 11,501 | 3.38% | Variant |
| 'Gurugram' | Gurugram | 42,640 | 12.53% | Canonical |
| 'Gurgaon' | Gurugram | 9,228 | 2.71% | Variant |
| 'gurugram' | Gurugram | 9,088 | 2.67% | Variant |
| 'Hyderabad' | Hyderabad | 42,111 | 12.38% | Canonical |
| 'hyderabad ' | Hyderabad | 9,041 | 2.66% | Variant |
| 'Hyd' | Hyderabad | 9,035 | 2.66% | Variant |
| 'Mumbai' | Mumbai | 72,839 | 21.41% | Canonical |
| 'Bombay' | Mumbai | 15,687 | 4.61% | Variant |
| 'mumbai' | Mumbai | 15,577 | 4.58% | Variant |

### 4.3 Hunt 3 — Mixed UTC and IST Timestamps

- **Exact format breakdown across all 340,249 raw rows:** `102,224` rows (`30.04%`) match `YYYY-MM-DDTHH:MM:SSZ` (UTC), and `238,025` rows (`69.96%`) match `YYYY-MM-DD HH:MM:SS` (IST). **0** parse failures and **0** other formats.
- **100% deterministic UTC identification:** `source_system == 'legacy_pos'` (`102,224` rows) and `created_at LIKE '%Z'` (`102,224` rows) agree on **100.00% of rows** (`utc_z_but_not_legacy_pos = 0`, `legacy_pos_but_not_utc_z = 0`). All `app` rows (`238,025`) are naive IST.
- **Independent statistical proof (operating hours):** On delivered non-test orders, `app` has **0 orders during IST hours `04` and `05`** (stores closed 04:00–05:59 IST). Unconverted `legacy_pos` has `3,993` rows at hour `04` and `4,802` rows at hour `05` (and 0 at hour `23`). After adding `+05:30`, `legacy_pos` drops to **0 orders at IST hours `04` and `05`** and matches `app`'s hourly curve across all 22 active hours.
- **Boundary shifts from UTC -> IST (`+05:30`):** `10,206` raw UTC rows shift **into** night (`00:00–03:59 IST`), `7,504` shift **out of** night, and `201` cross the launch boundary (`2026-09-28 00:00:00 IST`).
- **IST date range:** Delivered non-test orders span **`2026-08-03 06:00:31`** to **`2026-11-22 23:59:33`** (exactly 16 weeks / 112 calendar days: 56 pre-launch days `2026-08-03..2026-09-27` + 56 since-launch days `2026-09-28..2026-11-22`). All raw rows extend to **`2026-11-23 05:03:47`** solely because of **36** `+6h`-lagged `REFUNDED` rows on `2026-11-23`.

| `source_system` | `created_at` Raw Pattern | Raw Rows |
| --- | --- | --- |
| app | SPACE_NAIVE (YYYY-MM-DD HH:MM:SS) | 238,025 |
| legacy_pos | ISO_UTC_Z (YYYY-MM-DDTHH:MM:SSZ) | 102,224 |

**Raw UTC & IST timestamp samples:**

| raw_row_num | order_id | source_system | created_at | created_at_ist_str | city | status |
| --- | --- | --- | --- | --- | --- | --- |
| 2 | O0070731 | legacy_pos | 2026-08-24T13:17:47Z | 2026-08-24 18:47:47 | 'Gurugram' | DELIVERED |
| 16 | O0316234 | legacy_pos | 2026-11-18T16:38:54Z | 2026-11-18 22:08:54 | 'Bengaluru' | DELIVERED |
| 18 | O0229191 | legacy_pos | 2026-10-21T12:39:11Z | 2026-10-21 18:09:11 | 'Bangalore' | DELIVERED |
| 3 | O0281663 | app | 2026-11-10 18:02:19 | 2026-11-10 18:02:19 | 'mumbai' | DELIVERED |
| 4 | O0129039 | app | 2026-09-22 07:25:16 | 2026-09-22 07:25:16 | 'Bengaluru' | DELIVERED |
| 5 | O0012332 | app | 2026-08-04 12:01:43 | 2026-08-04 12:01:43 | 'bengaluru ' | DELIVERED |

### 4.4 Hunt 4 — Refunds as Negative Rows & Linkage to Original Orders

- **Negative rows:** Exactly **`10,128`** raw rows have `status == 'REFUNDED'` (`10,005` unique refund `order_id`s + `123` duplicates). **100%** have negative `gmv` (`-3166.67` to `-24.55`, median `-286.62`), `discount = 0.0`, `delivery_fee = 0.0`, `promo_code = ''`, `delivered_minutes = NULL`, `is_test = False`. **0** non-refund rows have negative `gmv`.
- **Linkage via `-R` suffix (critical finding):** **100% (`10,128 / 10,128`)** of refund `order_id`s end with `-R` (e.g., `O0306630-R`). Joining on raw `order_id` yields **0 matches**. Stripping `-R` (`base_order_id = REPLACE(order_id, '-R', '')`) links **`10,005 / 10,005` (100.00%)** 1-to-1 to a non-test **`DELIVERED`** order (`0` orphans, `0` cancelled, `0` test orders, max `1` refund per order, `0` mismatches on `customer_id`, `store_id`, `rider_id`, or normalized `city`).
- **Partial vs full refunds:** Only **66** (`0.66%`) are full-GMV refunds (`|refund_gmv| == orig_gmv`); **9,939** (`99.34%`) are **partial refunds** ranging uniformly from `20.0%` to `100.0%` of original GMV (p25=40%, p50=60%, p75=80%). On `1,790` refunded orders the original had a promo discount, and on `9,267` the original paid a delivery fee — neither is reversed on the refund row.
- **Exact `+6.0 hour` refund lag (critical boundary trap):** Every single refund row is stamped **exactly +6.0 hours** after the original order's IST timestamp (`min = p50 = max = 6.0 hours`). Consequently:
  - **`1,357` / `1,357` (100%)** of night-order refunds are stamped during **day (`06:00–09:59 IST`)**.
  - **`2,946`** evening day-order refunds (`18:00–21:59 IST`) are stamped during **night (`00:00–03:59 IST`)** — creating all `1,473` raw pre-launch night rows and all `1,267` raw night rows at `night_enabled = False` stores.
  - **`33`** pre-launch orders (`2026-09-27` evening) have refund rows stamped after launch (`2026-09-28 00:00–05:59 IST`).
  - **`36`** Week-16 orders (`2026-11-22` evening) have refund rows stamped on **`2026-11-23`**.

**Refund counts by attribution rule (unique linked refunds = 10,005):**

| Segment | By Original Order IST Timestamp (Recommended) | By Refund Row IST Timestamp (Wrong — +6h Shifted) | Delta |
| --- | --- | --- | --- |
| Pre-launch Day | 4,328 | 2,834 | -1,494 |
| Pre-launch Night | 0 | 1,461 | +1,461 |
| Since-launch Day | 4,320 | 4,225 | -95 |
| Since-launch Night | 1,357 | 1,485 | +128 (completely wrong orders!) |

**Linked refund raw examples:**

| raw_row_num | order_id | base_order_id | gmv | gmv_orig | created_at_ist_str_orig | created_at_ist_str | lag_hours |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 12 | O0306630-R | O0306630 | -369.65 | 397.47 | 2026-11-19 11:30:18 | 2026-11-19 17:30:18 | 6.0 |
| 59 | O0191471-R | O0191471 | -348.86 | 459.03 | 2026-10-07 02:55:34 | 2026-10-07 08:55:34 | 6.0 |
| 72 | O0161157-R | O0161157 | -545.61 | 768.46 | 2026-10-03 19:51:18 | 2026-10-04 01:51:18 | 6.0 |
| 75 | O0243036-R | O0243036 | -561.78 | 561.78 | 2026-10-26 21:52:17 | 2026-10-27 03:52:17 | 6.0 |
| 86 | O0020136-R | O0020136 | -226.51 | 1078.64 | 2026-08-13 22:13:30 | 2026-08-14 04:13:30 | 6.0 |

### 4.5 Hunt 5 — Test Orders

- **Explicit `is_test == True`:** **917 raw rows** (`900` unique `order_id`s: `870` `DELIVERED` + `30` `CANCELLED`, `0` `REFUNDED`, `17` duplicates).
- **100% consistent synthetic fingerprint:** All `917` rows have `order_id` starting with `'T'` (`917`), `customer_id == 'C_TEST_QA'` (`917`), and `gmv == 1.0` (`917`).
- **Implicit test hunt among `is_test == False`:** **0** regex hits (`test|qa|dummy|demo|fake|internal|debug|sample|sandbox`) across all text columns, **0** `T`-prefixed `order_id`s, **0** orders with `gmv <= 10.0`, and **0** `C_TEST_QA` rows.

**Test order raw examples (note row 2712 has `gmv = 1.0`, `discount = 75.0`):**

| raw_row_num | order_id | customer_id | store_id | city | created_at | status | gmv | discount | promo_code | is_test |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 735 | T0255645 | C_TEST_QA | SBEN01 | 'Bengaluru' | 2026-10-30T21:24:05Z | DELIVERED | 1.0 | 0.0 |  | True |
| 897 | T0097453 | C_TEST_QA | SMUM03 | 'Bombay' | 2026-09-12T02:20:10Z | DELIVERED | 1.0 | 0.0 |  | True |
| 1196 | T0284164 | C_TEST_QA | SMUM00 | 'Bombay' | 2026-11-11 19:48:57 | DELIVERED | 1.0 | 0.0 |  | True |
| 1579 | T0123044 | C_TEST_QA | SHYD03 | 'Hyderabad' | 2026-09-14 12:23:35 | DELIVERED | 1.0 | 0.0 |  | True |
| 2712 | T0034652 | C_TEST_QA | SGUR04 | 'Gurugram' | 2026-08-10 18:31:44 | DELIVERED | 1.0 | 75.0 | SAVE15 | True |

### 4.6 Hunt 6 — Impossible Values, Missing Delivery Times, Orphans, Outliers & Experiment Integrity

#### A. Impossible Values & Business-Rule Checks
| Check | Count | Explanation |
| --- | --- | --- |
| Non-refund `gmv <= 0` or null | 0 | Clean |
| `discount < 0` or `delivery_fee < 0` | 0 | Clean |
| Non-refund `discount > gmv` | 171 | 100% are `is_test = True` (`gmv = 1.0` with promo: 163 DELIVERED + 8 CANCELLED). **0** on non-test rows. |
| `promised_minutes <= 0` or `delivered_minutes <= 0` | 0 | Clean (`promised_minutes` is 100% 10 for day, 15 for night). |
| Order date `< customer.signup_date` | 0 | Clean (0 rows). |
| Pre-launch night rows (`< 2026-09-28`, 00:00–03:59 IST) | 1,473 | **100% are `+6h`-lagged `REFUNDED` rows** of pre-launch evening day orders. **0** delivered or cancelled. |
| Night rows at `night_enabled = False` stores | 1,267 | **100% are `+6h`-lagged `REFUNDED` rows** of evening day orders. **0** delivered or cancelled. |
| Rows on `2026-11-23` (after 16-week window) | 36 | **100% are `+6h`-lagged `REFUNDED` rows** (`2026-11-23 00:00:21` to `2026-11-23 05:03:47`) of `2026-11-22` orders. |
| Promo vs discount consistency (`discount = min(0.15*gmv, 75)`) | 56,990 / 56,990 | 100.00% exact match; 0 discounts without promo, 0 promos with 0 discount. `SAVE15` is day-only; `NIGHT15` is night-only. |

#### B. Missing Delivery Times & Nulls by Status
| `status` | Raw Rows | Missing `delivered_minutes` | % Missing | Missing `promised_minutes` | Missing `rider_id` |
| --- | --- | --- | --- | --- | --- |
| CANCELLED | 8,793 | 8,793 | 100.00% | 0 | 0 |
| DELIVERED | 321,328 | 0 | 0.00% | 0 | 0 |
| REFUNDED | 10,128 | 10,128 | 100.00% | 0 | 0 |

**0** `DELIVERED` rows are missing `delivered_minutes`, `promised_minutes`, or `rider_id`. Missing `delivered_minutes` (`18,921` rows) occurs exclusively on `CANCELLED` (100%) and `REFUNDED` (100%).

#### C. Outliers (Delivered, Non-Test, Deduplicated In Memory: `316,981` Orders)
| Column | Min | p01 | p25 | p50 | p75 | p95 | p99 | Max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `gmv` | 53.51 | 177.44 | 376.34 | 511.17 | 694.10 | 1078.96 | 1472.09 | 4088.40 |
| `discount` | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 75.00 | 75.00 | 75.00 |
| `delivery_fee` | 0.00 | 0.00 | 15.00 | 15.00 | 15.00 | 15.00 | 25.00 | 25.00 |
| `promised_minutes` | 10.00 | 10.00 | 10.00 | 10.00 | 10.00 | 15.00 | 15.00 | 15.00 |
| `delivered_minutes` | 4.00 | 4.00 | 7.00 | 9.00 | 12.00 | 15.00 | 18.00 | 27.00 |

- **Domain checks:** `gmv > ₹2,000`: **430** orders (max `₹4,088.40`, all plausible large grocery baskets); `gmv > ₹5,000`: **0**; `gmv < ₹50`: **0** (min `₹53.51`); `delivered_minutes < 3` or `> 60`: **0** (range `4–27` min).

#### D. Experiment Integrity: Users in Both Groups & Fee Waivers vs Group
- **Users in both groups / duplicate assignments:** **`0`** users in both groups, **`0`** duplicate customer rows in `experiment_assignment.csv` (`42,000` unique customers: `21,098` `free_delivery` [50.23%] and `20,902` `control` [49.77%], all assigned `2026-09-28`, evenly split ~50/50 in every city).
- **Fee waivers vs experiment group (ZERO mismatches on delivered AND cancelled orders):** Control night orders with `delivery_fee == 0`: **`0`**; free-delivery night orders with `delivery_fee > 0`: **`0`**.

| Period | Time of Day | Experiment Group | Delivery Fee | Delivered Orders | Unique Customers |
| --- | --- | --- | --- | --- | --- |
| Pre-launch | Day | `control` | ₹15.0 (100%) | 71,362 | 17,927 |
| Pre-launch | Day | `free_delivery` | ₹15.0 (100%) | 71,893 | 18,317 |
| Since launch | Day | `control` | ₹15.0 (100%) | 71,512 | 18,087 |
| Since launch | Day | `free_delivery` | ₹15.0 (100%) | 72,871 | 18,265 |
| Since launch | Night | `control` | ₹25.0 (100%) | 13,589 | 4,426 |
| Since launch | Night | `free_delivery` | ₹0.0 (100%) | 15,754 | 4,542 |

**Assigned user participation (relevant to Q12 denominator):**

| Group | Assigned Users | Users >=1 Deliv Order (16w) | Users 0 Deliv Orders (16w) | Users >=1 Night Deliv (SL) | Users 0 Night Deliv (SL) |
| --- | --- | --- | --- | --- | --- |
| `control` | 20,902 | 20,026 | 876 | 4,426 | 16,476 |
| `free_delivery` | 21,098 | 20,308 | 790 | 4,542 | 16,556 |

## 5. Store-Night Operations & Zero-Order Store-Nights

- **Which stores operate at night:** Exactly **16 stores** (`night_enabled = True`: `SBEN00–03`, `SMUM00–03`, `SGUR00–03`, `SHYD00–03` — 4 per city). The remaining **12 stores** (`*04–*06`) have **0** delivered and **0** cancelled night orders across all 16 weeks.
- **From which date:** All 16 night-enabled stores begin taking delivered night orders on **`2026-09-28`** (earliest `00:00:28` IST, latest first-order store `00:22:47` IST) and operate every night through **`2026-11-22`** = **`56` calendar nights** (`16 × 56 = 896` enabled store-nights).
- **How many store-nights since launch had no orders:** **`0` out of `896`** enabled store-nights had zero delivered orders during `2026-09-28..2026-11-22`! Every enabled store had at least **`10` delivered night orders** on every single night (overall median = `31`, mean = `32.75`, max = `66`).
- **Calendar-end trap to avoid:** Raw `orders.csv` has `36` rows on **`2026-11-23`** (`00:00:21–05:03:47` IST), all 36 of which are `+6h`-lagged `REFUNDED` rows for `2026-11-22` evening orders (`0` delivered orders placed on `2026-11-23`). If `max_date` is mistakenly taken from raw all-status rows (`57` nights instead of `56`), `16` phantom zero-order store-nights (`₹36,800`) would be invented.

| City | Night Stores | Store-Nights (56d) | Active Store-Nights | Zero-Order Store-Nights | Night Deliv Orders | Orders/Store-Night (Min/Med/Mean/Max) | First Night Order (IST) | Last Night Order (IST) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bengaluru | 4 | 224 | 224 | 0 | 10,070 | 24 / 45.0 / 44.96 / 66 | `2026-09-28 00:01:09` | `2026-11-22 03:58:17` |
| Gurugram | 4 | 224 | 224 | 0 | 5,239 | 10 / 23.0 / 23.39 / 35 | `2026-09-28 00:02:22` | `2026-11-22 03:51:26` |
| Hyderabad | 4 | 224 | 224 | 0 | 5,061 | 12 / 22.5 / 22.59 / 34 | `2026-09-28 00:00:33` | `2026-11-22 03:57:28` |
| Mumbai | 4 | 224 | 224 | 0 | 8,973 | 21 / 40.0 / 40.06 / 61 | `2026-09-28 00:00:28` | `2026-11-22 03:55:36` |

<details><summary>Per-store night operations table (all 28 stores)</summary>

| Store | City | Night Enabled | Pre-Launch Night Deliv | Since-Launch Night Deliv | Active / 56 Nights | Zero-Order Nights | First Night Order (IST) | Last Night Order (IST) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `SBEN00` | Bengaluru | True | 0 | 2,517 | 56 / 56 | 0 | `2026-09-28 00:01:47` | `2026-11-22 03:41:31` |
| `SBEN01` | Bengaluru | True | 0 | 2,588 | 56 / 56 | 0 | `2026-09-28 00:01:09` | `2026-11-22 03:58:17` |
| `SBEN02` | Bengaluru | True | 0 | 2,494 | 56 / 56 | 0 | `2026-09-28 00:02:46` | `2026-11-22 03:54:20` |
| `SBEN03` | Bengaluru | True | 0 | 2,471 | 56 / 56 | 0 | `2026-09-28 00:02:52` | `2026-11-22 03:53:29` |
| `SBEN04` | Bengaluru | False | 0 | 0 | 0 / 56 | 56 | — | — |
| `SBEN05` | Bengaluru | False | 0 | 0 | 0 / 56 | 56 | — | — |
| `SBEN06` | Bengaluru | False | 0 | 0 | 0 / 56 | 56 | — | — |
| `SMUM00` | Mumbai | True | 0 | 2,169 | 56 / 56 | 0 | `2026-09-28 00:01:28` | `2026-11-22 03:53:33` |
| `SMUM01` | Mumbai | True | 0 | 2,248 | 56 / 56 | 0 | `2026-09-28 00:00:28` | `2026-11-22 03:44:00` |
| `SMUM02` | Mumbai | True | 0 | 2,311 | 56 / 56 | 0 | `2026-09-28 00:01:16` | `2026-11-22 03:55:36` |
| `SMUM03` | Mumbai | True | 0 | 2,245 | 56 / 56 | 0 | `2026-09-28 00:05:57` | `2026-11-22 03:53:44` |
| `SMUM04` | Mumbai | False | 0 | 0 | 0 / 56 | 56 | — | — |
| `SMUM05` | Mumbai | False | 0 | 0 | 0 / 56 | 56 | — | — |
| `SMUM06` | Mumbai | False | 0 | 0 | 0 / 56 | 56 | — | — |
| `SGUR00` | Gurugram | True | 0 | 1,269 | 56 / 56 | 0 | `2026-09-28 00:02:32` | `2026-11-22 02:47:13` |
| `SGUR01` | Gurugram | True | 0 | 1,340 | 56 / 56 | 0 | `2026-09-28 00:09:47` | `2026-11-22 03:44:39` |
| `SGUR02` | Gurugram | True | 0 | 1,308 | 56 / 56 | 0 | `2026-09-28 00:02:22` | `2026-11-22 03:31:21` |
| `SGUR03` | Gurugram | True | 0 | 1,322 | 56 / 56 | 0 | `2026-09-28 00:22:47` | `2026-11-22 03:51:26` |
| `SGUR04` | Gurugram | False | 0 | 0 | 0 / 56 | 56 | — | — |
| `SGUR05` | Gurugram | False | 0 | 0 | 0 / 56 | 56 | — | — |
| `SGUR06` | Gurugram | False | 0 | 0 | 0 / 56 | 56 | — | — |
| `SHYD00` | Hyderabad | True | 0 | 1,260 | 56 / 56 | 0 | `2026-09-28 00:00:33` | `2026-11-22 03:26:41` |
| `SHYD01` | Hyderabad | True | 0 | 1,263 | 56 / 56 | 0 | `2026-09-28 00:11:49` | `2026-11-22 03:57:28` |
| `SHYD02` | Hyderabad | True | 0 | 1,240 | 56 / 56 | 0 | `2026-09-28 00:03:32` | `2026-11-22 03:53:19` |
| `SHYD03` | Hyderabad | True | 0 | 1,298 | 56 / 56 | 0 | `2026-09-28 00:04:04` | `2026-11-22 03:55:19` |
| `SHYD04` | Hyderabad | False | 0 | 0 | 0 / 56 | 56 | — | — |
| `SHYD05` | Hyderabad | False | 0 | 0 | 0 / 56 | 56 | — | — |
| `SHYD06` | Hyderabad | False | 0 | 0 | 0 / 56 | 56 | — | — |

</details>

## 6. Revenue & Cost Definitions in `README.md`, `cost_sheet.json`, `cost_rider_by_hour.csv`, and `questions.md`

Per `AGENTS.md` Rule 5 (*never guess a business definition; show evidence and ask*), below is exactly what the source files state and what remains unclear:

| Component | What Raw Files State (Evidence) | Unclear / Needs Confirmation |
| --- | --- | --- |
| **Net Revenue** | `cost_sheet.json`: `gross_margin_on_goods = 0.22`; note: *"Net revenue = 22% of (GMV - discount) + delivery fee."* `questions.md` Q6 says *"net revenue after discounts"*. `README.md` gives no formula. | **(1) Refunds omitted from CM formula:** Neither `cost_sheet.json` nor Q6 states whether/how `REFUNDED` rows (`5,677` since-launch orders: `4,320` day, `1,357` night) deduct from Net Revenue or Contribution Margin. **(2) Discount funding:** `22% of (GMV - discount)` reduces Net Revenue by only 22% of the discount (vs 100% if Zippto funds the entire promo); confirm literal `cost_sheet.json` formula. |
| **Delivery Fee Revenue** | Included at 100% in `cost_sheet.json` (`+ delivery fee`). Observed values on delivered orders: `₹15.0` (100% of day), `₹25.0` (100% of night `control`), `₹0.0` (100% of night `free_delivery`). On all `REFUNDED` rows `delivery_fee = 0.0`. | Clear that `delivery_fee` is already net of free-delivery waivers (`₹0` vs `₹25`) and not reversed on refund rows. Confirm `+ delivery_fee` as-is (no separate waiver contra-revenue). |
| **Discounts** | `cost_sheet.json`: subtracted inside `22% of (GMV - discount)`. Data proves 100% of non-test delivered discounts follow `min(0.15 * GMV, 75.0)` tied strictly to `SAVE15` (day) and `NIGHT15` (night). `REFUNDED` rows have `discount = 0.0`. | Confirm `discount` enters only inside `0.22 * (GMV - discount)` per `cost_sheet.json` (not subtracted 100% after taking 22% of gross GMV), and confirm whether Q4 AOV is gross `GMV` (before discounts & refunds). |
| **Packaging Cost** | `cost_sheet.json`: `packaging_cost_per_order = 7.0` (`₹7.0` per order). | Confirm applies per **delivered** order only (`0` cost on `8,661` unique non-test `CANCELLED` orders; and on refunded delivered orders packaging was still physically consumed). |
| **Rider Cost** | `cost_rider_by_hour.csv`: `₹58.0` for hours `0–3`, `₹42.0` for hours `4–5` and `22–23`, `₹34.0` for hours `6–21`. | **(1)** Confirm lookup uses **IST order creation hour** (`EXTRACT(HOUR FROM created_at_ist)`), not delivery completion hour. **(2)** Confirm `CANCELLED` orders incur `₹0` rider cost (despite having `rider_id` populated) per Rule 4, while refunded delivered orders still incurred rider payout. |
| **Night Store Cost** | `cost_sheet.json`: `night_store_cost_per_store_per_night_inr = 2300.0`; note: *"applies to night-enabled stores for every night (00:00-04:00 IST) since launch, spread over that store-night's orders."* `questions.md` Q6 adds: *"including store-nights with no orders"*. | **(1) Calendar range:** Confirm 56 operating nights (`2026-09-28..2026-11-22`, `16 × 56 = 896` store-nights = `₹2,060,800`, with **0** zero-order store-nights), excluding `2026-11-23` (36 lagged refund rows only). **(2) Allocation math:** Because all 896 store-nights have ≥10 delivered orders, per-store-night spread (`2300 / n_store_night`) and city/overall pooled division give the **exact same** city & overall average per night order (`₹70.23/order` overall). Confirm building the explicit `16 × 56` store-night calendar spine in SQL so zero-order nights are always accounted for. |

## 7. Cleaning Row-Count Waterfall (Preview — In Memory Only)

| Stage | Rows | Delta / Notes |
| --- | --- | --- |
| Raw `orders.csv` | 340,249 | Baseline raw rows |
| After removing raw exact full-row duplicates only | 339,116 | -1,133 rows |
| After IST + city norm exact dedup (keeping `source_system`) | 338,094 | -2,155 rows total |
| After IST + city norm + ignore `source_system` (= `order_id` dedup) | 336,547 | -3,702 duplicate rows (all statuses incl. 17 test dups) |
| After removing `is_test = True` (`900` unique test orders) | 335,647 | -900 unique test orders (`316,981` DELIV, `10,005` REF, `8,661` CANC) |
| Cleaned `DELIVERED` orders (all 16 weeks) — Q1 scope | 316,981 | Excludes `8,661` CANCELLED and links `10,005` REFUNDED rows as attributes |
|   └─ Pre-launch `DELIVERED` (`< 2026-09-28 00:00:00 IST`) | 143,255 | 100% Day (`0` Night) |
|   └─ Since-launch `DELIVERED` (`>= 2026-09-28 00:00:00 IST`) | 173,726 | Day: `144,383` \| Night: `29,343` |

## 8. Decisions Required Before Phase 2 (Cleaning)

| Decision | Evidence (Code-Backed) | Recommendation | Effect on Row Counts / Scope |
| --- | --- | --- | --- |
| **D1. Duplicate removal rule & Q10 count** | `3,702` duplicate `order_id` pairs (`1,133` raw exact + `1,022` city-only + `1,547` cross-source UTC/IST with identical business fields); `17` are `is_test = True`. | **Deduplicate all raw rows on `order_id` after IST + city normalization (ignoring `source_system`, deterministically preferring `app`), before dropping test/cancelled rows.** Report **`3,702`** for Q10. | All-raw dedup: **-3,702** (`340,249 -> 336,547`). Drop test first: **-3,685** (`339,332 -> 335,647`). Delivered non-test only: **-3,461**. All three yield the exact same **`316,981`** cleaned delivered orders. |
| **D2. Test order removal** | `917` raw rows (`900` unique `order_id`s) have `is_test = True`, `T`-prefix, `C_TEST_QA`, `gmv = 1.0`, and cause 100% of `discount > gmv` (`171` rows). 0 implicit test rows. | **Exclude all `is_test = True` rows** from cleaned tables and all business KPIs. | **-900** unique orders (`-870` DELIVERED, `-30` CANCELLED) after dedup; or **-917** raw rows before dedup. |
| **D3. City name normalization** | `102,359` raw rows (`30.08%`) use 9 non-canonical spellings/casing/trailing spaces; normalizing yields 0 mismatches with `stores`/`riders`/`customers`. | **Map all 13 raw strings to the 4 canonical spellings** (`Bengaluru`, `Gurugram`, `Hyderabad`, `Mumbai`) and assert 100% agreement with `stores.city`. | **0 rows dropped**; `102,359` raw rows (`95,247` cleaned delivered orders) standardized. |
| **D4. UTC -> IST conversion & Q11 count** | `102,224` raw rows (`source_system = 'legacy_pos'`, 100% trailing `Z`) are UTC; `238,025` (`app`) are IST. Adding `+05:30` aligns the 04:00–05:59 closure window. | **Convert all `legacy_pos` / `Z` timestamps to IST (`+05:30`).** Report **`102,224`** raw rows for Q11. | **0 rows dropped**; shifts `10,206` raw rows into night, `7,504` out of night, and `201` across the launch boundary. |
| **D5. Refund linkage (`-R`) & timestamp attribution** | 100% of `10,005` unique `REFUNDED` rows end in `-R`, link 1-to-1 to `DELIVERED` orders when `-R` is stripped, and are stamped **exactly +6.0h later** (shifting 100% of night refunds into day and 2,946 day refunds into night). | **Strip `-R` to join refunds to parent `DELIVERED` orders and attribute every refund to the original order's `created_at_ist` (day/night & pre/since launch).** | Since-launch attributed refunds: **`5,677`** (`4,320` day, `1,357` night) vs refund-timestamp attribution **`5,710`** (`4,225` day, `1,485` night — which misclassifies all `1,357` night refunds and `1,485` evening day refunds!). |
| **D6. Cleaned table grain (`DELIVERED` vs `CANCELLED` & `REFUNDED`)** | After dedup & test removal: `316,981` `DELIVERED`, `10,005` `REFUNDED` (all linked to delivered), `8,661` `CANCELLED`. | **Primary fact table (`orders_delivered.parquet`): `316,981` unique non-test `DELIVERED` orders** with linked `refund_gmv` and `is_refunded` columns attached; optionally save `orders_all_cleaned.parquet` (`335,647` rows) for audit. | Primary delivered table = **`316,981`** rows (`173,726` since launch: `29,343` night, `144,383` day). Excludes `8,661` cancelled rows from KPIs. |
| **D7. Outliers (`gmv` up to ₹4,088, `delivered_minutes` 4–27)** | 0 impossible values on non-test delivered orders; `430` orders have `gmv > ₹2,000` (max `₹4,088.40`); 0 missing `delivered_minutes`. | **Keep all `316,981` delivered orders without winsorizing or dropping outliers.** | **0 rows dropped** (dropping `gmv > ₹2,000` would remove `430` legitimate baskets). |
| **D8. On-time % boundary (Q5)** | `questions.md`: *"delivered within the promised minutes"*. Boundary ties (`delivered_minutes == promised_minutes`) occur on `15,823` since-launch day and `2,539` night orders. | **Use inclusive `delivered_minutes <= promised_minutes`** (standard SLA definition). | 0 rows dropped; inclusive `<=` counts **`+15,823`** day orders (`10.96%` of day) and **`+2,539`** night orders (`8.65%` of night) as on-time compared to strict `<`. |
| **D9. Refunds in Contribution Margin (Q6 & Q7) — NEEDS EXPLICIT CHOICE** | `cost_sheet.json` gives `Net revenue = 22%*(GMV - discount) + delivery_fee` with no refund term; `5,677` since-launch delivered orders (`4,320` day, `1,357` night) have linked partial/full refunds. | **Please choose one:** **(A)** Literal `cost_sheet.json` (exclude refunds from CM; treat refunds separately in Q2 & Q9), **(B)** Subtract **100% of `refund_gmv`** from CM (full cash loss on unresellable perishable grocery refunds — standard quick-commerce P&L), or **(C)** Apply 22% margin to `(GMV - refund_gmv - discount)` (assumes 78% COGS recovery). *Recommendation: confirm **(A)** vs **(B)** (or **(C)**) explicitly so our Q6/Q7 matches your intended P&L definition; we can also show sensitivity across options in the report.* | 0 rows dropped; affects unit economics on **`5,677`** since-launch delivered orders (`4,320` day + `1,357` night). |
| **D10. Cost mechanics (discounts, cancelled orders, rider hour, store-nights)** | `cost_sheet.json` uses `0.22*(GMV - discount) + delivery_fee - rider_cost - 7 - night_store_cost`; `16` night-enabled stores × `56` nights (`2026-09-28..2026-11-22`) = `896` store-nights (`0` zero-order); `2026-11-23` has only `36` lagged refunds. | **Confirm:** (1) literal `0.22*(GMV - discount) + delivery_fee`, (2) `₹0` rider/packaging cost on `CANCELLED` orders, (3) rider cost joined on **IST `created_at` hour**, (4) night store cost across **56 nights (`2026-09-28..2026-11-22`, 896 store-nights = `₹2,060,800`)** via explicit `16 × 56` calendar spine (excluding `2026-11-23`). | 0 rows dropped; excluding `2026-11-23` avoids `16` phantom zero-order store-nights (`₹36,800`). |
| **D11. Q4 AOV & Q12 Experiment denominator** | Q4 asks for *"average order value (GMV)"*; Q12 asks for *"night orders per assigned user"* (`21,098` `free_delivery`, `20,902` `control`, including `1,666` users with 0 delivered orders in 16w). | **Confirm:** Q4 uses **gross `GMV`** on delivered orders (before discount & refund); Q12 divides night delivered orders since launch by **all assigned users (`21,098` and `20,902`)** (ITT — Intention-to-Treat). | 0 rows dropped; Q12 denominator = `42,000` assigned users (vs `8,968` users with ≥1 night order). |

