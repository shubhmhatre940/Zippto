# Phase 3 — Answers to the 12 Business Questions (Zippto Night Owl)

> Generated strictly from DuckDB SQL (`sql/questions/q01..q12`) via `src/answer_questions.py` -> `outputs/answers_12_questions.json` -> `src/render_answers.py`. Q1–Q9 and Q12 run exclusively on `data/processed/` (including `data/processed/cost_sheet.json`); Q10 and Q11 run directly on `data/raw/orders.csv` when present (with `outputs/cleaning_audit.json` fallback only when `data/raw/` is absent).

## 1. Executive Answer Table (All 12 Questions — Verbatim from `data/raw/questions.md`)

| # | Question (Verbatim from `data/raw/questions.md`) | Headline Answer | Query File | Key Notes / Flags |
| --- | --- | --- | --- | --- |
| **Q1** | How many **delivered orders** are there after cleaning (all 16 weeks)? | **316,981 delivered orders** | `sql/questions/q01_delivered_orders.sql` | IST range 2026-08-03 06:00:31 to 2026-11-22 23:59:33 (excludes 3,702 duplicates, 900 unique test orders, 8,661 cancelled; attaches 10,005 refunds). |
| **Q2** | What is the **net GMV** (GMV minus refunds) by city since launch? Rank the cities. | **#1 Bengaluru: ₹32,123,771.74 (33.77%); #2 Mumbai: ₹29,164,027.49 (30.66%); #3 Gurugram: ₹17,017,372.66 (17.89%); #4 Hyderabad: ₹16,815,852.52 (17.68%)** | `sql/questions/q02_net_gmv_by_city.sql` | Uses GMV minus linked refunds attributed to original order IST timestamp (D5); Gurugram leads Hyderabad by only ₹201,520.14. |
| **Q3** | What **share of orders** since launch are night orders (%)? | **16.89% (29,343 / 173,726)** | `sql/questions/q03_night_order_share.sql` | Night = 00:00:00–03:59:59 IST on cleaned delivered orders >= 2026-09-28 00:00:00 IST. |
| **Q4** | What is the **average order value** (GMV) of night orders and of day orders since launch? | **Night: ₹475.08 \| Day: ₹575.30** | `sql/questions/q04_aov_night_vs_day.sql` | FLAG: Night baskets are ₹100.22 (-17.42%) smaller than Day (median Night ₹429.37 vs Day ₹519.79). Headline uses gross GMV (D11). |
| **Q5** | What is the **on-time %** (delivered within the promised minutes) for night and for day orders since launch? | **Night: 80.31% \| Day: 66.58%** | `sql/questions/q05_ontime_night_vs_day.sql` | SURPRISE / DUAL READING: Night on-time % is higher ONLY because Night SLA is 15 min vs Day 10 min. Night is actually 3.39 min slower (12.51m vs 9.12m); within 10m: Night 28.35% vs Day 66.58%; within 15m: Night 80.31% vs Day 96.79%. |
| **Q6** | What is the **contribution margin per order** for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)? | **Night: -₹21.52/order \| Day: +₹97.17/order (D9 Option A headline)** | `sql/questions/q06_cm_per_order.sql` | Conclusion UNCHANGED across A/B/C: Night loses money under all 3 (-₹631,513.43 to -₹1,010,511.71 total). Includes all 896 enabled store-nights (0 zero-order). |
| **Q7** | Which **city** has the most negative contribution margin per night order? | **Hyderabad (-₹52.14/night order, D9 Option A)** | `sql/questions/q07_worst_city_night_cm.sql` | Worst city UNCHANGED across A/B/C (all 4 cities lose money at night). TWO FLAGS: (1) Under Option B, Hyderabad and Gurugram are only ₹0.11/order apart; (2) by TOTAL night rupee loss (not per order), Gurugram is slightly worse (-₹265,379.95 vs Hyderabad -₹263,896.17). |
| **Q8** | What is the **night repeat rate**: of customers with at least one night order since launch, what % placed 2 or more? | **85.72% (7,687 / 8,968 night customers)** | `sql/questions/q08_night_repeat_rate.sql` | SURPRISE: Very strong repeat (85.72%, avg 3.27 night orders/buyer) even in paid control (83.26%), showing sticky core demand among the ~21% who adopt night delivery. |
| **Q9** | What is the **refund rate** (refunded GMV as % of GMV) for night and for day orders since launch? | **Night: 2.72% \| Day: 1.81% (refunded GMV / gross GMV)** | `sql/questions/q09_refund_rate.sql` | FLAG: Night refund rate is 1.50x Day. Using refund-row +6h timestamp instead of parent order timestamp (D5) would erroneously distort Night to 3.71% and Day to 1.66%. |
| **Q10** | How many **duplicate order rows** did you remove? | **3,702 duplicate order rows (all raw rows on order_id before removing test orders)** | `sql/questions/q10_duplicates_raw.sql` *(fallback: `sql/questions/q10_duplicates_audit.sql`)* | Alternatives: 3,685 (drop test first), 3,461 (non-test DELIVERED only). Breakdown: 3,477 DELIVERED, 123 REFUNDED, 102 CANCELLED (incl. 17 test dups). Raw exact = 1,133; IST+city = 2,155; ignoring source_system = 3,702. |
| **Q11** | How many **raw rows** have timestamps stamped in UTC? | **102,224 raw rows (30.04% of 340,249 raw rows)** | `sql/questions/q11_utc_rows_raw.sql` *(fallback: `sql/questions/q11_utc_rows_audit.sql`)* | Counted on raw rows (including duplicates and test rows) per question wording. |
| **Q12** | Experiment: how many **night orders per assigned user** did the free-delivery group and the control group place since launch, and what is the % lift? | **free_delivery: 0.7467 \| control: 0.6501 \| Lift: +14.85% (+0.0966/user)** | `sql/questions/q12_experiment_lift.sql` | TWO SURPRISES: (1) Conversion to >=1 night order did NOT move significantly (21.53% vs 21.18%, p=0.377) — lift comes from +12.97% order frequency among active night buyers (3.47 vs 3.07); (2) Headline free-delivery policy effect (margin BEFORE fixed store cost, all 42,000 users): -₹12.48/assigned user (95% CI [-₹14.16, -₹10.80], p=5.50e-48). Allocation-dependent view after spreading fixed store cost: -₹19.17/user (95% CI [-₹20.50, -₹17.84]) — overstates impact by -₹6.69/user because per-order allocation mechanically assigns a larger slice of unchanged fixed store cost to the higher-volume treatment arm. |

## 2. D9 Refund-in-Margin Sensitivity Check (Q6, Q7 & Unit Economics)

- **Does the overall Night Owl profitability conclusion change across Options A, B, and C?** **NO.** Late-night orders lose money under all three refund treatments: **Option A (Headline):** `-₹21.52/order` (`-₹631,513.43`), **Option B (100% refund loss):** `-₹34.44/order` (`-₹1,010,511.71`), **Option C (22% margin on net GMV):** `-₹24.36/order` (`-₹714,893.05`). Day orders remain strongly profitable under all three (`+₹97.17` / `+₹86.76` / `+₹94.88`).
- **Does the worst city change across Options A, B, and C?** **NO.** **`Hyderabad`** has the most negative contribution margin per night order under all three options, the full city ranking (`Hyderabad < Gurugram < Mumbai < Bengaluru`) is identical across A, B, and C, and **0 of 4 cities are profitable at night** under any option. *(Flag: under Option B, Hyderabad `-₹63.64` and Gurugram `-₹63.53` narrow to a `₹0.11/order` gap; and by total rupee loss rather than per-order CM, `Gurugram` is slightly worse than `Hyderabad` under all three options.)*

### 2.1 Per-Order Unit Economics Bridge (Since Launch: Night vs Day — Q6)

| Line Item | Night (00:00–03:59 IST) | Day (06:00–23:59 IST) |
| --- | --- | --- |
| Delivered Orders | 29,343 | 144,383 |
| Store-Nights Included (Zero-Order) | 896 (0 zero-order) | 0 |
| Gross GMV / Order | ₹475.08 | ₹575.30 |
| Discount / Order | -₹10.84 | -₹11.73 |
| Goods Margin (22% of GMV − Discount) | ₹102.13 | ₹123.99 |
| Delivery Fee Revenue / Order | ₹11.58 | ₹15.00 |
| **Net Revenue / Order** | **₹113.71** | **₹138.99** |
| Rider Cost / Order | -₹58.00 | -₹34.81 |
| Packaging Cost / Order | -₹7.00 | -₹7.00 |
| Night Store Fixed Cost / Order | -₹70.23 | ₹0.00 |
| **Contribution Margin / Order — Headline (Option A)** | **-₹21.52** | **+₹97.17** |
| Total Contribution Margin — Headline (Option A) | -₹631,513.43 | +₹14,030,313.76 |
| Refunded GMV / Order (for B & C) | ₹12.92 | ₹10.42 |
| Contribution Margin / Order — Sensitivity B (−100% Refund) | -₹34.44 | +₹86.76 |
| Total Contribution Margin — Sensitivity B | -₹1,010,511.71 | +₹12,526,531.01 |
| Contribution Margin / Order — Sensitivity C (22% × Net GMV) | -₹24.36 | +₹94.88 |
| Total Contribution Margin — Sensitivity C | -₹714,893.05 | +₹13,699,481.55 |

### 2.2 Night Contribution Margin by City — Options A, B, and C (Q7)

| Rank (Worst) | City | Night Orders | Orders / Store-Night | AOV | Net Rev / Ord | Store Cost / Ord | CM / Ord (Opt A) | Total CM (Opt A) | CM / Ord (Opt B) | CM / Ord (Opt C) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Hyderabad | 5,061 | 22.59 | ₹478.21 | ₹114.65 | ₹101.80 | **-₹52.14** | -₹263,896.17 | -₹63.64 | -₹54.67 |
| 2 | Gurugram | 5,239 | 23.39 | ₹471.39 | ₹112.68 | ₹98.34 | **-₹50.65** | -₹265,379.95 | -₹63.53 | -₹53.49 |
| 3 | Mumbai | 8,973 | 40.06 | ₹472.94 | ₹113.01 | ₹57.42 | **-₹9.41** | -₹84,421.58 | -₹22.73 | -₹12.34 |
| 4 | Bengaluru | 10,070 | 44.96 | ₹477.32 | ₹114.39 | ₹51.16 | **-₹1.77** | -₹17,815.72 | -₹15.06 | -₹4.69 |

## 3. Detailed Answers, Dual-Reading Flags & Exact SQL Queries (Q1–Q12)

### Q1. How many **delivered orders** are there after cleaning (all 16 weeks)?

- **Headline Answer:** 316,981 delivered orders
- **Sensitivities / Alternatives:** Pre-launch: 143,255; Since launch: 173,726
- **Notes & Flags:** IST range 2026-08-03 06:00:31 to 2026-11-22 23:59:33 (excludes 3,702 duplicates, 900 unique test orders, 8,661 cancelled; attaches 10,005 refunds).

| delivered_orders_all_16_weeks | pre_launch_delivered_orders | since_launch_delivered_orders | min_created_at_ist | max_created_at_ist |
| --- | --- | --- | --- | --- |
| 316981 | 143255 | 173726 | 2026-08-03 06:00:31 | 2026-11-22 23:59:33 |

**Main Query (`sql/questions/q01_delivered_orders.sql`):**
```sql
-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
-- Source: data/processed/orders_delivered.parquet (no data/raw dependency)

SELECT
    COUNT(*) AS delivered_orders_all_16_weeks,
    COUNT(*) FILTER (WHERE NOT is_since_launch) AS pre_launch_delivered_orders,
    COUNT(*) FILTER (WHERE is_since_launch) AS since_launch_delivered_orders,
    MIN(created_at_ist) AS min_created_at_ist,
    MAX(created_at_ist) AS max_created_at_ist
FROM read_parquet('data/processed/orders_delivered.parquet');
```

### Q2. What is the **net GMV** (GMV minus refunds) by city since launch? Rank the cities.

- **Headline Answer:** #1 Bengaluru: ₹32,123,771.74 (33.77%); #2 Mumbai: ₹29,164,027.49 (30.66%); #3 Gurugram: ₹17,017,372.66 (17.89%); #4 Hyderabad: ₹16,815,852.52 (17.68%)
- **Sensitivities / Alternatives:** Total since-launch Net GMV: ₹95,121,024.41. Ranking unchanged if discounts are also deducted.
- **Notes & Flags:** Uses GMV minus linked refunds attributed to original order IST timestamp (D5); Gurugram leads Hyderabad by only ₹201,520.14.

| city_rank | city | delivered_orders | gross_gmv_inr | refunded_gmv_inr | net_gmv_inr | share_of_net_gmv_pct |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Bengaluru | 58749 | 32768928.7 | 645156.96 | 32123771.74 | 33.77 |
| 2 | Mumbai | 53326 | 29750190.0 | 586162.51 | 29164027.49 | 30.66 |
| 3 | Gurugram | 31009 | 17351666.92 | 334294.26 | 17017372.66 | 17.89 |
| 4 | Hyderabad | 30642 | 17133019.82 | 317167.3 | 16815852.52 | 17.68 |

**Main Query (`sql/questions/q02_net_gmv_by_city.sql`):**
```sql
-- Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
-- Source: data/processed/orders_delivered.parquet (refunds linked via -R and attributed to original order IST timestamp, D5)

SELECT
    ROW_NUMBER() OVER (ORDER BY SUM(gmv) - SUM(refund_gmv_abs) DESC) AS city_rank,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_gmv_abs), 2) AS refunded_gmv_inr,
    ROUND(SUM(gmv) - SUM(refund_gmv_abs), 2) AS net_gmv_inr,
    ROUND(100.0 * (SUM(gmv) - SUM(refund_gmv_abs)) / SUM(SUM(gmv) - SUM(refund_gmv_abs)) OVER (), 2) AS share_of_net_gmv_pct
FROM read_parquet('data/processed/orders_delivered.parquet')
WHERE is_since_launch
GROUP BY city
ORDER BY net_gmv_inr DESC;
```

### Q3. What **share of orders** since launch are night orders (%)?

- **Headline Answer:** 16.89% (29,343 / 173,726)
- **Sensitivities / Alternatives:** Exact 4-dp: 16.8904%; Day share: 83.11% (144,383 orders).
- **Notes & Flags:** Night = 00:00:00–03:59:59 IST on cleaned delivered orders >= 2026-09-28 00:00:00 IST.

| night_orders | day_orders | total_orders_since_launch | night_order_share_pct |
| --- | --- | --- | --- |
| 29343 | 144383 | 173726 | 16.8904 |

**Main Query (`sql/questions/q03_night_order_share.sql`):**
```sql
-- Q3: What share of orders since launch are night orders (%)?
-- Night = 00:00:00 to 03:59:59 IST; Since launch >= 2026-09-28 00:00:00 IST.

SELECT
    COUNT(*) FILTER (WHERE is_night) AS night_orders,
    COUNT(*) FILTER (WHERE NOT is_night) AS day_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*), 4) AS night_order_share_pct
FROM read_parquet('data/processed/orders_delivered.parquet')
WHERE is_since_launch;
```

### Q4. What is the **average order value** (GMV) of night orders and of day orders since launch?

- **Headline Answer:** Night: ₹475.08 | Day: ₹575.30
- **Sensitivities / Alternatives:** Net of refunds: Night ₹462.16, Day ₹564.89; Net of discounts: Night ₹464.24, Day ₹563.57.
- **Notes & Flags:** FLAG: Night baskets are ₹100.22 (-17.42%) smaller than Day (median Night ₹429.37 vs Day ₹519.79). Headline uses gross GMV (D11).

| daypart | orders | aov_gross_gmv_inr | median_gmv_inr | aov_net_of_refunds_inr | aov_net_of_discounts_inr |
| --- | --- | --- | --- | --- | --- |
| Night | 29343 | 475.08 | 429.37 | 462.16 | 464.24 |
| Day | 144383 | 575.3 | 519.79 | 564.89 | 563.57 |

**Main Query (`sql/questions/q04_aov_night_vs_day.sql`):**
```sql
-- Q4: What is the average order value (GMV) of night orders and of day orders since launch?
-- D11: Headline AOV uses gross GMV on delivered orders (before discounts and refunds).
-- Also reports net-of-refund AOV and net-of-discount AOV for transparency.

SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_gross_gmv_inr,
    ROUND(MEDIAN(gmv), 2) AS median_gmv_inr,
    ROUND(AVG(net_gmv), 2) AS aov_net_of_refunds_inr,
    ROUND(AVG(gmv - discount), 2) AS aov_net_of_discounts_inr
FROM read_parquet('data/processed/orders_delivered.parquet')
WHERE is_since_launch
GROUP BY is_night
ORDER BY is_night DESC;
```

### Q5. What is the **on-time %** (delivered within the promised minutes) for night and for day orders since launch?

- **Headline Answer:** Night: 80.31% | Day: 66.58%
- **Sensitivities / Alternatives:** Strict `<` SLA: Night 71.66% (2,539 ties at 15m), Day 55.62% (15,823 ties at 10m).
- **Notes & Flags:** SURPRISE / DUAL READING: Night on-time % is higher ONLY because Night SLA is 15 min vs Day 10 min. Night is actually 3.39 min slower (12.51m vs 9.12m); within 10m: Night 28.35% vs Day 66.58%; within 15m: Night 80.31% vs Day 96.79%.

| daypart | orders | promised_minutes | avg_delivered_minutes | median_delivered_minutes | on_time_orders_inclusive | on_time_pct | boundary_tie_orders | strict_lt_on_time_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Night | 29343 | 15 | 12.51 | 13.0 | 23566 | 80.31 | 2539 | 71.66 |
| Day | 144383 | 10 | 9.12 | 9.0 | 96136 | 66.58 | 15823 | 55.62 |

**Main Query (`sql/questions/q05_ontime_night_vs_day.sql`):**
```sql
-- Q5: What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?
-- D8: Inclusive SLA (delivered_minutes <= promised_minutes); also shows strict < and avg minutes for context.

SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) AS orders,
    MIN(promised_minutes) AS promised_minutes,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_minutes,
    ROUND(MEDIAN(delivered_minutes), 2) AS median_delivered_minutes,
    COUNT(*) FILTER (WHERE delivered_minutes <= promised_minutes) AS on_time_orders_inclusive,
    ROUND(100.0 * COUNT(*) FILTER (WHERE delivered_minutes <= promised_minutes) / COUNT(*), 2) AS on_time_pct,
    COUNT(*) FILTER (WHERE delivered_minutes = promised_minutes) AS boundary_tie_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE delivered_minutes < promised_minutes) / COUNT(*), 2) AS strict_lt_on_time_pct
FROM read_parquet('data/processed/orders_delivered.parquet')
WHERE is_since_launch
GROUP BY is_night
ORDER BY is_night DESC;
```

### Q6. What is the **contribution margin per order** for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)?

- **Headline Answer:** Night: -₹21.52/order | Day: +₹97.17/order (D9 Option A headline)
- **Sensitivities / Alternatives:** Option B (full refund): Night -₹34.44, Day +₹86.76; Option C (22% margin on net GMV): Night -₹24.36, Day +₹94.88.
- **Notes & Flags:** Conclusion UNCHANGED across A/B/C: Night loses money under all 3 (-₹631,513.43 to -₹1,010,511.71 total). Includes all 896 enabled store-nights (0 zero-order).

| daypart | orders | store_nights_included | zero_order_store_nights | gmv_per_order | discount_per_order | goods_margin_per_order | delivery_fee_per_order | net_revenue_per_order | rider_cost_per_order | packaging_cost_per_order | night_store_cost_per_order | refund_gmv_per_order | cm_per_order_headline_opt_a | total_cm_headline_opt_a | cm_per_order_sens_b | total_cm_sens_b | cm_per_order_sens_c | total_cm_sens_c |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Night | 29343 | 896 | 0 | 475.08 | 10.84 | 102.13 | 11.58 | 113.71 | 58.0 | 7.0 | 70.23 | 12.92 | -21.52 | -631513.43 | -34.44 | -1010511.71 | -24.36 | -714893.05 |
| Day | 144383 | 0 | 0 | 575.3 | 11.73 | 123.99 | 15.0 | 138.99 | 34.81 | 7.0 | 0.0 | 10.42 | 97.17 | 14030313.76 | 86.76 | 12526531.01 | 94.88 | 13699481.55 |

**Main Query (`sql/questions/q06_cm_per_order.sql`):**
```sql
-- Q6: What is the contribution margin per order for night and for day orders since launch
-- (net revenue after discounts, minus rider cost, packaging and night store cost,
-- including store-nights with no orders)?
-- Reads cost parameters dynamically from data/processed/cost_sheet.json and joins the full
-- data/processed/store_nights.parquet spine (896 store-nights across 16 night-enabled stores x 56 nights).
-- D9: Option A = headline (literal cost_sheet.json, excludes refunds);
--     Option B = sensitivity (subtract 100% of refund_gmv_abs);
--     Option C = sensitivity (apply gross margin rate to GMV - refund_gmv_abs - discount).

WITH cost_params AS (
    SELECT
        CAST(gross_margin_on_goods AS DOUBLE) AS gm_rate,
        CAST(packaging_cost_per_order AS DOUBLE) AS pkg_cost
    FROM read_json_auto('data/processed/cost_sheet.json')
),
store_night_total AS (
    SELECT
        COUNT(*) AS store_nights_count,
        COUNT(*) FILTER (WHERE is_zero_order_night) AS zero_order_store_nights,
        SUM(fixed_night_store_cost) AS total_night_store_cost
    FROM read_parquet('data/processed/store_nights.parquet')
),
order_agg AS (
    SELECT
        o.is_night,
        COUNT(*) AS orders,
        SUM(o.gmv) AS gross_gmv,
        SUM(o.discount) AS total_discount,
        SUM(o.delivery_fee) AS total_delivery_fee,
        SUM(o.refund_gmv_abs) AS total_refund_gmv,
        SUM(cp.gm_rate * (o.gmv - o.discount)) AS goods_margin_after_disc,
        SUM(cp.gm_rate * (o.gmv - o.discount) + o.delivery_fee) AS total_net_revenue,
        SUM(rc.rider_cost_per_order) AS total_rider_cost,
        SUM(cp.pkg_cost) AS total_packaging_cost,
        SUM(cp.gm_rate * (o.gmv - o.refund_gmv_abs - o.discount) + o.delivery_fee) AS total_net_revenue_opt_c
    FROM read_parquet('data/processed/orders_delivered.parquet') o
    JOIN read_parquet('data/processed/cost_rider_by_hour.parquet') rc
        ON o.order_hour_ist = rc.hour
    CROSS JOIN cost_params cp
    WHERE o.is_since_launch
    GROUP BY o.is_night
)
SELECT
    CASE WHEN a.is_night THEN 'Night' ELSE 'Day' END AS daypart,
    a.orders,
    CASE WHEN a.is_night THEN sn.store_nights_count ELSE 0 END AS store_nights_included,
    CASE WHEN a.is_night THEN sn.zero_order_store_nights ELSE 0 END AS zero_order_store_nights,
    ROUND(a.gross_gmv / a.orders, 2) AS gmv_per_order,
    ROUND(a.total_discount / a.orders, 2) AS discount_per_order,
    ROUND(a.goods_margin_after_disc / a.orders, 2) AS goods_margin_per_order,
    ROUND(a.total_delivery_fee / a.orders, 2) AS delivery_fee_per_order,
    ROUND(a.total_net_revenue / a.orders, 2) AS net_revenue_per_order,
    ROUND(a.total_rider_cost / a.orders, 2) AS rider_cost_per_order,
    ROUND(a.total_packaging_cost / a.orders, 2) AS packaging_cost_per_order,
    ROUND((CASE WHEN a.is_night THEN sn.total_night_store_cost ELSE 0.0 END) / a.orders, 2) AS night_store_cost_per_order,
    ROUND(a.total_refund_gmv / a.orders, 2) AS refund_gmv_per_order,
    -- D9 Option A (Headline)
    ROUND((a.total_net_revenue - a.total_rider_cost - a.total_packaging_cost - CASE WHEN a.is_night THEN sn.total_night_store_cost ELSE 0.0 END) / a.orders, 2) AS cm_per_order_headline_opt_a,
    ROUND(a.total_net_revenue - a.total_rider_cost - a.total_packaging_cost - CASE WHEN a.is_night THEN sn.total_night_store_cost ELSE 0.0 END, 2) AS total_cm_headline_opt_a,
    -- D9 Option B (Sensitivity: subtract 100% of refunded GMV)
    ROUND((a.total_net_revenue - a.total_refund_gmv - a.total_rider_cost - a.total_packaging_cost - CASE WHEN a.is_night THEN sn.total_night_store_cost ELSE 0.0 END) / a.orders, 2) AS cm_per_order_sens_b,
    ROUND(a.total_net_revenue - a.total_refund_gmv - a.total_rider_cost - a.total_packaging_cost - CASE WHEN a.is_night THEN sn.total_night_store_cost ELSE 0.0 END, 2) AS total_cm_sens_b,
    -- D9 Option C (Sensitivity: 22% margin on GMV - refund - discount)
    ROUND((a.total_net_revenue_opt_c - a.total_rider_cost - a.total_packaging_cost - CASE WHEN a.is_night THEN sn.total_night_store_cost ELSE 0.0 END) / a.orders, 2) AS cm_per_order_sens_c,
    ROUND(a.total_net_revenue_opt_c - a.total_rider_cost - a.total_packaging_cost - CASE WHEN a.is_night THEN sn.total_night_store_cost ELSE 0.0 END, 2) AS total_cm_sens_c
FROM order_agg a
CROSS JOIN store_night_total sn
ORDER BY a.is_night DESC;
```

### Q7. Which **city** has the most negative contribution margin per night order?

- **Headline Answer:** Hyderabad (-₹52.14/night order, D9 Option A)
- **Sensitivities / Alternatives:** Option B: Hyderabad (-₹63.64 vs Gurugram -₹63.53); Option C: Hyderabad (-₹54.67 vs Gurugram -₹53.49).
- **Notes & Flags:** Worst city UNCHANGED across A/B/C (all 4 cities lose money at night). TWO FLAGS: (1) Under Option B, Hyderabad and Gurugram are only ₹0.11/order apart; (2) by TOTAL night rupee loss (not per order), Gurugram is slightly worse (-₹265,379.95 vs Hyderabad -₹263,896.17).

| worst_rank_opt_a | city | night_orders | store_nights_count | avg_orders_per_store_night | aov_inr | net_revenue_per_order | rider_cost_per_order | packaging_cost_per_order | night_store_cost_per_order | refund_gmv_per_order | cm_per_order_headline_opt_a | total_cm_headline_opt_a | cm_per_order_sens_b | total_cm_sens_b | cm_per_order_sens_c | total_cm_sens_c |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Hyderabad | 5061 | 224 | 22.59 | 478.21 | 114.65 | 58.0 | 7.0 | 101.8 | 11.5 | -52.14 | -263896.17 | -63.64 | -322097.27 | -54.67 | -276700.42 |
| 2 | Gurugram | 5239 | 224 | 23.39 | 471.39 | 112.68 | 58.0 | 7.0 | 98.34 | 12.88 | -50.65 | -265379.95 | -63.53 | -332843.36 | -53.49 | -280221.9 |
| 3 | Mumbai | 8973 | 224 | 40.06 | 472.94 | 113.01 | 58.0 | 7.0 | 57.42 | 13.32 | -9.41 | -84421.58 | -22.73 | -203950.19 | -12.34 | -110717.87 |
| 4 | Bengaluru | 10070 | 224 | 44.96 | 477.32 | 114.39 | 58.0 | 7.0 | 51.16 | 13.29 | -1.77 | -17815.72 | -15.06 | -151620.88 | -4.69 | -47252.86 |

**Main Query (`sql/questions/q07_worst_city_night_cm.sql`):**
```sql
-- Q7: Which city has the most negative contribution margin per night order?
-- Reads cost parameters dynamically from data/processed/cost_sheet.json and joins the full
-- data/processed/store_nights.parquet spine by city (including any zero-order store-nights).
-- D9: Reports Option A (headline), Option B (full refund loss), and Option C (margin-adjusted refund).

WITH cost_params AS (
    SELECT
        CAST(gross_margin_on_goods AS DOUBLE) AS gm_rate,
        CAST(packaging_cost_per_order AS DOUBLE) AS pkg_cost
    FROM read_json_auto('data/processed/cost_sheet.json')
),
city_store_nights AS (
    SELECT
        city,
        COUNT(*) AS store_nights_count,
        COUNT(*) FILTER (WHERE is_zero_order_night) AS zero_order_store_nights,
        SUM(fixed_night_store_cost) AS total_night_store_cost
    FROM read_parquet('data/processed/store_nights.parquet')
    GROUP BY city
),
city_orders AS (
    SELECT
        o.city,
        COUNT(*) AS night_orders,
        SUM(o.gmv) AS gross_gmv,
        SUM(o.discount) AS total_discount,
        SUM(o.delivery_fee) AS total_delivery_fee,
        SUM(o.refund_gmv_abs) AS total_refund_gmv,
        SUM(cp.gm_rate * (o.gmv - o.discount) + o.delivery_fee) AS total_net_revenue,
        SUM(cp.gm_rate * (o.gmv - o.refund_gmv_abs - o.discount) + o.delivery_fee) AS total_net_revenue_opt_c,
        SUM(rc.rider_cost_per_order) AS total_rider_cost,
        SUM(cp.pkg_cost) AS total_packaging_cost
    FROM read_parquet('data/processed/orders_delivered.parquet') o
    JOIN read_parquet('data/processed/cost_rider_by_hour.parquet') rc
        ON o.order_hour_ist = rc.hour
    CROSS JOIN cost_params cp
    WHERE o.is_since_launch
      AND o.is_night
    GROUP BY o.city
)
SELECT
    ROW_NUMBER() OVER (
        ORDER BY (co.total_net_revenue - co.total_rider_cost - co.total_packaging_cost - sn.total_night_store_cost) / co.night_orders ASC
    ) AS worst_rank_opt_a,
    co.city,
    co.night_orders,
    sn.store_nights_count,
    ROUND(co.night_orders * 1.0 / sn.store_nights_count, 2) AS avg_orders_per_store_night,
    ROUND(co.gross_gmv / co.night_orders, 2) AS aov_inr,
    ROUND(co.total_net_revenue / co.night_orders, 2) AS net_revenue_per_order,
    ROUND(co.total_rider_cost / co.night_orders, 2) AS rider_cost_per_order,
    ROUND(co.total_packaging_cost / co.night_orders, 2) AS packaging_cost_per_order,
    ROUND(sn.total_night_store_cost / co.night_orders, 2) AS night_store_cost_per_order,
    ROUND(co.total_refund_gmv / co.night_orders, 2) AS refund_gmv_per_order,
    -- D9 Option A (Headline)
    ROUND((co.total_net_revenue - co.total_rider_cost - co.total_packaging_cost - sn.total_night_store_cost) / co.night_orders, 2) AS cm_per_order_headline_opt_a,
    ROUND(co.total_net_revenue - co.total_rider_cost - co.total_packaging_cost - sn.total_night_store_cost, 2) AS total_cm_headline_opt_a,
    -- D9 Option B (Sensitivity: subtract 100% refund GMV)
    ROUND((co.total_net_revenue - co.total_refund_gmv - co.total_rider_cost - co.total_packaging_cost - sn.total_night_store_cost) / co.night_orders, 2) AS cm_per_order_sens_b,
    ROUND(co.total_net_revenue - co.total_refund_gmv - co.total_rider_cost - co.total_packaging_cost - sn.total_night_store_cost, 2) AS total_cm_sens_b,
    -- D9 Option C (Sensitivity: 22% margin on GMV - refund - discount)
    ROUND((co.total_net_revenue_opt_c - co.total_rider_cost - co.total_packaging_cost - sn.total_night_store_cost) / co.night_orders, 2) AS cm_per_order_sens_c,
    ROUND(co.total_net_revenue_opt_c - co.total_rider_cost - co.total_packaging_cost - sn.total_night_store_cost, 2) AS total_cm_sens_c
FROM city_orders co
JOIN city_store_nights sn
    ON co.city = sn.city
ORDER BY cm_per_order_headline_opt_a ASC;
```

### Q8. What is the **night repeat rate**: of customers with at least one night order since launch, what % placed 2 or more?

- **Headline Answer:** 85.72% (7,687 / 8,968 night customers)
- **Sensitivities / Alternatives:** By experiment arm: control 83.26% (3.07 orders/buyer), free_delivery 88.11% (3.47 orders/buyer).
- **Notes & Flags:** SURPRISE: Very strong repeat (85.72%, avg 3.27 night orders/buyer) even in paid control (83.26%), showing sticky core demand among the ~21% who adopt night delivery.

| customers_with_ge1_night_order | customers_with_ge2_night_orders | night_repeat_rate_pct | avg_night_orders_per_night_customer | max_night_orders_single_customer |
| --- | --- | --- | --- | --- |
| 8968 | 7687 | 85.72 | 3.27 | 11 |

**Main Query (`sql/questions/q08_night_repeat_rate.sql`):**
```sql
-- Q8: What is the night repeat rate: of customers with at least one night order since launch,
-- what % placed 2 or more?

WITH customer_night_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM read_parquet('data/processed/orders_delivered.parquet')
    WHERE is_since_launch
      AND is_night
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS customers_with_ge1_night_order,
    COUNT(*) FILTER (WHERE night_orders >= 2) AS customers_with_ge2_night_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / COUNT(*), 2) AS night_repeat_rate_pct,
    ROUND(AVG(night_orders), 2) AS avg_night_orders_per_night_customer,
    MAX(night_orders) AS max_night_orders_single_customer
FROM customer_night_orders;
```

### Q9. What is the **refund rate** (refunded GMV as % of GMV) for night and for day orders since launch?

- **Headline Answer:** Night: 2.72% | Day: 1.81% (refunded GMV / gross GMV)
- **Sensitivities / Alternatives:** Exact 4-dp: Night 2.7188%, Day 1.8104%. Order incidence (% of orders refunded): Night 4.62%, Day 2.99%.
- **Notes & Flags:** FLAG: Night refund rate is 1.50x Day. Using refund-row +6h timestamp instead of parent order timestamp (D5) would erroneously distort Night to 3.71% and Day to 1.66%.

| daypart | orders | refunded_orders | refunded_order_incidence_pct | gross_gmv_inr | refunded_gmv_inr | refund_rate_gmv_pct |
| --- | --- | --- | --- | --- | --- | --- |
| Night | 29343 | 1357 | 4.62 | 13940154.26 | 378998.28 | 2.7188 |
| Day | 144383 | 4320 | 2.99 | 83063651.18 | 1503782.75 | 1.8104 |

**Main Query (`sql/questions/q09_refund_rate.sql`):**
```sql
-- Q9: What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?
-- D5: Refunds linked via -R and attributed to the parent delivered order's IST timestamp.
-- Also reports order-level refund incidence (% of orders with a refund) for context.

SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) AS orders,
    COUNT(*) FILTER (WHERE is_refunded) AS refunded_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_refunded) / COUNT(*), 2) AS refunded_order_incidence_pct,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_gmv_abs), 2) AS refunded_gmv_inr,
    ROUND(100.0 * SUM(refund_gmv_abs) / SUM(gmv), 4) AS refund_rate_gmv_pct
FROM read_parquet('data/processed/orders_delivered.parquet')
WHERE is_since_launch
GROUP BY is_night
ORDER BY is_night DESC;
```

### Q10. How many **duplicate order rows** did you remove?

- **Headline Answer:** 3,702 duplicate order rows (all raw rows on order_id before removing test orders)
- **Sensitivities / Alternatives:** Alternatives: 3,685 if test orders removed before dedup; 3,461 on non-test DELIVERED rows only (3,477 incl. test delivered). All yield 316,981 cleaned delivered orders.
- **Notes & Flags:** Alternatives: 3,685 (drop test first), 3,461 (non-test DELIVERED only). Breakdown: 3,477 DELIVERED, 123 REFUNDED, 102 CANCELLED (incl. 17 test dups). Raw exact = 1,133; IST+city = 2,155; ignoring source_system = 3,702.

| duplicate_rows_removed_headline | alt_drop_test_first_non_test_dups | alt_delivered_non_test_only_dups | dups_delivered_incl_test | dups_refunded | dups_cancelled_incl_test | dups_in_test_orders |
| --- | --- | --- | --- | --- | --- | --- |
| 3702 | 3685 | 3461 | 3477 | 123 | 102 | 17 |

**Main Query (`sql/questions/q10_duplicates_raw.sql`):**
```sql
-- Q10 (MAIN QUERY — raw data): How many duplicate order rows did you remove?
-- D1 definition: all duplicate rows on order_id removed after IST + city normalization
-- (ignoring source_system), BEFORE removing test orders or filtering by status.
-- Also computes alternative definitions (non-test only = 3,685; non-test delivered only = 3,461) as notes.

WITH raw_orders AS (
    SELECT
        TRIM(order_id) AS order_id,
        TRIM(status) AS status,
        (LOWER(TRIM(is_test)) = 'true') AS is_test
    FROM read_csv('data/raw/orders.csv', header = true, all_varchar = true)
),
ranked_all AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY status) AS rn_all
    FROM raw_orders
),
ranked_non_test AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY status) AS rn_nt
    FROM raw_orders
    WHERE NOT is_test
),
ranked_deliv_non_test AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY status) AS rn_dnt
    FROM raw_orders
    WHERE NOT is_test AND status = 'DELIVERED'
)
SELECT
    (SELECT COUNT(*) FROM ranked_all WHERE rn_all > 1) AS duplicate_rows_removed_headline,
    (SELECT COUNT(*) FROM ranked_non_test WHERE rn_nt > 1) AS alt_drop_test_first_non_test_dups,
    (SELECT COUNT(*) FROM ranked_deliv_non_test WHERE rn_dnt > 1) AS alt_delivered_non_test_only_dups,
    (SELECT COUNT(*) FROM ranked_all WHERE rn_all > 1 AND status = 'DELIVERED') AS dups_delivered_incl_test,
    (SELECT COUNT(*) FROM ranked_all WHERE rn_all > 1 AND status = 'REFUNDED') AS dups_refunded,
    (SELECT COUNT(*) FROM ranked_all WHERE rn_all > 1 AND status = 'CANCELLED') AS dups_cancelled_incl_test,
    (SELECT COUNT(*) FROM ranked_all WHERE rn_all > 1 AND is_test) AS dups_in_test_orders
;
```

**Fallback Query when `data/raw/` is absent (`sql/questions/q10_duplicates_audit.sql`):**
```sql
-- Q10 (FALLBACK QUERY — used only when data/raw/orders.csv is absent):
-- Reads Phase 2 cleaning audit generated directly from data/raw/orders.csv.

WITH audit AS (
    SELECT issues_audit AS ia
    FROM read_json_auto('outputs/cleaning_audit.json')
),
brk AS (
    SELECT UNNEST(ia.duplicates_removed_breakdown) AS b
    FROM audit
)
SELECT
    (SELECT ia.duplicates_removed_total FROM audit) AS duplicate_rows_removed_headline,
    (SELECT SUM(b.removed_rows) FROM brk WHERE NOT b.is_test) AS alt_drop_test_first_non_test_dups,
    (SELECT SUM(b.removed_rows) FROM brk WHERE NOT b.is_test AND b.status = 'DELIVERED') AS alt_delivered_non_test_only_dups,
    (SELECT SUM(b.removed_rows) FROM brk WHERE b.status = 'DELIVERED') AS dups_delivered_incl_test,
    (SELECT SUM(b.removed_rows) FROM brk WHERE b.status = 'REFUNDED') AS dups_refunded,
    (SELECT SUM(b.removed_rows) FROM brk WHERE b.status = 'CANCELLED') AS dups_cancelled_incl_test,
    (SELECT SUM(b.removed_rows) FROM brk WHERE b.is_test) AS dups_in_test_orders
;
```

### Q11. How many **raw rows** have timestamps stamped in UTC?

- **Headline Answer:** 102,224 raw rows (30.04% of 340,249 raw rows)
- **Sensitivities / Alternatives:** Matches source_system = 'legacy_pos' 100.00% (102,224 rows, 0 mismatches).
- **Notes & Flags:** Counted on raw rows (including duplicates and test rows) per question wording.

| total_raw_rows | raw_utc_rows_by_z_suffix | raw_utc_rows_by_legacy_pos | signal_mismatches | utc_share_of_raw_rows_pct |
| --- | --- | --- | --- | --- |
| 340249 | 102224 | 102224 | 0 | 30.04 |

**Main Query (`sql/questions/q11_utc_rows_raw.sql`):**
```sql
-- Q11 (MAIN QUERY — raw data): How many raw rows have timestamps stamped in UTC?
-- Verifies 100% agreement between trailing 'Z' timestamp format and source_system = 'legacy_pos' (D4).

SELECT
    COUNT(*) AS total_raw_rows,
    COUNT(*) FILTER (WHERE RIGHT(created_at, 1) = 'Z') AS raw_utc_rows_by_z_suffix,
    COUNT(*) FILTER (WHERE source_system = 'legacy_pos') AS raw_utc_rows_by_legacy_pos,
    COUNT(*) FILTER (WHERE (RIGHT(created_at, 1) = 'Z') <> (source_system = 'legacy_pos')) AS signal_mismatches,
    ROUND(100.0 * COUNT(*) FILTER (WHERE RIGHT(created_at, 1) = 'Z') / COUNT(*), 2) AS utc_share_of_raw_rows_pct
FROM read_csv('data/raw/orders.csv', header = true, all_varchar = true);
```

**Fallback Query when `data/raw/` is absent (`sql/questions/q11_utc_rows_audit.sql`):**
```sql
-- Q11 (FALLBACK QUERY — used only when data/raw/orders.csv is absent):
-- Reads Phase 2 cleaning audit generated directly from data/raw/orders.csv.

SELECT
    issues_audit.raw_total_rows AS total_raw_rows,
    issues_audit.raw_utc_rows AS raw_utc_rows_by_z_suffix,
    issues_audit.raw_utc_rows AS raw_utc_rows_by_legacy_pos,
    issues_audit.raw_utc_legacy_pos_mismatches AS signal_mismatches,
    ROUND(100.0 * issues_audit.raw_utc_rows / issues_audit.raw_total_rows, 2) AS utc_share_of_raw_rows_pct
FROM read_json_auto('outputs/cleaning_audit.json');
```

### Q12. Experiment: how many **night orders per assigned user** did the free-delivery group and the control group place since launch, and what is the % lift?

- **Headline Answer:** free_delivery: 0.7467 | control: 0.6501 | Lift: +14.85% (+0.0966/user)
- **Sensitivities / Alternatives:** Includes all 42,000 assigned users (incl. 33,032 with 0 night orders). Welch t=6.39, p=1.66e-10; 95% CI on % lift: [+9.99%, +19.72%]; Mann-Whitney p=0.0160.
- **Notes & Flags:** TWO SURPRISES: (1) Conversion to >=1 night order did NOT move significantly (21.53% vs 21.18%, p=0.377) — lift comes from +12.97% order frequency among active night buyers (3.47 vs 3.07); (2) Headline free-delivery policy effect (margin BEFORE fixed store cost, all 42,000 users): -₹12.48/assigned user (95% CI [-₹14.16, -₹10.80], p=5.50e-48). Allocation-dependent view after spreading fixed store cost: -₹19.17/user (95% CI [-₹20.50, -₹17.84]) — overstates impact by -₹6.69/user because per-order allocation mechanically assigns a larger slice of unchanged fixed store cost to the higher-volume treatment arm.

| experiment_group | assigned_users | users_with_ge1_night_order | users_with_0_night_orders | total_night_orders | night_orders_per_assigned_user | night_buyer_conversion_pct | night_orders_per_active_night_buyer | abs_lift_orders_per_user | pct_lift |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| free_delivery | 21098 | 4542 | 16556 | 15754 | 0.7467 | 21.53 | 3.4685 | 0.0966 | 14.85 |
| control | 20902 | 4426 | 16476 | 13589 | 0.6501 | 21.18 | 3.0703 | 0.0966 | 14.85 |

**Main Query (`sql/questions/q12_experiment_lift.sql`):**
```sql
-- Q12: Experiment: how many night orders per assigned user did the free-delivery group
-- and the control group place since launch, and what is the % lift?
-- D11 & ITT rule: includes ALL assigned users in experiment_assignment.parquet
-- (including users with 0 night orders since launch).

WITH user_night_orders AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COALESCE(o.night_orders, 0) AS night_orders
    FROM read_parquet('data/processed/experiment_assignment.parquet') e
    LEFT JOIN (
        SELECT
            customer_id,
            COUNT(*) AS night_orders
        FROM read_parquet('data/processed/orders_delivered.parquet')
        WHERE is_since_launch
          AND is_night
        GROUP BY customer_id
    ) o
        ON e.customer_id = o.customer_id
),
grp AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        COUNT(*) FILTER (WHERE night_orders > 0) AS users_with_ge1_night_order,
        COUNT(*) FILTER (WHERE night_orders = 0) AS users_with_0_night_orders,
        SUM(night_orders) AS total_night_orders,
        AVG(night_orders) AS night_orders_per_assigned_user,
        100.0 * COUNT(*) FILTER (WHERE night_orders > 0) / COUNT(*) AS night_buyer_conversion_pct,
        SUM(night_orders) * 1.0 / NULLIF(COUNT(*) FILTER (WHERE night_orders > 0), 0) AS night_orders_per_active_night_buyer
    FROM user_night_orders
    GROUP BY experiment_group
)
SELECT
    g.experiment_group,
    g.assigned_users,
    g.users_with_ge1_night_order,
    g.users_with_0_night_orders,
    g.total_night_orders,
    ROUND(g.night_orders_per_assigned_user, 4) AS night_orders_per_assigned_user,
    ROUND(g.night_buyer_conversion_pct, 2) AS night_buyer_conversion_pct,
    ROUND(g.night_orders_per_active_night_buyer, 4) AS night_orders_per_active_night_buyer,
    ROUND(
        (SELECT night_orders_per_assigned_user FROM grp WHERE experiment_group = 'free_delivery')
        - (SELECT night_orders_per_assigned_user FROM grp WHERE experiment_group = 'control'),
        4
    ) AS abs_lift_orders_per_user,
    ROUND(
        100.0 * (
            (SELECT night_orders_per_assigned_user FROM grp WHERE experiment_group = 'free_delivery')
            / (SELECT night_orders_per_assigned_user FROM grp WHERE experiment_group = 'control')
            - 1.0
        ),
        2
    ) AS pct_lift
FROM grp g
ORDER BY CASE WHEN g.experiment_group = 'free_delivery' THEN 0 ELSE 1 END;
```

## 4. Q12 Statistical Significance & Lift Decomposition (All 42,000 Assigned Users)

| Metric | free_delivery | control | Lift / Test / Takeaway |
| --- | --- | --- | --- |
| Assigned Users (incl. 0-order users) | 21,098 | 20,902 | 42,000 total (0 in both groups) |
| Assigned Users with 0 Night Orders | 16,556 | 16,476 | Included in lift & all tests |
| Night Orders / Assigned User (Mean ± SD) | 0.7467 ± 1.6346 | 0.6501 ± 1.4579 | Diff: +0.0966 (95% CI: [+0.0670, +0.1262]) |
| Relative % Lift (ITT) | — | — | +14.86% (95% CI: [+9.99%, +19.72%]) |
| Welch Two-Sample t-Test (All 42,000 users) | — | — | t = 6.3914, df = 41,543.1, p = 1.661e-10 |
| Mann-Whitney U Test (All 42,000 users) | — | — | U = 222,638,186.5, p = 0.0160 |
| Night Buyer Conversion (% with >=1 night order) | 21.53% | 21.18% | +0.35 pp (z = 0.88, p = 0.3773 — NOT significant) |
| Orders per Active Night Buyer (>=1 order) | 3.4685 | 3.0703 | +12.97% (Welch p = 2.171e-29) |
| **Headline Free-Delivery Policy Effect: Variable CM / Assigned User (before fixed store cost, Opt A)** | +₹27.82 | +₹40.30 | **-₹12.48/assigned user** (95% CI: [-₹14.16, -₹10.80], Welch t=-14.57, p=5.503e-48) — true causal ITT effect because fixed store shift cost does not change with treatment |
| *Allocation-Dependent View: Headline CM / Assigned User (after allocated store cost, Opt A)* | -₹24.58 | -₹5.41 | -₹19.17/assigned user (95% CI: [-₹20.50, -₹17.84], Welch t=-28.28, p=4.881e-174) — **allocation-dependent only**: shifts -₹6.69/user of unchanged fixed ₹2,300/store-night cost onto the higher-volume treatment arm |
| Night Headline CM / Night Order (after store cost, Opt A) | -₹32.91 | -₹8.31 | Descriptive per-order average (not ITT causal lift) |

