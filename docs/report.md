# Zippto Night Owl — Final Analytical Report

> **Interactive Dashboard:** [https://shubhmhatre940-zippto-appstreamlit-app-bcqnyu.streamlit.app/](https://shubhmhatre940-zippto-appstreamlit-app-bcqnyu.streamlit.app/)  
> **Scope:** Cleaned delivered orders (`316,981` across 16 weeks; `173,726` since launch `>= 2026-09-28 00:00:00 IST`, including `29,343` night orders `00:00:00–03:59:59 IST` across `896` enabled store-nights). Every figure is generated directly from repository code (`data/processed/` + `outputs/`).

---

## 1. Executive Summary

**Verdict — Are late-night orders making or losing money? LOSING MONEY.** Over the first 8 weeks since launch (`2026-09-28` to `2026-11-22`), Zippto Night Owl lost **`-₹21.52/order` (`-₹631,513.43` total)** under Headline Option A (`cost_sheet.json` literal) — and lost even more under both refund sensitivities: Option B (`-100%` refunded GMV: **`-₹34.44/order`**, `-₹1,010,511.71`) and Option C (`22%` margin on net GMV: **`-₹24.36/order`**, `-₹714,893.05`). Every daytime hour band (`04-08` through `20-24`) is profitable in all 4 cities (Day overall: **`+₹97.17/order`**, `+₹14,030,313.76`).

- **Core Operational Driver:** Night orders earn positive variable margin before store cost (`+₹48.71/order` Opt A), but actual store-night density (`32.75` orders/store-night, declining from `35.23` in Week 9 to `31.59` in Week 16) falls `44.2%` below the `47.22` break-even required to cover fixed `₹2,300/store-night` overhead (`15 of 16` night stores lose money under Opt A; `16 of 16` under B & C).
- **Free-Delivery Experiment Verdict:** Across all `42,000` assigned users, `free_delivery` reduced night variable margin before fixed store cost by **`-₹12.48/assigned user`** (`95% CI: [-₹14.16, -₹10.80]`, `p = 5.50e-48`). No conversion effect was detected (`+0.35 pp`, `p = 0.3773`), weekly order lift faded from `+36.57%` (W9) to `-0.03%` (`p = 0.9940`, **not distinguishable from zero**) by Week 16 (clustered `treat × week` `p = 5.37e-14`), and total 24-hour variable CM remained significantly negative across all three refund rules (`-₹7.47` Opt A, `-₹8.77` Opt B, `-₹7.75` Opt C).
- **Recommended Action & Key Challenges:** **End free night delivery immediately (`₹25` fee for all), halt night expansion, and run a 4-week non-randomised operational pilot pausing Hyderabad & Gurugram night shifts** (comparing daytime trends against Bengaluru & Mumbai with a judgment-based `3%` daytime-drop guardrail). Ending free delivery alone still loses money (`S7` `-₹368,028.92`; `S7_w15_16` `-₹320,559.67`). The combined scenario `S8` is sensitive to assumptions (separately assuming `0%` demand recapture and `0%` daytime spillover), thin under Option C (`+₹16,110.15`), negative under Option B (`-₹172,629.68`), and post-fee **Mumbai's expected 8-week average density (`36.70`) falls just below its own Option A break-even (`37.14`)**. No `<₹300` basket floor is recommended because under the `₹25` fee `<₹300` orders earn positive variable margin (`+₹10.83/order` Opt A; `+₹3.74` Opt B).

---

## 2. Data Quality Audit (Before & After Counts + Approved Decisions)

Raw files in `data/raw/` were profiled read-only and verified unmodified via SHA-256 checksums. All downstream SQL, analyses, reports, and the Streamlit app run exclusively on `data/processed/`.

| Cleaning Stage / Data Quality Issue | Before (Raw) | Rows Affected / Fixed | After (Clean) | Approved Decision & Fix |
| --- | ---: | ---: | ---: | --- |
| Raw `orders.csv` ingestion | 340,249 | — | 340,249 | Strict read-only ingest (`all_varchar=true`). |
| Mixed UTC (`legacy_pos`) & IST (`app`) timestamps | 102,224 UTC | 102,224 shifted `+05:30` | 0 UTC | **D4:** `RIGHT(created_at, 1)='Z'` matches `legacy_pos` 100% (`0` mismatches). |
| City spelling & whitespace variants (`13` strings) | 102,359 non-canon. | 102,359 mapped | 4 canonical cities | **D3:** Trimmed & mapped (`BLR`/`Bangalore`, `Bombay`, `Gurgaon`, `Hyd`, etc.); `0` store-city mismatches. |
| Duplicate `order_id` rows (after IST + city norm) | 340,249 | -3,702 dups | 336,547 | **D1 (Q10):** Headline removes all `3,702` duplicates ignoring `source_system` (alt: `3,685` non-test; `3,461` delivered non-test). |
| QA / Test orders (`is_test=True`, `C_TEST_QA`) | 336,547 | -900 unique | 335,647 | **D2:** Removed all test rows (also resolved all `171` `discount > gmv` & `917` orphan customer rows). |
| Cancelled orders excluded from delivered mart | 335,647 | -8,661 cancelled | 326,986 | **D6:** Kept in `orders_all_cleaned.parquet`, excluded from `orders_delivered.parquet`. |
| Negative `-R` refund rows (`+6.0h` shifted) | 10,005 refund rows | 100% linked 1-to-1 | 316,981 delivered | **D5:** Stripped `-R`, joined 1-to-1 to parent `DELIVERED` order, attributed strictly to parent `created_at_ist` (eliminates 36 refund-only spillover rows on `2026-11-23`). |
| Enabled night store-nights (`16` stores × `56` nights) | 896 store-nights | 0 zero-order nights | 896 (`₹2,060,800`) | **D10:** Explicit `store_nights.parquet` spine spreads `₹2,300/store-night` equally over delivered night orders. |

**Refund-in-Margin Sensitivity Contract (D9):** Headline = **Option A** (literal `cost_sheet.json`: `0.22*(GMV - discount) + delivery_fee`, refunds not deducted); Sensitivities = **Option B** (subtract `100%` of `refund_gmv_abs`) and **Option C** (`0.22*(GMV - refund_gmv_abs - discount)`). Neither the overall profitability verdict nor the worst city (`Hyderabad`) changes across A, B, or C.

---

## 3. Unit Economics, Break-Even & Precomputed Scenarios

### 3.1 Night vs. Day Per-Order Unit Economics Waterfall (Since Launch)

![Night vs Day Per-Order Unit Economics Waterfall](../outputs/waterfall_night_vs_day.svg)

| Waterfall Line Item (₹ / Order) | Night (00:00–03:59 IST) | Day (06:00–23:59 IST) | Night − Day Gap |
| --- | ---: | ---: | ---: |
| Delivered Orders (Since Launch) | 29,343 | 144,383 | — |
| GMV (Gross Order Value) | ₹475.08 | ₹575.30 | -₹100.22 |
| Less: Discount | -₹10.84 | -₹11.73 | +₹0.89 |
| 22% Gross Margin on (GMV − Discount) | ₹102.13 | ₹123.99 | -₹21.86 |
| Plus: Delivery Fee Revenue | +₹11.58 | +₹15.00 | -₹3.42 |
| **Net Revenue** | **₹113.71** | **₹138.99** | **-₹25.28** |
| Less: Rider Cost | -₹58.00 | -₹34.81 | -₹23.19 |
| Less: Packaging (`₹7`) | -₹7.00 | -₹7.00 | ₹0.00 |
| **Margin Before Night Store Cost (Opt A)** | **+₹48.71** | **+₹97.17** | **-₹48.46** |
| Less: Night Store Cost (Spread by Store-Night) | -₹70.23 | ₹0.00 | -₹70.23 |
| **Contribution Margin / Order — Headline (Opt A)** | **-₹21.52** | **+₹97.17** | **-₹118.69** |
| Total Contribution Margin — Opt A | -₹631,513.43 | +₹14,030,313.76 | — |
| Sensitivity B (`-100%` Refunded GMV) / Order | -₹34.44 | +₹86.76 | -₹121.20 |
| Sensitivity C (`22%` Margin on Net GMV) / Order | -₹24.36 | +₹94.88 | -₹119.24 |

### 3.2 Contribution Margin / Order by Hour Band × City (Since Launch)

| Hour Band (IST) | Orders | Bengaluru (A) | Mumbai (A) | Gurugram (A) | Hyderabad (A) | ALL (Opt A) | ALL (Opt B) | ALL (Opt C) | Positive? (A/B/C) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `00-04` | 29,343 | -₹1.77 | -₹9.41 | -₹50.65 | -₹52.14 | **-₹21.52** | -₹34.44 | -₹24.36 | **No** |
| `04-08` | 4,329 | +₹100.88 | +₹96.56 | +₹95.82 | +₹99.90 | **+₹98.44** | +₹88.95 | +₹96.36 | **Yes** |
| `08-12` | 26,216 | +₹97.19 | +₹97.80 | +₹98.52 | +₹96.47 | **+₹97.48** | +₹86.50 | +₹95.06 | **Yes** |
| `12-16` | 30,504 | +₹99.62 | +₹98.52 | +₹98.96 | +₹98.05 | **+₹98.88** | +₹88.07 | +₹96.50 | **Yes** |
| `16-20` | 43,957 | +₹96.97 | +₹97.32 | +₹98.29 | +₹97.89 | **+₹97.48** | +₹87.32 | +₹95.24 | **Yes** |
| `20-24` | 39,377 | +₹94.44 | +₹95.52 | +₹95.43 | +₹95.72 | **+₹95.17** | +₹85.05 | +₹92.95 | **Yes** |

### 3.3 `<₹300` Night Baskets by Experiment Arm (Why No Basket Floor Is Recommended)

Across blended night orders (`6,301` orders, `21.47%` share), `<₹300` baskets lose `-₹2.60/order` before store cost (`break-even: not achievable`). **However, that blended figure mixes both experiment arms.** Disaggregating by arm proves that **under the `₹25` delivery fee (`control`), `<₹300` orders are positive before store cost across all three refund options** — only `free_delivery` (`₹0` fee) makes them variable-negative:

| `<₹300` Night Basket Arm | Orders | Avg GMV | Fee | Pre-Store CM (Opt A) | Pre-Store CM (Opt B) | Pre-Store CM (Opt C) | Total Pre-Store CM (Opt A) | Break-Even Ord/SN (Opt A) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `control` | 2,930 | ₹237.61 | ₹25.00 | **+₹10.83** | +₹3.74 | +₹9.27 | +₹31,734.86 | 212.37 |
| `free_delivery` | 3,371 | ₹237.38 | ₹0.00 | **-₹14.27** | -₹20.64 | -₹15.68 | -₹48,117.50 | not achievable |

### 3.4 Post-Fee Expected City Density vs. Own Break-Even (`S7` 8-Week Avg & W15–16 Run Rate)

Restoring the `₹25` fee reduces each city's break-even density (`36.35`–`37.66` ord/SN under Option A), but also lowers order volume. Comparing each city's **expected post-fee density** (scaling `control` to 100% of users) against its **own `control` break-even** shows that **Bengaluru clears Option A & C break-even comfortably, whereas Mumbai falls slightly below break-even under 8-week averages (`36.70` vs. `37.14` Opt A)** and only edges above under the Weeks 15–16 run-rate `[ASSUMPTION ABOUT THE FUTURE]` (`38.44` vs. `36.91` Opt A):

| City | Blended Actual Ord/SN | Post-Fee Exp. Ord/SN (`S7` 8w) | Own Break-Even (A / C / B) | Gap vs. BE (Opt A) | Post-Fee 8w CM (Opt A / Opt C / Opt B) | W15–16 Exp. Ord/SN & 8w CM Opt A [Assump.] |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| **Bengaluru** | 44.96 | **42.64** | 37.20 / 39.10 / 47.79 | +5.45 | +₹75,430 / +₹46,640 / -₹55,433 | 43.34 vs. 37.64 (+₹77,958) |
| **Mumbai** | 40.06 | **36.70** | 37.14 / 39.01 / 47.51 | -0.44 | -₹6,086 / -₹30,530 / -₹117,197 | 38.44 vs. 36.91 (+₹21,301) |
| **Hyderabad** | 22.59 | **21.47** | 36.35 / 37.64 / 43.09 | -14.88 | -₹210,871 / -₹221,347 / -₹258,490 | 21.35 vs. 36.11 (-₹210,654) |
| **Gurugram** | 23.39 | **21.10** | 37.66 / 39.62 / 48.58 | -16.56 | -₹226,502 / -₹240,784 / -₹291,421 | 21.48 vs. 36.16 (-₹209,164) |

### 3.5 Precomputed Counterfactual Scenarios (`S0`–`S8` & `S7_w15_16`)

> **Assumptions vs. Findings:** Only `S0`, `S5a`/`S6a` (flat `₹2,300` shift cost), and `S7` (8-week RCT control scaling) avoid recapture/extrapolation assumptions. **In `S1`–`S3` and `S8`, `0%` demand recapture and `0%` daytime spillover are two separate untested assumptions.** `S7_w15_16` is an `[ASSUMPTION ABOUT THE FUTURE]`. `S8` was chosen post-hoc after viewing city results, is **sensitive to assumptions**, is **thin under Option C (`+₹16,110`)**, and is **negative under Option B (`-₹172,630`)**.

| Code | Scenario | Basis (Finding vs. Assumption) | Orders | New Total CM (A) | Delta vs. S0 (A) | CM/Ord (A) | New Total CM (B) | New Total CM (C) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **S0** | Baseline (Status Quo: 16 stores, 00:00-03:59, 50/50 experiment) | `Observed` | 29,343 | **-₹631,513** | +₹0 | -₹21.52 | -₹1,010,512 | -₹714,893 |
| **S1** | Close Hyderabad night ops (4 stores; 0% recapture [ASSUMPTION]) | `ASSUMPTION (0% demand recapture)` | 24,282 | **-₹367,617** | +₹263,896 | -₹15.14 | -₹688,414 | -₹438,193 |
| **S2** | Close Gurugram night ops (4 stores; 0% recapture [ASSUMPTION]) | `ASSUMPTION (0% demand recapture)` | 24,104 | **-₹366,133** | +₹265,380 | -₹15.19 | -₹677,668 | -₹434,671 |
| **S3** | Close Hyderabad + Gurugram night ops (8 stores; keep Bengaluru + Mumbai; 0% recapture [ASSUMPTION]) | `ASSUMPTION (0% demand recapture)` | 19,043 | **-₹102,237** | +₹529,276 | -₹5.37 | -₹355,571 | -₹157,971 |
| **S4a** | Consolidate HYD & GGN 4->2 night hubs (close 4 stores; 0% recapture) | `ASSUMPTION (demand recapture)` | 24,234 | **-₹361,826** | +₹269,688 | -₹14.93 | -₹686,867 | -₹433,335 |
| **S4b** | Consolidate HYD & GGN 4->2 night hubs (close 4 stores; 50% recapture) | `ASSUMPTION (demand recapture)` | 26,788 | **-₹239,070** | +₹392,444 | -₹8.92 | -₹591,090 | -₹316,514 |
| **S4c** | Consolidate HYD & GGN 4->2 night hubs (close 4 stores; 75% recapture) | `ASSUMPTION (demand recapture)` | 28,066 | **-₹177,692** | +₹453,822 | -₹6.33 | -₹543,201 | -₹258,104 |
| **S5a** | Close hour 03:00-03:59 IST (operate 00:00-02:59) — fixed ₹2,300 shift cost (₹0 store cost saved) | `Observed (fixed shift cost)` | 26,380 | **-₹777,419** | -₹145,906 | -₹29.47 | -₹1,110,353 | -₹850,665 |
| **S5b** | Close hour 03:00-03:59 IST (operate 00:00-02:59) — pro-rata hourly store cost savings (₹575/store-hr) | `ASSUMPTION (hourly cost savings)` | 26,380 | **-₹262,219** | +₹369,294 | -₹9.94 | -₹595,153 | -₹335,465 |
| **S6a** | Close hours 02:00-03:59 IST (operate 00:00-01:59) — fixed ₹2,300 shift cost (₹0 store cost saved) | `Observed (fixed shift cost)` | 21,077 | **-₹1,036,909** | -₹405,396 | -₹49.20 | -₹1,303,188 | -₹1,095,491 |
| **S6b** | Close hours 02:00-03:59 IST (operate 00:00-01:59) — pro-rata hourly store cost savings (₹575/store-hr) | `ASSUMPTION (hourly cost savings)` | 21,077 | **-₹6,509** | +₹625,004 | -₹0.31 | -₹272,788 | -₹65,091 |
| **S7** | End free_delivery experiment (₹25 night fee for all users, all 4 cities — 8-week average) | `Causal (RCT counterfactual — 8-week avg)` | 27,309 | **-₹368,029** | +₹263,485 | -₹13.48 | -₹722,540 | -₹446,021 |
| **S7_w15_16** | S7 sensitivity (Weeks 15-16 x4 run rate): End free_delivery [ASSUMPTION ABOUT THE FUTURE] | `ASSUMPTION about the future (Weeks 15-16 run rate)` | 27,912 | **-₹320,560** | +₹310,954 | -₹11.48 | -₹699,428 | -₹403,911 |
| **S8** | Combined: End free_delivery (₹25 fee) + Close HYD & GGN (BLR & MUM only; 0% recapture [ASSUMPTION], post-hoc city selection) | `Causal RCT + ASSUMPTION (0% recapture; post-hoc city selection)` | 17,773 | **+₹69,344** | +₹700,858 | +₹3.90 | -₹172,630 | +₹16,110 |

---

## 4. All 12 Business Questions (Verbatim from `data/raw/questions.md`) & Exact DuckDB SQL

Q1–Q9 and Q12 run exclusively on `data/processed/`. Q10 and Q11 run directly on `data/raw/orders.csv` when present, with `outputs/cleaning_audit.json` fallback queries when `data/raw/` is absent.

| # | Question (Verbatim) | Headline Answer | Key Sensitivity / Flag |
| --- | --- | --- | --- |
| **Q1** | How many **delivered orders** are there after cleaning (all 16 weeks)? | **316,981 delivered orders** | Pre-launch: 143,255; Since launch: 173,726 |
| **Q2** | What is the **net GMV** (GMV minus refunds) by city since launch? Rank the cities. | **#1 Bengaluru: ₹32,123,771.74 (33.77%); #2 Mumbai: ₹29,164,027.49 (30.66%); #3 Gurugram: ₹17,017,372.66 (17.89%); #4 Hyderabad: ₹16,815,852.52 (17.68%)** | Total since-launch Net GMV: ₹95,121,024.41. Ranking unchanged if discounts are also deducted. |
| **Q3** | What **share of orders** since launch are night orders (%)? | **16.89% (29,343 / 173,726)** | Exact 4-dp: 16.8904%; Day share: 83.11% (144,383 orders). |
| **Q4** | What is the **average order value** (GMV) of night orders and of day orders since launch? | **Night: ₹475.08 \| Day: ₹575.30** | Net of refunds: Night ₹462.16, Day ₹564.89; Net of discounts: Night ₹464.24, Day ₹563.57. |
| **Q5** | What is the **on-time %** (delivered within the promised minutes) for night and for day orders since launch? | **Night: 80.31% \| Day: 66.58%** | Strict `<` SLA: Night 71.66% (2,539 ties at 15m), Day 55.62% (15,823 ties at 10m). |
| **Q6** | What is the **contribution margin per order** for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)? | **Night: -₹21.52/order \| Day: +₹97.17/order (D9 Option A headline)** | Option B (full refund): Night -₹34.44, Day +₹86.76; Option C (22% margin on net GMV): Night -₹24.36, Day +₹94.88. |
| **Q7** | Which **city** has the most negative contribution margin per night order? | **Hyderabad (-₹52.14/night order, D9 Option A)** | Option B: Hyderabad (-₹63.64 vs Gurugram -₹63.53); Option C: Hyderabad (-₹54.67 vs Gurugram -₹53.49). |
| **Q8** | What is the **night repeat rate**: of customers with at least one night order since launch, what % placed 2 or more? | **85.72% (7,687 / 8,968 night customers)** | By experiment arm: control 83.26% (3.07 orders/buyer), free_delivery 88.11% (3.47 orders/buyer). |
| **Q9** | What is the **refund rate** (refunded GMV as % of GMV) for night and for day orders since launch? | **Night: 2.72% \| Day: 1.81% (refunded GMV / gross GMV)** | Exact 4-dp: Night 2.7188%, Day 1.8104%. Order incidence (% of orders refunded): Night 4.62%, Day 2.99%. |
| **Q10** | How many **duplicate order rows** did you remove? | **3,702 duplicate order rows (all raw rows on order_id before removing test orders)** | Alternatives: 3,685 if test orders removed before dedup; 3,461 on non-test DELIVERED rows only (3,477 incl. test delivered). All yield 316,981 cleaned delivered orders. |
| **Q11** | How many **raw rows** have timestamps stamped in UTC? | **102,224 raw rows (30.04% of 340,249 raw rows)** | Matches source_system = 'legacy_pos' 100.00% (102,224 rows, 0 mismatches). |
| **Q12** | Experiment: how many **night orders per assigned user** did the free-delivery group and the control group place since launch, and what is the % lift? | **free_delivery: 0.7467 \| control: 0.6501 \| Lift: +14.85% (+0.0966/user)** | Includes all 42,000 assigned users (incl. 33,032 with 0 night orders). Welch t=6.39, p=1.66e-10; 95% CI on % lift: [+9.99%, +19.72%]; Mann-Whitney p=0.0160. |

### Exact DuckDB SQL Queries (Q1–Q12)

#### Q1. How many **delivered orders** are there after cleaning (all 16 weeks)?
**Answer:** 316,981 delivered orders | **Notes:** IST range 2026-08-03 06:00:31 to 2026-11-22 23:59:33 (excludes 3,702 duplicates, 900 unique test orders, 8,661 cancelled; attaches 10,005 refunds).

*Main SQL (`sql/questions/q01_delivered_orders.sql`):*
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

#### Q2. What is the **net GMV** (GMV minus refunds) by city since launch? Rank the cities.
**Answer:** #1 Bengaluru: ₹32,123,771.74 (33.77%); #2 Mumbai: ₹29,164,027.49 (30.66%); #3 Gurugram: ₹17,017,372.66 (17.89%); #4 Hyderabad: ₹16,815,852.52 (17.68%) | **Notes:** Uses GMV minus linked refunds attributed to original order IST timestamp (D5); Gurugram leads Hyderabad by only ₹201,520.14.

*Main SQL (`sql/questions/q02_net_gmv_by_city.sql`):*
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

#### Q3. What **share of orders** since launch are night orders (%)?
**Answer:** 16.89% (29,343 / 173,726) | **Notes:** Night = 00:00:00–03:59:59 IST on cleaned delivered orders >= 2026-09-28 00:00:00 IST.

*Main SQL (`sql/questions/q03_night_order_share.sql`):*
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

#### Q4. What is the **average order value** (GMV) of night orders and of day orders since launch?
**Answer:** Night: ₹475.08 | Day: ₹575.30 | **Notes:** FLAG: Night baskets are ₹100.22 (-17.42%) smaller than Day (median Night ₹429.37 vs Day ₹519.79). Headline uses gross GMV (D11).

*Main SQL (`sql/questions/q04_aov_night_vs_day.sql`):*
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

#### Q5. What is the **on-time %** (delivered within the promised minutes) for night and for day orders since launch?
**Answer:** Night: 80.31% | Day: 66.58% | **Notes:** SURPRISE / DUAL READING: Night on-time % is higher ONLY because Night SLA is 15 min vs Day 10 min. Night is actually 3.39 min slower (12.51m vs 9.12m); within 10m: Night 28.35% vs Day 66.58%; within 15m: Night 80.31% vs Day 96.79%.

*Main SQL (`sql/questions/q05_ontime_night_vs_day.sql`):*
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

#### Q6. What is the **contribution margin per order** for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)?
**Answer:** Night: -₹21.52/order | Day: +₹97.17/order (D9 Option A headline) | **Notes:** Conclusion UNCHANGED across A/B/C: Night loses money under all 3 (-₹631,513.43 to -₹1,010,511.71 total). Includes all 896 enabled store-nights (0 zero-order).

*Main SQL (`sql/questions/q06_cm_per_order.sql`):*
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

#### Q7. Which **city** has the most negative contribution margin per night order?
**Answer:** Hyderabad (-₹52.14/night order, D9 Option A) | **Notes:** Worst city UNCHANGED across A/B/C (all 4 cities lose money at night). TWO FLAGS: (1) Under Option B, Hyderabad and Gurugram are only ₹0.11/order apart; (2) by TOTAL night rupee loss (not per order), Gurugram is slightly worse (-₹265,379.95 vs Hyderabad -₹263,896.17).

*Main SQL (`sql/questions/q07_worst_city_night_cm.sql`):*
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

#### Q8. What is the **night repeat rate**: of customers with at least one night order since launch, what % placed 2 or more?
**Answer:** 85.72% (7,687 / 8,968 night customers) | **Notes:** SURPRISE: Very strong repeat (85.72%, avg 3.27 night orders/buyer) even in paid control (83.26%), showing sticky core demand among the ~21% who adopt night delivery.

*Main SQL (`sql/questions/q08_night_repeat_rate.sql`):*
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

#### Q9. What is the **refund rate** (refunded GMV as % of GMV) for night and for day orders since launch?
**Answer:** Night: 2.72% | Day: 1.81% (refunded GMV / gross GMV) | **Notes:** FLAG: Night refund rate is 1.50x Day. Using refund-row +6h timestamp instead of parent order timestamp (D5) would erroneously distort Night to 3.71% and Day to 1.66%.

*Main SQL (`sql/questions/q09_refund_rate.sql`):*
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

#### Q10. How many **duplicate order rows** did you remove?
**Answer:** 3,702 duplicate order rows (all raw rows on order_id before removing test orders) | **Notes:** Alternatives: 3,685 (drop test first), 3,461 (non-test DELIVERED only). Breakdown: 3,477 DELIVERED, 123 REFUNDED, 102 CANCELLED (incl. 17 test dups). Raw exact = 1,133; IST+city = 2,155; ignoring source_system = 3,702.

*Main SQL (`sql/questions/q10_duplicates_raw.sql`):*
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
*Fallback SQL when `data/raw/` is absent (`sql/questions/q10_duplicates_audit.sql`):*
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

#### Q11. How many **raw rows** have timestamps stamped in UTC?
**Answer:** 102,224 raw rows (30.04% of 340,249 raw rows) | **Notes:** Counted on raw rows (including duplicates and test rows) per question wording.

*Main SQL (`sql/questions/q11_utc_rows_raw.sql`):*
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
*Fallback SQL when `data/raw/` is absent (`sql/questions/q11_utc_rows_audit.sql`):*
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

#### Q12. Experiment: how many **night orders per assigned user** did the free-delivery group and the control group place since launch, and what is the % lift?
**Answer:** free_delivery: 0.7467 | control: 0.6501 | Lift: +14.85% (+0.0966/user) | **Notes:** TWO SURPRISES: (1) Conversion to >=1 night order did NOT move significantly (21.53% vs 21.18%, p=0.377) — lift comes from +12.97% order frequency among active night buyers (3.47 vs 3.07); (2) Headline free-delivery policy effect (margin BEFORE fixed store cost, all 42,000 users): -₹12.48/assigned user (95% CI [-₹14.16, -₹10.80], p=5.50e-48). Allocation-dependent view after spreading fixed store cost: -₹19.17/user (95% CI [-₹20.50, -₹17.84]) — overstates impact by -₹6.69/user because per-order allocation mechanically assigns a larger slice of unchanged fixed store cost to the higher-volume treatment arm.

*Main SQL (`sql/questions/q12_experiment_lift.sql`):*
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

---

## 5. Free-Delivery Experiment Readout (All 42,000 Assigned Users, Weeks 9–16)

### 5.1 Core Night Orders Table (ITT & Conditional-on-Ordering Metrics)

| Metric | `free_delivery` (₹0) | `control` (₹25) | Diff (`T − C`) | `% Lift` | `95% CI` (Diff \| `% Lift`) | `p-value` |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| **Night buyer conversion (%)** | 21.53% | 21.18% | **+0.35 pp** | **+1.67%** | [-0.43 pp, +1.14 pp] \| [-2.07%, +5.40%] | `0.3773` |
| **Night orders per assigned user** | 0.7467 | 0.6501 | **+0.0966** | **+14.85%** | [+0.0670, +0.1262] \| [+9.99%, +19.72%] | `1.66e-10` |
| **Night AOV (GMV / order) [Conditional on ordering]** | ₹475.54 | ₹474.54 | **+₹0.99** | **+0.21%** | [-₹4.21, +₹6.19] \| [-0.89%, +1.31%] | `0.7081` |
| **Night variable margin / order (before store cost, Opt A) [Conditional on ordering]** | ₹37.26 | ₹61.99 | **-₹24.73** | **-39.89%** | [-₹25.87, -₹23.59] \| [-41.39%, -38.39%] | `< 1e-300` |
| **Night variable margin / assigned user (before store cost, Opt A)** | ₹27.82 | ₹40.30 | **-₹12.48** | **-30.96%** | [-₹14.16, -₹10.80] \| [-34.36%, -27.56%] | `5.50e-48` |

*Policy effect vs. allocation-dependent view:* The causal free-delivery policy effect is **`-₹12.48/assigned user`** (`95% CI: [-₹14.16, -₹10.80]`) before fixed store cost (Option B: `-₹13.64`, Option C: `-₹12.73`; CUPED Opt A: `-₹12.50`). The allocation-dependent figure after spreading fixed store cost (`-₹19.17/user`, `95% CI: [-₹20.50, -₹17.84]`) is **not** the policy effect because per-order allocation mechanically shifts `-₹6.69/user` of unchanged fixed `₹2,300/store-night` cost onto `free_delivery`. AOV and Margin/Order are **conditional on ordering** (user-clustered SEs across `8,968` active night buyers).

### 5.2 Randomisation & Balance Checks (SMDs Reported As Found)

SRM (`21,098` vs. `20,902`, `χ² = 0.9147`, `p = 0.3389`) and fee compliance (`0` violations) are clean, and all `13` baseline covariates have `|SMD| < 0.05` (`max |SMD| = 0.0306`). **However, balance does NOT cleanly pass hypothesis testing:** `2` covariates differ at `p < 0.01` (`pre_active` `+1.05 pp`, `SMD = +0.0306`, `p = 0.0017`; `tenure_days_at_launch` `-2.95 d`, `SMD = -0.0255`, `p = 0.0088`) and the omnibus F-test rejects strict balance (`F(10, 41,989) = 2.894`, `p = 0.0013`). CUPED adjustment controlling for all baseline covariates changes night variable CM by `< ₹0.02/user` (`-₹12.48` → `-₹12.50`).

| Baseline Covariate (Weeks 1–8) | `free_delivery` | `control` | **SMD** | Welch `p` | Flag |
| --- | ---: | ---: | ---: | ---: | --- |
| City: Bengaluru (share) | 34.39% | 34.06% | **+0.0069** | `0.4784` | \|SMD\| < 0.05 |
| City: Mumbai (share) | 30.27% | 29.92% | **+0.0077** | `0.4311` | \|SMD\| < 0.05 |
| City: Gurugram (share) | 17.67% | 18.17% | **-0.0129** | `0.1853` | \|SMD\| < 0.05 |
| City: Hyderabad (share) | 17.67% | 17.85% | **-0.0048** | `0.6203` | \|SMD\| < 0.05 |
| Account tenure at launch (days since signup) | 253.62 d | 256.57 d | **-0.0255** | `0.0088` | \|SMD\| < 0.05; **p < 0.05** |
| Pre-launch active buyer (Weeks 1-8, share) | 86.82% | 85.77% | **+0.0306** | `0.0017` | \|SMD\| < 0.05; **p < 0.05** |
| Pre-launch delivered orders / user (Weeks 1-8) | 3.4076 | 3.4141 | **-0.0021** | `0.8257` | \|SMD\| < 0.05 |
| Pre-launch gross GMV / user (Weeks 1-8, ₹) | ₹1,961.78 | ₹1,972.91 | **-0.0061** | `0.5337` | \|SMD\| < 0.05 |
| Pre-launch net GMV / user (Weeks 1-8, ₹) | ₹1,925.29 | ₹1,938.37 | **-0.0073** | `0.4574` | \|SMD\| < 0.05 |
| Pre-launch variable CM / user (Weeks 1-8, Opt A, ₹) | ₹331.40 | ₹333.57 | **-0.0068** | `0.4845` | \|SMD\| < 0.05 |
| Pre-launch late-evening (20-24) orders / user | 0.9276 | 0.9379 | **-0.0088** | `0.3665` | \|SMD\| < 0.05 |
| Pre-launch promo (SAVE15) orders / user | 0.6129 | 0.6176 | **-0.0052** | `0.5944` | \|SMD\| < 0.05 |
| Pre-launch refunded GMV / user (Weeks 1-8, ₹) | ₹36.49 | ₹34.54 | **+0.0145** | `0.1363` | \|SMD\| < 0.05 |

### 5.3 Novelty Decay (Weeks 9–16), Clustered Interaction Tests & `S7_w15_16` Sensitivity

![Weekly Novelty Decay Chart](../outputs/exp_weekly_novelty.svg)

Weekly night order lift fell from **`+36.57%`** (`p = 5.61e-17`) in Week 9 to **`-0.03%`** (`95% CI: [-7.50%, +7.44%]`, `p = 0.9940`, **not distinguishable from zero**) in Week 16. User-clustered `treatment × week` regressions (`336,000` user-weeks / `42,000` clusters) strongly reject a flat effect: night orders linear slope **`-0.0034/wk`** (`p = 5.37e-14`; unrestricted categorical Wald `F = 9.61`, `p = 5.40e-12`), and night variable CM slope **`-₹0.15/wk`** (`p = 1.43e-06`; categorical `p = 9.38e-05`). Comparing First 2 weeks (W9–10) vs. Last 2 weeks (W15–16): order lift fell from `+31.90%` (`p = 7.33e-21`) to `+3.67%` (`p = 0.2287`, not distinguishable from zero; paired decay `p = 2.35e-14`, `12.1%` retained), while 2-week variable-margin loss doubled from `-₹1.94` to `-₹4.00/user`. Under `S7_w15_16` (`[ASSUMPTION ABOUT THE FUTURE]`), extrapolating Weeks 15–16 ×4 recovers `+₹337,838.23` vs. the W15–16 status-quo run rate (`-₹320,559.67` total 8-week CM Opt A — still negative).

### 5.4 24-Hour Cannibalisation & Exploratory Subgroups

![24-Hour Cannibalisation Forest Plot](../outputs/exp_24h_cannibalization.svg)

- **24-Hour Cannibalisation:** No daytime cannibalisation was detected (`day_orders` unadjusted `+0.0326`, `p = 0.2752`; late-evening `20–24`: `+0.0131`, `p = 0.2550`). Unadjusted ITT 95% CI rules out cannibalisation above `26.9%`; ruling out cannibalisation above **`9.5%` applies to the CUPED-adjusted estimate only**. Total 24-hour orders grew (`+0.1292`, `p = 0.0001`), **yet total 24-hour variable CM remained significantly negative across ALL three refund rules**: Opt A **`-₹7.47`** (`p = 0.0204`; CUPED `-₹7.14`, `p = 0.0068`), Opt B **`-₹8.77`** (`p = 0.0059`), and Opt C **`-₹7.75`** (`p = 0.0140`).
- **Exploratory Subgroups (`EXPLORATORY` — Not Confirmatory):** Joint `treatment × subgroup` Wald tests showed **no significant heterogeneity** at `α = 0.05` across City (orders `p = 0.3210`, CM `p = 0.6042`), Pre-launch Activity Tier (`p = 0.0767` / `0.1793`), or Signup Cohort (`p = 0.1264` / `0.1931`). Every single one of the `12` exploratory slices lost variable margin (`-₹8.19` to `-₹14.76/user`, all Holm `p <= 0.0003`).

---

## 6. Limitations & Ways This Result Could Be Wrong

1. **Detected baseline covariate imbalance (`pre_active`, `tenure`, omnibus `p = 0.0013`):** CUPED controls for observed covariates (moving night CM from `-₹12.48` to `-₹12.50`), but unobserved imbalance correlated with the assignment quirk cannot be excluded.
2. **Shared-marketplace interference (SUTVA):** Both arms share 16 dark stores and 240 riders; early `free_delivery` volume could have congested control deliveries (exaggerating early lift and subsequent decay).
3. **Novelty decay vs. calendar confounding:** Over an 8-week Oct–Nov window, time-varying elasticity cannot be fully separated from novelty fatigue (though `control` volume edged slightly up `1,659` → `1,761`, supporting treatment-specific decay).
4. **Post-removal backlash is untested:** Comparing always-`₹0` vs. always-`₹25` does not directly measure churn or daytime drop when revoking an existing free-delivery perk.
5. **Conditional-on-ordering selection bias:** Night AOV (`+₹0.99`, `p = 0.7081`) and variable margin/order (`-₹24.73`) mix causal basket effects with buyer/frequency composition.
6. **Two separate untested assumptions in city closures + non-randomised pilot:** `S3`/`S8` separately assume `0%` demand recapture and `0%` daytime spillover; Hyderabad and Gurugram were selected post-hoc. The proposed 4-week pause is a **non-randomised comparison against Bengaluru and Mumbai** (not a direct causal measure), and its `3%` daytime guardrail is an **operational judgment, not a statistical power calculation**.
7. **Cost linearity, 8-week horizon & RCT scope:** Flat `₹2,300/store-night` and linear per-hour rider costs ignore step-function capacity and support overhead; 8 weeks cannot measure long-term LTV; and the RCT identifies `₹0 vs. ₹25` given Night Owl is live, not the causal effect of launching Night Owl itself.

---

## 7. AI Judgment — Where AI Helped, Verification Actually Done & Real Errors Caught

### Where AI Helped
- Accelerated end-to-end engineering across all 7 phases: DuckDB SQL marts, 14 standalone question queries, multi-option D9 sensitivity propagation, `statsmodels` clustered/CUPED regressions, Plotly + vector SVG charts, a Streamlit Community Cloud dashboard (`app/`), and code-backed Markdown/PDF rendering.
- Enforced structural reproducibility: zero edits to `data/raw/`, dynamic reading of `data/processed/cost_sheet.json`, and full test execution without `data/raw/` present.

### How Results Were Verified (Listing Strictly Checks Actually Performed)
- **Independent checks run directly by the analyst (project owner):**
  - Inspected `data/raw/README.md` directly to confirm there was no stated rule for deducting refunds inside margin (establishing D9 Option A headline with Options B & C sensitivities).
  - Independently checked **Q8 night repeat rate**, **Q12 night orders per assigned user**, **margin per user by experiment group**, **weekly lift**, and the **store-night fixed cost total**.
  - Reviewed every phase before commit, challenging causal framing, statistical wording, and counterfactual assumptions.
- **Automated verification checks in this repository (`pytest` suite):**
  - Raw SHA-256 immutability verification (`data/raw/` unchanged) and raw-to-processed row/money conservation within `₹0.01`.
  - Independent pandas/scipy recomputations of Q1–Q12, Phase 4 unit economics & break-even (`not achievable` guard), and Phase 5 ITT/SMD/novelty/24-hour additive identities.
  - Parametrized verification of 8 diverse dashboard filter combinations against completely independent DuckDB queries, empty-selection / 0-row-intersection checks, headless Streamlit `AppTest` smoke test, live `/_stcore/health` `200 ok` probe, and full suite runs simulating absent `data/raw/`.
  - Programmatic PDF page counting (`cfo_memo.pdf == 1` page) and visual page-by-page inspection of both rendered PDFs.

### Real Errors Caught & Corrected
1. **`-₹19.17` vs. `-₹12.48` free-delivery policy framing error (AI framing error caught in human review):** AI initially reported `-₹19.17/assigned user` (after allocated fixed store cost) as the incremental effect of `free_delivery` (and earlier overclaimed free delivery caused `82.1%` of the loss). Because fixed store shift cost (`₹2,300/store-night`) does **not** vary with treatment assignment, per-order cost allocation mechanically shifts `-₹6.69/user` of unchanged fixed store cost onto the higher-volume treatment arm. **Fix:** Reframed all Phase 3–7 docs and dashboard views to lead with `-₹12.48/assigned user` (`95% CI: [-₹14.16, -₹10.80]`, before fixed store cost) and relegated `-₹19.17/user` strictly to an explicitly explained allocation-dependent sensitivity.
2. **Premature `<₹300` basket-floor recommendation (AI analytical error caught in human review):** AI recommended a `<₹300` basket floor based on the blended `-₹2.60/order` pre-store loss, missing that blending mixed `free_delivery` (`-₹14.27/order`) with `control` (`₹25` fee: **`+₹10.83/order` Opt A, `+₹3.74` Opt B, `+₹9.27` Opt C — positive before store cost**). **Fix:** Removed the basket-floor recommendation and added the by-arm `<₹300` breakdown.
3. **Statistical wording overstatements & assumption labeling (caught in human review):** Tightened Week 16 lift from "is zero" to **not distinguishable from zero** (`-0.03%`, `p = 0.9940`), conversion from "failed" to **no conversion effect was detected**, qualified `> 9.5%` cannibalisation exclusion as **applying to the CUPED estimate only** (vs. `> 26.9%` unadjusted), explicitly labeled `0%` demand recapture and `0%` daytime spillover as separate assumptions, added `S7_w15_16` (`[ASSUMPTION ABOUT THE FUTURE]`), and checked Mumbai's post-fee density (`36.70`) directly against its own Option A break-even (`37.14`).
4. **Code & schema defects caught by execution and automated tests:** DuckDB 2.0 `read_csv(..., nullstr=[])` `BinderException` (Phase 2), bare `pytest.exe` missing repo root on `sys.path` (Phase 3), DuckDB correlated-subquery `BinderException` (Phase 4), `csv.DictWriter` heterogeneous fieldnames `ValueError` (Phase 5), and 4 JSON key-name `KeyError`s in `app/streamlit_app.py` caught immediately by headless `AppTest` (Phase 6).

---

## 8. Bonus: Night Users' Day Orders & 4-Week Night Demand Forecast

Built by `src/analyze_bonus.py` from `data/processed/` only (`sql/08_bonus_day_orders.sql`, `sql/09_bonus_night_daily.sql`).

### 8.1 Do night users also order more in the day?

- **Observational (night users chose themselves; not causal):** Night users (`8,968`, at least one night order since launch) changed their day orders by `-0.0019`/user/week (W1–8 `0.4317` → W9–16 `0.4299`), against `+0.0048` for the other `33,032` users. Difference-in-differences: **`-0.0066`/user/week** (`95% CI [-0.0143, +0.0010]`, `p = 0.0889`). No increase in night users' day orders was detected. Caveats: night users are defined by post-launch behaviour, their pre-launch level differed by `+0.0069`/week (`p = 0.1302`), and the fee offer reached both groups. The signup check (42,000 of 42,000 customers signed up on or before 3 Aug 2026) is identical to the main result.
- **Causal (experiment only; measures the ₹0 vs ₹25 fee offer, not the effect of launching night delivery):** Day orders per assigned user over W9–16 were `3.4539` (free_delivery) vs. `3.4213` (control): **`+0.0326` (`+0.95%`), `95% CI [-0.0260, +0.0912]`, `p = 0.2752`** (n = 42,000, zero-order users included). CUPED on pre-launch day orders: `+0.0368` (`95% CI [-0.0086, +0.0822]`, `p = 0.1119`). No day-order effect of the fee offer was detected.

### 8.2 Night demand forecast, next 4 weeks by city

Daily delivered night orders per city (56 days, 2026-09-28 to 2026-11-22). Models were fit on the first 42 days and tested on a 14-day holdout (2026-11-09 to 2026-11-22). Rule: Single model for all cities: lower pooled holdout MAE across all 4 cities x 14 days (pre-specified). **Chosen: Seasonal naive (weekly)** (pooled MAE `9.66` vs. `9.83`; RMSE `13.44` vs. `12.85`; mean 80% coverage `91.1%` vs. `75.0%`). The MAE gap is small, so the choice is close.

> **8 weeks is short history.** The 28-day forecast starts where the data ends (22 November 2026), covering 23 November 2026 to 20 December 2026. Those dates are already past, but no data after the last date is in this repo, so the forecast is NOT checked against actuals.

![Night demand forecast by city](../outputs/bonus_night_forecast.svg)

28-day average orders per store-night with an 80% interval of the 28-day average (from simulated paths; daily bounds are not averaged). Labels compare the interval with break-even: below, straddles, or above. Fee-restored rows are an **ASSUMPTION**; the Weeks 15–16 basis is the main scenario and the 8-week basis a sensitivity.

| City | Current fee mix (forecast) | vs. blended BE A / B / C | ₹25 fee, W15–16 basis (main, ASSUMPTION) | vs. ₹25 BE A / B / C | ₹25 fee, 8-week basis (sensitivity) | vs. ₹25 BE A |
| --- | ---: | --- | ---: | --- | ---: | --- |
| Bengaluru | `43.68` [40.05, 47.38] | 46.57 / 63.70 / 49.49: straddles / below / below | `44.22` [40.55, 47.97] | 37.20 / 47.79 / 39.10: above / straddles / above | `41.43` [37.99, 44.94] | above |
| Mumbai | `39.68` [36.77, 42.64] | 47.91 / 66.31 / 51.02: below / below / below | `38.49` [35.67, 41.37] | 37.14 / 47.51 / 39.01: straddles / below / straddles | `36.35` [33.69, 39.07] | straddles |
| Hyderabad | `20.89` [18.52, 23.24] | 46.32 / 60.28 / 48.81: below / below / below | `20.67` [18.33, 23.00] | 36.35 / 43.09 / 37.64: below / below / below | `19.85` [17.60, 22.09] | below |
| Gurugram | `22.11` [20.51, 23.74] | 48.23 / 66.08 / 51.28: below / below / below | `20.76` [19.26, 22.29] | 37.66 / 48.58 / 39.62: below / below / below | `19.95` [18.50, 21.42] | below |

- **Fee-restored assumption:** Fee-restored orders = control-arm night orders x (city assigned users / city control users) in the reference window, divided by actual orders in that window (the Phase 4 S7 logic), applied as a multiplicative factor to every simulated forecast path. Assumes users who had free delivery behave like the control arm once the ₹25 fee returns (no backlash from losing a perk). Assumes the reference window's control-arm rate holds through the forecast period and is the same shape in every city. The 80% interval reflects forecast uncertainty only, not uncertainty in the fee factor.
- **Reading:** Hyderabad and Gurugram are forecast well below every break-even, with or without the fee. Under the main fee assumption, Bengaluru clears its ₹25-fee Option A break-even, while Mumbai's interval contains it. With only 8 weeks of history, these are planning ranges, not findings.
