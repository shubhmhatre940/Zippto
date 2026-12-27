# Phase 4 — Unit Economics, Break-Even & Closure Scenarios (Zippto Night Owl)

> Generated strictly from `data/processed/` (`sql/04_unit_economics.sql` -> `src/analyze_unit_economics.py` -> `outputs/unit_economics_summary.json` -> `src/render_unit_economics.py`). Reuses Phase 2 margin columns (`cm_headline`, `cm_sens_b`, `cm_sens_c`, `night_store_cost_allocated`) and reads all cost rates dynamically from `data/processed/cost_sheet.json`.

## 1. Executive Conclusion & 3 Key Findings

**Conclusion — Are late-night orders margin-positive? NO.** Since launch (`2026-09-28` to `2026-11-22`, `29,343` night orders across `896` store-nights), Zippto Night Owl loses **-₹21.52/order (-₹631,513.43 total)** under Headline Option A — and remains negative under both refund sensitivities (Option B: **-₹34.44/order**, Option C: **-₹24.36/order**). By contrast, every daytime hour band (`04-08` through `20-24`) is strongly margin-positive in all 4 cities (Day overall: **+₹97.17/order**, +₹14,030,313.76 total).

### 3 Key Findings
1. **Fixed store-night overhead — not variable unit loss — drives the headline deficit, except on `<₹300` baskets:** Night orders earn **+₹48.71/order BEFORE store cost** (Option B: `+₹35.79`, Option C: `+₹45.87`), but actual density (**32.75 orders/store-night**) falls far short of the **47.22 break-even orders/store-night** needed to cover `₹2,300/store-night` (`₹70.23/order`). Meanwhile, small `<₹300` baskets (`21.5%` of night orders) lose **-₹2.60/order even before store cost** — making break-even on `<₹300` orders **not achievable**.
2. **Losses are concentrated in Hyderabad & Gurugram, and organic volume is not ramping up:** Hyderabad (`22.59` orders/store-night, **-₹52.14/order**) and Gurugram (`23.39` orders/store-night, **-₹50.65/order**) require **+105% / +106%** more volume to break even blended, and generate **-₹529,276.12** of the `-₹631,513.43` total night loss (`15 of 16` night stores lose money; only `SBEN01` clears `+₹0.25/order` under Opt A, and `0 of 16` / `0 of 16` under Opts B & C). Weekly density fell from **`35.23` (Week 9)** to **`31.59` (Week 16)**, so organic ramp will not close the gap.
3. **Ending free delivery (causal policy effect `-₹12.48/assigned user`, 95% CI `[-₹14.16, -₹10.80]` before fixed store cost) + closing Hyderabad & Gurugram (`S8`, chosen post-hoc after inspecting city results) turns Night Owl positive ONLY under Options A & C (still negative under Option B), whereas closing hours alone fails if shift cost is fixed:** Free delivery reduces variable night margin before fixed store cost by **-₹12.48/assigned user** (`95% CI: [-₹14.16, -₹10.80]`, Welch `p = 5.50e-48`) — the allocation-dependent view after spreading fixed store cost (`-₹19.17/user`, `95% CI: [-₹20.50, -₹17.84]`) is **not** used as the policy effect because per-order allocation mechanically shifts `-₹6.69/user` of unchanged fixed `₹2,300/store-night` cost onto the higher-volume treatment arm. Combining the causal `₹25`-fee shift with closing Hyderabad & Gurugram assuming `0%` demand recapture (**`[ASSUMPTION]`**, and cities selected **post-hoc after looking at city results**) in `S8` yields **+₹69,344.46 (+₹3.90/order)** under Option A and **+₹16,110.15** under Option C, but remains **negative under Option B (`-₹172,629.68`)**. Meanwhile, closing `03:00–03:59` under the literal flat `₹2,300` shift cost (`S5a`) **worsens** P&L by **-₹145,905.62** because hour `03:00` still earns `+₹49.24/order` before store cost — hour closure helps only under the **[ASSUMPTION]** of pro-rata hourly store-cost savings (`S5b`/`S6b`).

## 2. Night vs Day Unit Economics Waterfall (Table & Chart)

![Night vs Day Per-Order Unit Economics Waterfall](../outputs/waterfall_night_vs_day.svg)

*(Interactive Plotly version: [waterfall_night_vs_day.html](../outputs/waterfall_night_vs_day.html); CSV: [ue_waterfall_night_day.csv](../outputs/ue_waterfall_night_day.csv).)*

| Waterfall Component (₹ / Order) | Night (00:00–03:59) | Day (06:00–23:59) | Night − Day Gap |
| --- | --- | --- | --- |
| Delivered Orders (Since Launch) | 29,343 | 144,383 | — |
| **1. GMV (Gross Order Value)** | ₹475.08 | ₹575.30 | -₹100.22 |
| **2. Less: Discount** | -₹10.84 | -₹11.73 | +₹0.89 |
| Less: COGS (78% of GMV − Discount) | -₹362.11 | -₹439.58 | +₹77.47 |
| **3. 22% Gross Margin on Goods** | ₹102.13 | ₹123.99 | -₹21.86 |
| **4. Plus: Delivery Fee Revenue** | +₹11.58 | +₹15.00 | -₹3.42 |
| **5. Net Revenue** | **₹113.71** | **₹138.99** | **-₹25.28** |
| **6. Less: Rider Cost** | -₹58.00 | -₹34.81 | -₹23.19 |
| **7. Less: Packaging Cost (`₹7`)** | -₹7.00 | -₹7.00 | ₹0.00 |
| **Margin Before Night Store Cost (Opt A)** | **+₹48.71** | **+₹97.17** | **-₹48.46** |
| **8. Less: Night Store Cost (Spread by Store-Night)** | -₹70.23 | ₹0.00 | -₹70.23 |
| **9. Contribution Margin / Order — Headline (Opt A)** | **-₹21.52** | **+₹97.17** | **-₹118.69** |
| Total Contribution Margin (Headline Opt A) | -₹631,513.43 | +₹14,030,313.76 | — |
| *Sensitivity B (−100% Refunded GMV: Night −₹12.92 / Day −₹10.42)* | -₹34.44 | +₹86.76 | -₹121.20 |
| *Sensitivity C (22% Margin on GMV − Refund − Discount)* | -₹24.36 | +₹94.88 | -₹119.24 |

## 3. Contribution Margin per Order by Hour Band × City (Since Launch)

**Are night orders (`00-04` IST) margin-positive?** **No** after store cost across all 4 cities and overall (Option A: `No`, Option B: `No`, Option C: `No`). Before store cost: **Yes** (positive variable margin in all 4 cities). *(Note: band `04-08` has 0 orders during `04:00–05:59` closure and reflects `06:00–07:59` orders.)*

| Hour Band (IST) | Orders | Bengaluru (A) | Mumbai (A) | Gurugram (A) | Hyderabad (A) | ALL Cities (A) | ALL Pre-Store (A) | ALL (Opt B) | ALL (Opt C) | Margin Positive? (A/B/C) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **`00-04`** | 29,343 | -₹1.77 | -₹9.41 | -₹50.65 | -₹52.14 | **-₹21.52** | +₹48.71 | -₹34.44 | -₹24.36 | **No** |
| `04-08` | 4,329 | +₹100.88 | +₹96.56 | +₹95.82 | +₹99.90 | **+₹98.44** | +₹98.44 | +₹88.95 | +₹96.36 | **Yes** |
| `08-12` | 26,216 | +₹97.19 | +₹97.80 | +₹98.52 | +₹96.47 | **+₹97.48** | +₹97.48 | +₹86.50 | +₹95.06 | **Yes** |
| `12-16` | 30,504 | +₹99.62 | +₹98.52 | +₹98.96 | +₹98.05 | **+₹98.88** | +₹98.88 | +₹88.07 | +₹96.50 | **Yes** |
| `16-20` | 43,957 | +₹96.97 | +₹97.32 | +₹98.29 | +₹97.89 | **+₹97.48** | +₹97.48 | +₹87.32 | +₹95.24 | **Yes** |
| `20-24` | 39,377 | +₹94.44 | +₹95.52 | +₹95.43 | +₹95.72 | **+₹95.17** | +₹95.17 | +₹85.05 | +₹92.95 | **Yes** |

*(Full 30-row Hour Band × City matrix including per-city pre-store and B/C values is saved in [ue_by_hour_band_city.csv](../outputs/ue_by_hour_band_city.csv).)*

## 4. Margin Before & After Store Cost Across Operational Cuts (Night Since Launch)

### 4.1 By City (4 Night-Enabled Stores × 56 Nights = 224 Store-Nights Each)

| City | Orders | Ord/Store-Night | AOV | CM Pre-Store (A) | Store Cost/Ord | CM After Store (A) | CM After (B) | CM After (C) | Total Pre-Store (A) | Total After Store (A) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hyderabad | 5,061 | 22.59 | ₹478.21 | +₹49.65 | ₹101.80 | **-₹52.14** | -₹63.64 | -₹54.67 | +₹251,303.83 | -₹263,896.17 |
| Gurugram | 5,239 | 23.39 | ₹471.39 | +₹47.68 | ₹98.34 | **-₹50.65** | -₹63.53 | -₹53.49 | +₹249,820.05 | -₹265,379.95 |
| Mumbai | 8,973 | 40.06 | ₹472.94 | +₹48.01 | ₹57.42 | **-₹9.41** | -₹22.73 | -₹12.34 | +₹430,778.42 | -₹84,421.58 |
| Bengaluru | 10,070 | 44.96 | ₹477.32 | +₹49.39 | ₹51.16 | **-₹1.77** | -₹15.06 | -₹4.69 | +₹497,384.28 | -₹17,815.72 |

### 4.2 By Store (All 16 Night-Enabled Stores, Ranked Worst to Best)

| Store | City | Orders | Ord/Night (Min–Max) | AOV | Pre-Store (A) | Store Cost/Ord | After Store (A) | After (B) | After (C) | Total CM (A) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `SHYD02` | Hyderabad | 1,240 | 22.14 (14–33) | ₹479.11 | +₹49.82 | ₹103.87 | **-₹54.05** | -₹63.37 | -₹56.10 | -₹67,020.58 |
| `SHYD00` | Hyderabad | 1,260 | 22.50 (15–34) | ₹469.46 | +₹48.40 | ₹102.22 | **-₹53.82** | -₹63.21 | -₹55.89 | -₹67,813.49 |
| `SGUR00` | Gurugram | 1,269 | 22.66 (14–33) | ₹473.84 | +₹48.37 | ₹101.50 | **-₹53.13** | -₹65.50 | -₹55.85 | -₹67,416.63 |
| `SHYD01` | Hyderabad | 1,263 | 22.55 (12–33) | ₹477.93 | +₹49.67 | ₹101.98 | **-₹52.31** | -₹63.14 | -₹54.69 | -₹66,070.15 |
| `SGUR01` | Gurugram | 1,340 | 23.93 (12–33) | ₹464.15 | +₹45.79 | ₹96.12 | **-₹50.33** | -₹61.42 | -₹52.77 | -₹67,436.82 |
| `SGUR03` | Gurugram | 1,322 | 23.61 (13–31) | ₹469.89 | +₹47.28 | ₹97.43 | **-₹50.14** | -₹64.60 | -₹53.33 | -₹66,291.66 |
| `SGUR02` | Gurugram | 1,308 | 23.36 (10–35) | ₹477.96 | +₹49.36 | ₹98.47 | **-₹49.11** | -₹62.70 | -₹52.10 | -₹64,234.84 |
| `SHYD03` | Hyderabad | 1,298 | 23.18 (13–34) | ₹486.12 | +₹50.70 | ₹99.23 | **-₹48.53** | -₹64.82 | -₹52.11 | -₹62,991.95 |
| `SMUM03` | Mumbai | 2,245 | 40.09 (30–55) | ₹462.40 | +₹45.76 | ₹57.37 | **-₹11.61** | -₹24.87 | -₹14.53 | -₹26,060.90 |
| `SMUM00` | Mumbai | 2,169 | 38.73 (26–52) | ₹479.48 | +₹49.32 | ₹59.38 | **-₹10.07** | -₹23.52 | -₹13.02 | -₹21,832.70 |
| `SMUM01` | Mumbai | 2,248 | 40.14 (24–54) | ₹469.55 | +₹47.51 | ₹57.30 | **-₹9.78** | -₹22.70 | -₹12.62 | -₹21,989.74 |
| `SMUM02` | Mumbai | 2,311 | 41.27 (21–61) | ₹480.34 | +₹49.44 | ₹55.73 | **-₹6.29** | -₹19.94 | -₹9.29 | -₹14,538.25 |
| `SBEN02` | Bengaluru | 2,494 | 44.54 (24–66) | ₹475.77 | +₹48.90 | ₹51.64 | **-₹2.75** | -₹15.66 | -₹5.59 | -₹6,855.60 |
| `SBEN00` | Bengaluru | 2,517 | 44.95 (33–57) | ₹472.90 | +₹48.81 | ₹51.17 | **-₹2.36** | -₹15.16 | -₹5.18 | -₹5,952.62 |
| `SBEN03` | Bengaluru | 2,471 | 44.13 (28–64) | ₹478.32 | +₹49.84 | ₹52.12 | **-₹2.28** | -₹16.77 | -₹5.47 | -₹5,644.12 |
| `SBEN01` | Bengaluru | 2,588 | 46.21 (26–63) | ₹482.17 | +₹50.01 | ₹49.77 | **+₹0.25** | -₹12.73 | -₹2.61 | +₹636.62 |

### 4.3 By Night Hour (`00:00`–`03:59` IST)

| Hour (IST) | Orders | Share | AOV | On-Time % | Refund % | CM Pre-Store (A) | Alloc Store Cost | CM After Store (A) | Total Pre-Store CM (A) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `00:00-00:59` | 12,281 | 41.85% | ₹475.64 | 80.93% | 2.80% | **+₹48.85** | ₹70.09 | -₹21.24 | +₹599,957.61 |
| `01:00-01:59` | 8,796 | 29.98% | ₹473.46 | 80.12% | 2.47% | **+₹48.20** | ₹70.04 | -₹21.84 | +₹423,932.93 |
| `02:00-02:59` | 5,303 | 18.07% | ₹475.11 | 79.37% | 2.65% | **+₹48.93** | ₹70.49 | -₹21.55 | +₹259,490.41 |
| `03:00-03:59` | 2,963 | 10.10% | ₹477.45 | 80.02% | 3.26% | **+₹49.24** | ₹70.92 | -₹21.68 | +₹145,905.62 |

Demand drops steeply across the night (`41.9%` in hour `00` down to `10.1%` in hour `03`), yet **every single hour generates positive variable margin before store cost (`+₹48.20` to `+₹49.24/order` Opt A; `+₹33.70` to `+₹36.51/order` Opt B)**.

### 4.4 Weekly Trend (Weeks 9–16) & Day-of-Week Stability

| Week | Dates | Orders | Ord/Store-Night | AOV | Pre-Store (A) | Store Cost/Ord | After Store (A) | Total CM (A) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Week 9 | 2026-09-28 .. 2026-10-04 | 3,946 | 35.23 | ₹468.94 | +₹46.32 | ₹65.28 | -₹18.96 | -₹74,807.40 |
| Week 10 | 2026-10-05 .. 2026-10-11 | 3,766 | 33.63 | ₹480.76 | +₹49.31 | ₹68.40 | -₹19.09 | -₹71,907.15 |
| Week 11 | 2026-10-12 .. 2026-10-18 | 3,791 | 33.85 | ₹473.86 | +₹48.53 | ₹67.95 | -₹19.42 | -₹73,619.05 |
| Week 12 | 2026-10-19 .. 2026-10-25 | 3,560 | 31.79 | ₹473.79 | +₹48.54 | ₹72.36 | -₹23.82 | -₹84,807.77 |
| Week 13 | 2026-10-26 .. 2026-11-01 | 3,538 | 31.59 | ₹475.65 | +₹49.09 | ₹72.81 | -₹23.72 | -₹83,929.25 |
| Week 14 | 2026-11-02 .. 2026-11-08 | 3,637 | 32.47 | ₹477.81 | +₹49.42 | ₹70.83 | -₹21.40 | -₹77,843.32 |
| Week 15 | 2026-11-09 .. 2026-11-15 | 3,567 | 31.85 | ₹472.87 | +₹48.62 | ₹72.22 | -₹23.60 | -₹84,179.62 |
| Week 16 | 2026-11-16 .. 2026-11-22 | 3,538 | 31.59 | ₹477.31 | +₹50.08 | ₹72.81 | -₹22.73 | -₹80,419.86 |

**Day-of-week pattern (orders/store-night & Opt A CM/order):** Mon `32.3` (-₹21.90), Tue `33.1` (-₹22.30), Wed `33.7` (-₹19.64), Thu `31.8` (-₹23.63), Fri `32.9` (-₹20.63), Sat `32.5` (-₹22.19), Sun `32.9` (-₹20.49) — flat across all 7 days (no weekend surge that lifts stores to break-even).

### 4.5 Experiment Arm × City (`control` ₹25 Fee vs `free_delivery` ₹0 Fee) & Basket/Promo Cuts

| City | Experiment Arm | Orders | Deliv Fee | Pre-Store (A) | Alloc Store Cost | After Store (A) | After (B) | After (C) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bengaluru | `control` | 4,731 | ₹25.00 | +₹61.83 | ₹51.25 | **+₹10.58** | -₹3.11 | +₹7.57 |
| Bengaluru | `free_delivery` | 5,339 | ₹0.00 | +₹38.37 | ₹51.09 | **-₹12.72** | -₹25.64 | -₹15.56 |
| Gurugram | `control` | 2,385 | ₹25.00 | +₹61.08 | ₹98.22 | **-₹37.14** | -₹50.87 | -₹40.16 |
| Gurugram | `free_delivery` | 2,854 | ₹0.00 | +₹36.49 | ₹98.44 | **-₹61.95** | -₹74.11 | -₹64.62 |
| Hyderabad | `control` | 2,406 | ₹25.00 | +₹63.28 | ₹101.52 | **-₹38.24** | -₹48.14 | -₹40.42 |
| Hyderabad | `free_delivery` | 2,655 | ₹0.00 | +₹37.31 | ₹102.05 | **-₹64.74** | -₹77.69 | -₹67.59 |
| Mumbai | `control` | 4,067 | ₹25.00 | +₹61.93 | ₹57.63 | **+₹4.31** | -₹9.21 | +₹1.33 |
| Mumbai | `free_delivery` | 4,906 | ₹0.00 | +₹36.47 | ₹57.24 | **-₹20.78** | -₹33.94 | -₹23.67 |

**Free-delivery causal policy effect (all 42,000 assigned users):** **-₹12.48/assigned user** (`95% CI: [-₹14.16, -₹10.80]`, Welch `t = -14.57`, `p = 5.50e-48`) measured on variable margin **before fixed store cost** (`free_delivery +₹27.82` vs `control +₹40.30`). *Allocation-dependent view (after spreading fixed store cost):* `-₹19.17/assigned user` (`95% CI: [-₹20.50, -₹17.84]`) — shown only for reconciliation because fixed store shift cost (`₹2,300/store-night`) does not change with treatment; per-order allocation mechanically assigns `-₹6.69/user` of unchanged fixed store cost to the higher-volume `free_delivery` arm.

**Night basket-size economics (note `<₹300` has negative margin BEFORE store cost -> break-even is `not achievable`):**

| GMV Bucket | Orders | Share | Avg GMV | Pre-Store (A) | Pre-Store (B) | After Store (A) | Break-Even Ord/Night (A) | Break-Even Ord/Night (B) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `₹<300` | 6,301 | 21.47% | ₹237.49 | **-₹2.60** | -₹9.31 | -₹73.08 | not achievable | not achievable |
| `₹300-449` | 9,631 | 32.82% | ₹373.85 | **+₹26.60** | +₹16.02 | -₹43.71 | 86.47 | 143.57 |
| `₹450-599` | 6,661 | 22.70% | ₹517.75 | **+₹57.47** | +₹43.45 | -₹12.55 | 40.02 | 52.93 |
| `₹600-799` | 4,279 | 14.58% | ₹683.56 | **+₹94.10** | +₹75.58 | +₹24.18 | 24.44 | 30.43 |
| `₹800+` | 2,471 | 8.42% | ₹999.40 | **+₹163.49** | +₹138.33 | +₹93.12 | 14.07 | 16.63 |

**Promo `NIGHT15` impact:** Used on `5,317` night orders (`18.1%`, avg discount `₹59.82`), reducing pre-store margin from `+₹51.21` (`NONE`) to `+₹37.41` (`NIGHT15`), with **no higher AOV** (`₹472.33` vs `₹475.68`).

## 5. Break-Even Orders per Store-Night by City

Break-even formula: `fixed_night_store_cost (₹2,300) / cm_before_store_per_order`. Whenever `cm_before_store <= 0`, break-even is reported as **`not achievable`** (as seen in the `<₹300` basket bucket above).

> **IMPORTANT — ASSUMPTIONS VS FINDINGS:** The `Break-Even Delivery Fee` and `Break-Even AOV` columns below are **[ASSUMPTION — NOT A FINDING]** mechanical calculations holding current blended store-night order volume constant. **Break-even delivery fee explicitly ignores lost demand from raising the delivery fee** (in the randomized experiment, charging `₹25` vs `₹0` reduced night orders per assigned user by `-12.93%`).

| City | Fee Regime | Actual Ord/SN (Blended) | Pre-Store CM (A) | Break-Even Ord/SN (A) | Gap (A) | Growth Needed (A) | Break-Even (B) | Break-Even (C) | Break-Even Fee (A)* [ASSUMPTION] | Break-Even AOV (A)* [ASSUMPTION] |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bengaluru | `blended` | 44.96 | +₹49.39 | **46.57** | +1.61 | +3.6% | 63.70 | 49.49 | ₹13.51* | ₹485.55* |
| Bengaluru | `control` | 44.96 | +₹61.83 | **37.20** | -7.76 | -17.3% | 47.79 | 39.10 | ₹14.33* | ₹424.02* |
| Bengaluru | `free_delivery` | 44.96 | +₹38.37 | **59.94** | +14.98 | +33.3% | 90.38 | 64.74 | ₹12.79* | ₹540.04* |
| Gurugram | `blended` | 23.39 | +₹47.68 | **48.23** | +24.84 | +106.2% | 66.08 | 51.28 | ₹62.04* | ₹707.10* |
| Gurugram | `control` | 23.39 | +₹61.08 | **37.66** | +14.27 | +61.0% | 48.58 | 39.62 | ₹62.26* | ₹643.97* |
| Gurugram | `free_delivery` | 23.39 | +₹36.49 | **63.03** | +39.64 | +169.5% | 94.53 | 68.01 | ₹61.85* | ₹759.82* |
| Hyderabad | `blended` | 22.59 | +₹49.65 | **46.32** | +23.73 | +105.0% | 60.28 | 48.81 | ₹64.03* | ₹720.84* |
| Hyderabad | `control` | 22.59 | +₹63.28 | **36.35** | +13.76 | +60.9% | 43.09 | 37.64 | ₹63.52* | ₹660.13* |
| Hyderabad | `free_delivery` | 22.59 | +₹37.31 | **61.65** | +39.06 | +172.9% | 94.41 | 66.74 | ₹64.49* | ₹775.81* |
| Mumbai | `blended` | 40.06 | +₹48.01 | **47.91** | +7.85 | +19.6% | 66.31 | 51.02 | ₹20.74* | ₹516.70* |
| Mumbai | `control` | 40.06 | +₹61.93 | **37.14** | -2.92 | -7.3% | 47.51 | 39.01 | ₹20.48* | ₹453.23* |
| Mumbai | `free_delivery` | 40.06 | +₹36.47 | **63.07** | +23.01 | +57.4% | 98.68 | 68.51 | ₹20.95* | ₹569.30* |
| **ALL** | `blended` | 32.75 | +₹48.71 | **47.22** | +14.47 | +44.2% | 64.26 | 50.14 | ₹33.10* | ₹575.19* |
| **ALL** | `control` | 32.75 | +₹61.99 | **37.11** | +4.36 | +13.3% | 46.93 | 38.90 | ₹33.25* | ₹512.91* |
| **ALL** | `free_delivery` | 32.75 | +₹37.26 | **61.73** | +28.98 | +88.5% | 94.28 | 66.80 | ₹32.97* | ₹628.87* |

*`*` **[ASSUMPTION — NOT A FINDING]:** Mechanical break-even delivery fee and AOV hold store-night volume constant; **break-even delivery fee ignores lost demand from higher fees**.*

## 6. Detailed Counterfactual Scenarios: Closing Weak Stores, Weak Hours & Pricing Levers

> **Labeling Discipline (Findings vs Assumptions):** Only `S0` (baseline), `S5a`/`S6a` (literal flat shift cost from `cost_sheet.json`), and `S7` (randomized `control`-arm scaling) avoid recapture/cost-scaling assumptions. **Every demand-recapture rate — including `0%` demand recapture in `S1`, `S2`, `S3`, `S4a`, and `S8`, as well as `50%`/`75%` in `S4b`/`S4c` — is an `[ASSUMPTION]`, NOT observed.** Likewise, **pro-rata hourly store cost savings (`S5b`, `S6b`: `₹575/store-hour`)** is an **`[ASSUMPTION]`**, NOT a finding, and **`S8` was chosen post-hoc after inspecting city-level results** (positive only under Options A & C; negative under Option B).

| Code | Scenario | Basis (Finding vs Assumption) | Orders | Store Cost Saved | New Total CM (A) | P&L Delta vs Base (A) | New CM/Ord (A) | New Total CM (B) | New Total CM (C) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **S0** | Baseline (Status Quo: 16 stores, 00:00-03:59, 50/50 experiment) | `Observed` | 29,343 | ₹0.00 | **-₹631,513.43** | **₹0.00** | -₹21.52 | -₹1,010,511.71 | -₹714,893.05 |
| **S1** | Close Hyderabad night ops (4 stores; 0% recapture [ASSUMPTION]) | `ASSUMPTION (0% demand recapture)` | 24,282 | ₹515,200.00 | **-₹367,617.26** | **+₹263,896.17** | -₹15.14 | -₹688,414.44 | -₹438,192.63 |
| **S2** | Close Gurugram night ops (4 stores; 0% recapture [ASSUMPTION]) | `ASSUMPTION (0% demand recapture)` | 24,104 | ₹515,200.00 | **-₹366,133.48** | **+₹265,379.95** | -₹15.19 | -₹677,668.35 | -₹434,671.15 |
| **S3** | Close Hyderabad + Gurugram night ops (8 stores; keep Bengaluru + Mumbai; 0% recapture [ASSUMPTION]) | `ASSUMPTION (0% demand recapture)` | 19,043 | ₹1,030,400.00 | **-₹102,237.30** | **+₹529,276.13** | -₹5.37 | -₹355,571.07 | -₹157,970.73 |
| **S4a** | Consolidate HYD & GGN 4->2 night hubs (close 4 stores; 0% recapture) | `ASSUMPTION (demand recapture)` | 24,234 | ₹515,200.00 | **-₹361,825.91** | **+₹269,687.52** | -₹14.93 | -₹686,867.48 | -₹433,335.06 |
| **S4b** | Consolidate HYD & GGN 4->2 night hubs (close 4 stores; 50% recapture) | `ASSUMPTION (demand recapture)` | 26,788 | ₹515,200.00 | **-₹239,069.67** | **+₹392,443.76** | -₹8.92 | -₹591,089.60 | -₹316,514.06 |
| **S4c** | Consolidate HYD & GGN 4->2 night hubs (close 4 stores; 75% recapture) | `ASSUMPTION (demand recapture)` | 28,066 | ₹515,200.00 | **-₹177,691.55** | **+₹453,821.88** | -₹6.33 | -₹543,200.65 | -₹258,103.55 |
| **S5a** | Close hour 03:00-03:59 IST (operate 00:00-02:59) — fixed ₹2,300 shift cost (₹0 store cost saved) | `Observed (fixed shift cost)` | 26,380 | ₹0.00 | **-₹777,419.05** | **-₹145,905.62** | -₹29.47 | -₹1,110,353.17 | -₹850,664.56 |
| **S5b** | Close hour 03:00-03:59 IST (operate 00:00-02:59) — pro-rata hourly store cost savings (₹575/store-hr) | `ASSUMPTION (hourly cost savings)` | 26,380 | ₹515,200.00 | **-₹262,219.05** | **+₹369,294.38** | -₹9.94 | -₹595,153.17 | -₹335,464.56 |
| **S6a** | Close hours 02:00-03:59 IST (operate 00:00-01:59) — fixed ₹2,300 shift cost (₹0 store cost saved) | `Observed (fixed shift cost)` | 21,077 | ₹0.00 | **-₹1,036,909.46** | **-₹405,396.03** | -₹49.20 | -₹1,303,188.09 | -₹1,095,490.76 |
| **S6b** | Close hours 02:00-03:59 IST (operate 00:00-01:59) — pro-rata hourly store cost savings (₹575/store-hr) | `ASSUMPTION (hourly cost savings)` | 21,077 | ₹1,030,400.00 | **-₹6,509.46** | **+₹625,003.97** | -₹0.31 | -₹272,788.09 | -₹65,090.76 |
| **S7** | End free_delivery experiment (₹25 night fee for all users, all 4 cities — 8-week average) | `Causal (RCT counterfactual — 8-week avg)` | 27,309 | ₹0.00 | **-₹368,028.92** | **+₹263,484.51** | -₹13.48 | -₹722,540.01 | -₹446,021.36 |
| **S7_w15_16** | S7 sensitivity (Weeks 15-16 x4 run rate): End free_delivery [ASSUMPTION ABOUT THE FUTURE] | `ASSUMPTION about the future (Weeks 15-16 run rate)` | 27,912 | ₹0.00 | **-₹320,559.67** | **+₹310,953.75** | -₹11.48 | -₹699,428.43 | -₹403,910.80 |
| **S8** | Combined: End free_delivery (₹25 fee) + Close HYD & GGN (BLR & MUM only; 0% recapture [ASSUMPTION], post-hoc city selection) | `Causal RCT + ASSUMPTION (0% recapture; post-hoc city selection)` | 17,773 | ₹1,030,400.00 | **+₹69,344.46** | **+₹700,857.89** | +₹3.90 | -₹172,629.68 | +₹16,110.15 |

### Key Scenario Takeaways
- **Closing weak cities (`S1`–`S3`, `[ASSUMPTION]` 0% demand recapture — NOT observed):** Closing Hyderabad (`S1`) improves Option A P&L by **+₹263,896.17**; closing Gurugram (`S2`) by **+₹265,379.95**; closing both (`S3`) cuts Night Owl's headline loss by `83.8%` (**+₹529,276.13**, leaving `-₹102,237.30` across Bengaluru & Mumbai) — assuming 0% recapture or daytime spillover.
- **Consolidating Hyderabad & Gurugram `4 -> 2` night hubs (`S4a`–`S4c`, [ASSUMPTION] demand recapture):** Even at an aggressive **`75%` assumed demand recapture** (`S4c`, NOT a finding), total night CM remains negative (**-₹177,691.55** Opt A; **-₹543,200.65** Opt B) unless pricing (`₹25` fee) also changes.
- **Closing weak hours (`S5a/b`, `S6a/b`):** Under the literal `cost_sheet.json` flat shift cost (`S5a`, `S6a`), closing `03:00` or `02:00–03:59` **destroys value** (**-₹145,905.62** / **-₹405,396.03**) because those hours contribute positive variable margin. Only under the **[ASSUMPTION]** of pro-rata hourly store cost savings (`₹575/store-hr`) would closing `02:00–03:59` (`S6b`) bring overall Night Owl near break-even (**-₹6,509.46** Opt A).
- **Ending `free_delivery` (`S7`, Causal RCT 8-week average) & `S7_w15_16` (`[ASSUMPTION ABOUT THE FUTURE]`):** Moving all users to the `₹25` night fee using the 8-week average order drop (`S7`: `-12.93%` / `-2,034` orders) improves P&L by **+₹263,484.51** (consistent with the causal policy effect of `-₹12.48/assigned user` before fixed store cost across `42,000` users). However, Phase 5 shows the free-delivery lift faded over time and by Week 16 was **not distinguishable from zero** (`-0.03%`, `p = 0.9940`). Under sensitivity `S7_w15_16` (**`[ASSUMPTION ABOUT THE FUTURE]`**, extrapolating Weeks 15–16 `control` rates `×4` to an 8-week future run rate), total 8-week Night CM improves to **-₹320,559.67** (`-₹11.48/order` Opt A; `-₹699,428.43` Opt B; `-₹403,910.80` Opt C) — still negative across all 4 cities without city/basket changes. Combining `S7` with closing Hyderabad & Gurugram (`S8`, **assuming `0%` demand recapture** and **0% daytime spillover** as separate assumptions, and **chosen post-hoc after looking at city results**) is **sensitive to assumptions, thin under Option C (`+₹16,110.15`, `+₹0.91/order`), positive under Option A (`+₹69,344.46`, `+₹3.90/order`), and remains NEGATIVE under Option B (`-₹172,629.68`, `-₹9.71/order`)** — note also that the blended `<₹300` pre-store loss (`-₹2.60/order`) mixes both arms: under the `₹25` fee (`control`), `<₹300` orders are positive before store cost (`+₹10.83/order` Opt A, `+₹3.74` Opt B, `+₹9.27` Opt C), whereas under `free_delivery` (`₹0` fee) they lose `-₹14.27/order` Opt A.

