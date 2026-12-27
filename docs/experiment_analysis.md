# Phase 5 — Free-Delivery Experiment Evaluation, Novelty & 24-Hour Cannibalisation

> Generated strictly from `data/processed/` (`sql/05_experiment_analysis.sql` -> `src/analyze_experiment.py` -> `outputs/experiment_deep_dive.json` -> `src/render_experiment.py`). Scope: all `42,000` assigned users (`21,098` `free_delivery` vs `20,902` `control`), `29,343` since-launch delivered night orders (`2026-09-28` to `2026-11-22`, Weeks 9–16), reusing Phase 2 margin columns and `data/processed/cost_sheet.json`.

## 1. Core Night Orders Experiment Table (Since Launch, Weeks 9–16)

**Estimand discipline:** Conversion, Orders per assigned user, and Variable margin per assigned user are unconditional **Intent-to-Treat (ITT)** estimates across all `42,000` assigned users (including all `33,032` users with zero night orders). **AOV and Margin per order are explicitly conditional on ordering** (`29,343` delivered night orders, with SEs clustered by `customer_id` across `8,968` ordering users) and therefore mix direct pricing effects with any composition/frequency shift in who orders.

| Metric | `free_delivery` (₹0) | `control` (₹25) | Difference (`T − C`) | `% Lift` | `95% CI` (Diff \| `% Lift`) | `p-value` |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| **Night buyer conversion (%)** | 21.53% | 21.18% | **+0.35 pp** | **+1.67%** | [-0.43 pp, +1.14 pp] \| [-2.07%, +5.40%] | `0.3773` |
| **Night orders per assigned user** | 0.7467 | 0.6501 | **+0.0966** | **+14.85%** | [+0.0670, +0.1262] \| [+9.99%, +19.72%] | `1.66e-10` |
| **Night AOV (GMV / order) [Conditional on ordering]** | ₹475.54 | ₹474.54 | **+₹0.99** | **+0.21%** | [-₹4.21, +₹6.19] \| [-0.89%, +1.31%] | `0.7081` |
| **Night variable margin / order (before store cost, Opt A) [Conditional on ordering]** | ₹37.26 | ₹61.99 | **-₹24.73** | **-39.89%** | [-₹25.87, -₹23.59] \| [-41.39%, -38.39%] | `< 1e-300` |
| **Night variable margin / assigned user (before store cost, Opt A)** | ₹27.82 | ₹40.30 | **-₹12.48** | **-30.96%** | [-₹14.16, -₹10.80] \| [-34.36%, -27.56%] | `5.50e-48` |

*Core table notes:* (1) The headline free-delivery policy effect is **`-₹12.48/assigned user`** (`95% CI: [-₹14.16, -₹10.80]`, `p = 5.50e-48`) measured on **variable margin before fixed night store cost**, because fixed store-night shift cost (`₹2,300/store-night`) does not change with treatment assignment. (2) Adjusting for baseline covariates via CUPED (including the slightly imbalanced `pre_active` and `tenure` covariates below) leaves all three ITT results virtually unchanged: conversion `+0.35 pp` (`p = 0.3805`), night orders `+0.0969` (`p = 1.51e-10`), and night variable margin `-₹12.50/user` (`p = 3.65e-48`).

### 1.1 Companion Sensitivities (D9 Options B & C, Active-Buyer Frequency & Allocation-Dependent View)

| Metric / Sensitivity | `free_delivery` | `control` | Difference (`T − C`) | `% Lift` | `95% CI` (Diff) | `p-value` |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| Night orders per active night buyer [Conditional on ordering] | 3.4685 | 3.0703 | +0.3982 | +12.97% | [+0.3291, +0.4674] | `2.17e-29` |
| Night variable margin / order (Opt B: -100% refund) [Conditional on ordering] | ₹24.40 | ₹49.01 | -₹24.61 | -50.22% | [-₹26.54, -₹22.68] | `2.21e-137` |
| Night variable margin / order (Opt C: 22% net GMV) [Conditional on ordering] | ₹34.43 | ₹59.13 | -₹24.70 | -41.77% | [-₹25.86, -₹23.54] | `< 1e-300` |
| Night variable margin / assigned user (Opt B: -100% refund) | ₹18.22 | ₹31.86 | -₹13.64 | -42.82% | [-₹15.38, -₹11.90] | `3.45e-53` |
| Night variable margin / assigned user (Opt C: 22% net GMV) | ₹25.71 | ₹38.44 | -₹12.73 | -33.13% | [-₹14.35, -₹11.12] | `7.31e-54` |
| Night margin / order AFTER allocated store cost (Opt A) [Conditional; allocation-dependent] | -₹32.91 | -₹8.31 | -₹24.60 | -295.84% | [-₹26.17, -₹23.03] | `6.64e-207` |
| Night margin / assigned user AFTER allocated store cost (Opt A) [Allocation-dependent view] | -₹24.58 | -₹5.41 | -₹19.17 | -354.64% | [-₹20.50, -₹17.84] | `4.88e-174` |

*Allocation-dependent clarification:* Spreading fixed night store cost per order shows `-₹19.17/assigned user` (`95% CI: [-₹20.50, -₹17.84]`), which is **not** the policy effect because per-order allocation mechanically shifts `-₹6.69/user` of unchanged fixed store shift cost onto the higher-volume `free_delivery` arm. Under D9 refund sensitivities, the causal ITT variable-margin loss worsens to **`-₹13.64/user`** (Option B) and **`-₹12.73/user`** (Option C).

## 2. Randomisation & Balance Checks (Reported As Found, Using SMDs)

**As-found verdict (do NOT assume clean pass):** Sample size split and fee compliance look clean, and all 13 baseline covariates have small effect sizes (`max |SMD| = 0.0306`, `0` covariates with `|SMD| >= 0.05`). **However, covariate balance does NOT cleanly pass statistical hypothesis testing:** **`2` of `13` baseline covariates differ at `p < 0.01`** — `Pre-launch active buyer share` (`+1.05 pp`, `SMD = +0.0306`, `p = 0.0017`) and `Account tenure at launch` (`-2.95 days`, `SMD = -0.0255`, `p = 0.0088`) — and the **omnibus joint balance F-test rejects strict random balance (`F(10, 41,989) = 2.894`, `p = 0.0013`, `R² = 0.00069`)**.

- **Sample Ratio Mismatch (SRM):** `free_delivery = 21,098` (`50.23%`) vs `control = 20,902` (`49.77%`), difference `+196` users vs 50/50 expected `21,000` (`χ² = 0.9147`, `p = 0.3389`; exact binomial `p = 0.3413`). No SRM detected.
- **Delivery Fee Compliance:** `0` night fee violations (`100%` of `free_delivery` night orders charged `₹0`, `100%` of `control` night orders charged `₹25`) and `0` daytime violations (`100%` charged `₹15`).
- **Post-launch cancellations (secondary check):** Night cancelled orders/user were `0.0330` vs `0.0266` (`+0.0064`, `+24.2%`, `p = 0.0002`, tracking higher night order attempts); daytime cancelled orders/user showed no significant difference (`-0.0045`, `p = 0.1243`).

| Baseline / Pre-Launch Covariate (Weeks 1–8) | `free_delivery` | `control` | Diff (`T − C`) | **SMD** | `|SMD|` | Welch `p-value` | Flag |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| City: Bengaluru (share) | 34.39% | 34.06% | +0.33 pp | **+0.0069** | 0.0069 | `0.4784` | |SMD| < 0.05 |
| City: Mumbai (share) | 30.27% | 29.92% | +0.35 pp | **+0.0077** | 0.0077 | `0.4311` | |SMD| < 0.05 |
| City: Gurugram (share) | 17.67% | 18.17% | -0.50 pp | **-0.0129** | 0.0129 | `0.1853` | |SMD| < 0.05 |
| City: Hyderabad (share) | 17.67% | 17.85% | -0.18 pp | **-0.0048** | 0.0048 | `0.6203` | |SMD| < 0.05 |
| Account tenure at launch (days since signup) | 253.62 d | 256.57 d | -2.95 d | **-0.0255** | 0.0255 | `0.0088` | |SMD| < 0.05; **p < 0.05** |
| Pre-launch active buyer (Weeks 1-8, share) | 86.82% | 85.77% | +1.05 pp | **+0.0306** | 0.0306 | `0.0017` | |SMD| < 0.05; **p < 0.05** |
| Pre-launch delivered orders / user (Weeks 1-8) | 3.4076 | 3.4141 | -0.0065 | **-0.0021** | 0.0021 | `0.8257` | |SMD| < 0.05 |
| Pre-launch gross GMV / user (Weeks 1-8, ₹) | ₹1,961.78 | ₹1,972.91 | -₹11.13 | **-0.0061** | 0.0061 | `0.5337` | |SMD| < 0.05 |
| Pre-launch net GMV / user (Weeks 1-8, ₹) | ₹1,925.29 | ₹1,938.37 | -₹13.08 | **-0.0073** | 0.0073 | `0.4574` | |SMD| < 0.05 |
| Pre-launch variable CM / user (Weeks 1-8, Opt A, ₹) | ₹331.40 | ₹333.57 | -₹2.17 | **-0.0068** | 0.0068 | `0.4845` | |SMD| < 0.05 |
| Pre-launch late-evening (20-24) orders / user | 0.9276 | 0.9379 | -0.0103 | **-0.0088** | 0.0088 | `0.3665` | |SMD| < 0.05 |
| Pre-launch promo (SAVE15) orders / user | 0.6129 | 0.6176 | -0.0046 | **-0.0052** | 0.0052 | `0.5944` | |SMD| < 0.05 |
| Pre-launch refunded GMV / user (Weeks 1-8, ₹) | ₹36.49 | ₹34.54 | +₹1.95 | **+0.0145** | 0.0145 | `0.1363` | |SMD| < 0.05 |

**Impact of the detected imbalance:** Despite statistical significance at `n = 42,000`, the magnitude of imbalance is small (`|SMD| <= 0.0306`), continuous pre-launch demand (`pre_orders`: `SMD = -0.0021`, `p = 0.8257`; `pre_gmv`: `SMD = -0.0061`, `p = 0.5337`) and city shares (`|SMD| <= 0.0129`) are balanced, and **CUPED regression adjustment controlling for `pre_active`, `tenure_days_at_launch`, `pre_orders`, `pre_gmv`, `pre_late_evening_orders`, and `city`** moves the headline night policy effect by less than `₹0.02/user` (`-₹12.48` -> `-₹12.50`). However, because `pre_active` correlates strongly with daytime ordering, the imbalance warrants caution when interpreting the small positive daytime difference in Section 4, and is flagged as a validity caveat in Section 6.

## 3. Novelty vs. Persistence Analysis (Weeks 9–16)

**Headline finding — Strong novelty decay:** The 8-week average `+14.85%` order lift masks a steep decline from **`+36.57%` in Week 9** (`p = 5.61e-17`) to **`-0.03%` in Week 16** (`95% CI: [-7.50%, +7.44%]`, `p = 0.9940`, **not distinguishable from zero**). Control-arm night orders held steady/edged upward (`1,659` -> `1,761`), whereas `free_delivery` spiked on launch (`2,287`) and converged back toward control (`1,777`). Consequently, the **weekly variable-margin loss nearly tripled** from `-₹0.77/user` in Week 9 to **`-₹2.17/user`** in Week 16.

![Weekly Novelty Decay Chart](../outputs/exp_weekly_novelty.svg)

*(Interactive Plotly version: [exp_weekly_novelty.html](../outputs/exp_weekly_novelty.html); CSV: [exp_weekly_novelty.csv](../outputs/exp_weekly_novelty.csv).)*

### 3.1 Weekly Lift with 95% CIs (Weeks 9–16, All 42,000 Assigned Users)

| Week | Orders `T` / User | Orders `C` / User | Orders Diff (`95% CI`) | **Orders `% Lift` (`95% CI`)** | Orders `p` | Conv Diff (pp) | **Var CM Diff / User (Opt A, `95% CI`)** | Var CM `p` |
| --- | ---: | ---: | --- | --- | ---: | ---: | --- | ---: |
| **W9** | 0.1084 | 0.0794 | +0.0290 ([+0.0222, +0.0358]) | **+36.57%** ([+26.61%, +46.54%]) | `5.61e-17` | +1.96 pp | **-₹0.77** ([-₹1.20, -₹0.33]) | `0.0006` |
| **W10** | 0.1003 | 0.0789 | +0.0214 ([+0.0149, +0.0280]) | **+27.19%** ([+17.88%, +36.49%]) | `1.31e-10` | +1.40 pp | **-₹1.18** ([-₹1.61, -₹0.74]) | `1.32e-07` |
| **W11** | 0.0954 | 0.0851 | +0.0103 ([+0.0037, +0.0169]) | **+12.05%** ([+3.85%, +20.25%]) | `0.0023` | +0.58 pp | **-₹1.76** ([-₹2.19, -₹1.33]) | `1.35e-15` |
| **W12** | 0.0904 | 0.0790 | +0.0114 ([+0.0051, +0.0177]) | **+14.42%** ([+5.93%, +22.92%]) | `0.0004` | +0.74 pp | **-₹1.50** ([-₹1.92, -₹1.08]) | `1.93e-12` |
| **W13** | 0.0883 | 0.0801 | +0.0082 ([+0.0019, +0.0145]) | **+10.19%** ([+1.93%, +18.45%]) | `0.0112` | +0.53 pp | **-₹1.65** ([-₹2.08, -₹1.22]) | `3.20e-14` |
| **W14** | 0.0917 | 0.0815 | +0.0102 ([+0.0038, +0.0166]) | **+12.51%** ([+4.21%, +20.81%]) | `0.0017` | +0.65 pp | **-₹1.63** ([-₹2.06, -₹1.20]) | `1.39e-13` |
| **W15** | 0.0880 | 0.0819 | +0.0061 ([-0.0003, +0.0125]) | **+7.47%** ([-0.66%, +15.59%]) | `0.0620` | +0.42 pp | **-₹1.83** ([-₹2.25, -₹1.41]) | `2.33e-17` |
| **W16** | 0.0842 | 0.0843 | -0.0000 ([-0.0063, +0.0063]) | **-0.03%** ([-7.50%, +7.44%]) | `0.9940` | -0.24 pp | **-₹2.17** ([-₹2.59, -₹1.74]) | `1.55e-23` |

### 3.2 `treatment × week` Interaction Tests (SEs Clustered by User, `n = 336,000` User-Weeks / `42,000` Clusters)

| Outcome | Linear `treat × week` Slope (`95% CI`, Clustered SE) | Linear `t` / `p-value` | Implied 7-Week Shift (W9→W16) | Unrestricted Categorical Joint Wald `F(7, 41999)` / `p-value` |
| --- | --- | --- | ---: | --- |
| **Night orders / user-week** | **-0.0034/wk** ([-0.0043, -0.0025]) | `t = -7.52`, `p = 5.37e-14` | -0.0236 | `F = 9.61`, `p = 5.40e-12` |
| **Weekly night conversion (%)** | **-0.24 pp/wk** ([-0.31 pp, -0.18 pp]) | `t = -7.27`, `p = 3.73e-13` | -1.69 pp | `F = 9.34`, `p = 1.27e-11` |
| **Night variable CM / user-week (Opt A, ₹)** | **-₹0.15/wk** ([-₹0.22, -₹0.09]) | `t = -4.82`, `p = 1.43e-06` | -₹1.07 | `F = 4.29`, `p = 9.38e-05` |

Both linear (`p = 5.37e-14`) and unrestricted categorical (`p = 5.40e-12`) user-clustered interaction tests overwhelmingly reject a constant treatment effect across weeks: order lift decays by `-0.00337` orders/user per week, weekly conversion lift decays by `-0.242 pp/week` (`p = 3.73e-13`), and variable margin worsens by `-₹0.15/user` per week (`p = 1.43e-06`).

### 3.3 First 2 Weeks (W9–10) vs. Last 2 Weeks (W15–16) Paired Within-User Comparison

| Metric (2-Week Window, ITT `n = 42,000`) | First 2w (W9–10) Diff (`% Lift`, `p`) | Last 2w (W15–16) Diff (`% Lift`, `p`) | **Change (`Last 2w − First 2w`, `95% CI`)** | Change `p-value` | Initial Effect Retained |
| --- | --- | --- | --- | ---: | ---: |
| Night orders / assigned user (2-week total) | +0.0505 (+31.90%, `p=7.33e-21`) | +0.0061 (+3.67%, `p=0.2287`) | **-0.0444** [-0.0558, -0.0330] | `2.35e-14` | 12.1% |
| 2-week night buyer conversion (%) | +2.32 pp (+20.51%, `p=6.30e-13`) | +0.18 pp (+1.58%, `p=0.5575`) | **-2.13 pp** [-2.76 pp, -1.50 pp] | `3.69e-11` | 8.0% |
| Night variable CM / assigned user (Opt A, 2-week total, ₹) | -₹1.94 (-19.94%, `p=7.49e-09`) | -₹4.00 (-38.63%, `p=8.98e-35`) | **-₹2.06** [-₹2.86, -₹1.25] | `5.50e-07` | 205.8% |
| Night variable CM / assigned user (Opt B, 2-week total, ₹) | -₹2.66 (-34.57%, `p=7.07e-11`) | -₹3.67 (-45.25%, `p=3.83e-21`) | **-₹1.01** [-₹2.06, +₹0.04] | `0.0597` | 138.0% |
| Night variable CM / assigned user (Opt C, 2-week total, ₹) | -₹2.10 (-22.60%, `p=1.48e-10`) | -₹3.93 (-39.83%, `p=1.09e-35`) | **-₹1.83** [-₹2.62, -₹1.04] | `5.83e-06` | 186.9% |

**Steady-state takeaway:** Only **`12.1%`** of the initial W9–10 night order lift remained in W15–16 (`+3.67%`, `p = 0.2287`, **not distinguishable from zero**), while the 2-week variable-margin loss doubled from `-₹1.94/user` to **`-₹4.00/user`** (an 8-week extrapolated run rate of `-₹16.00/user`, worse than the 8-week average `-₹12.48/user`).

### 3.4 Phase 4 Scenario `S7` vs. Weeks 15–16 Sensitivity (`[ASSUMPTION ABOUT THE FUTURE]`)

**Reconciling with Phase 4 `S7`:** Phase 4 Scenario `S7` (ending `free_delivery`) uses the **8-week average order drop** (`-12.93%` on the `free_delivery` arm, `-2,034.0` orders over 8 weeks), yielding `+₹263,484.51` Option A recovery (`-₹368,028.92` total 8-week Night CM). Because the lift faded over time and by Week 16 was **not distinguishable from zero** (`-0.03%`, `p = 0.9940`), the table below adds an explicit **`S7_w15_16` sensitivity** based on Weeks 15–16 rates. **Extrapolating Weeks 15–16 forward is an `[ASSUMPTION ABOUT THE FUTURE]`, not an observed future outcome.**

| Scenario | Basis (Observed vs. Assumption About the Future) | `free_delivery` Order Drop | Retained Orders | Orders Delta (vs. Own Baseline) | P&L Recovery Opt A (vs. Own Baseline) | New Total Night CM (Opt A) | New CM/Ord (Opt A) | New Total CM (Opt B) | New Total CM (Opt C) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **S7 (Phase 4)** | Causal RCT (8-week average W9–16) | -12.93% | 27,309.0 | -2,034.0 | **+₹263,484.51** | **-₹368,028.92** | -₹13.48 | -₹722,540.01 | -₹446,021.36 |
| **S7_w15_16 (2-week)** | Observed 2-week window (W15–16, 224 store-nights) | -3.54% | 6,977.9 | -127.1 | **+₹84,459.56** | **-₹80,139.92** | -₹11.48 | -₹174,857.11 | -₹100,977.70 |
| **S7_w15_16 (8-week x4)** | **[ASSUMPTION ABOUT THE FUTURE]** W15–16 rates x4 | -3.54% | 27,911.8 | -508.2 | **+₹337,838.23** | **-₹320,559.67** | -₹11.48 | -₹699,428.43 | -₹403,910.80 |

*Sensitivity note:* Under the **`[ASSUMPTION ABOUT THE FUTURE]`** that Weeks 15–16 steady-state rates persist (`S7_w15_16`), ending `free_delivery` forfeits far fewer orders (`-508.2` vs `-2,034.0` over 8 weeks) and recovers **`+₹337,838.23`** vs the W15–16 status-quo run rate (vs `+₹263,484.51` under 8-week-average `S7`) — **yet all-4-city Night Owl still remains negative (`-₹320,559.67` Opt A, `-₹699,428.43` Opt B, `-₹403,910.80` Opt C)**.

## 4. 24-Hour Cannibalisation Analysis (Night, Day & Total 24-Hour ITT)

**Headline finding — No detectable daytime cannibalisation, yet 24-hour variable profit is STILL significantly negative:** Daytime (`06–24`) orders per assigned user were `3.4539` vs `3.4213` (unadjusted diff `+0.0326`, `95% CI: [-0.0260, +0.0912]`, `p = 0.2752`; CUPED `+0.0362`, `p = 0.1181`). Even late-evening (`20–24`) — the closest substitute to `00–04` — showed `+0.0131` orders/user (`p = 0.2550`). Point-estimate cannibalisation is **`0.0%`**: the **unadjusted ITT** 95% CI rules out cannibalisation above `26.9%`, while ruling out cannibalisation above **`9.5%` applies to the CUPED-adjusted estimate only**. Consequently, **total 24-hour orders grew significantly (`+0.1292/user`, `p = 0.0001`)**, **yet total 24-hour variable margin (before fixed store cost) remained significantly NEGATIVE across ALL three refund options:** **`-₹7.47/user`** under Option A (`p = 0.0204`; CUPED `-₹7.14`, `p = 0.0068`), **`-₹8.77/user`** under Option B (`p = 0.0059`), and **`-₹7.75/user`** under Option C (`p = 0.0140`).

![24-Hour Cannibalisation Forest Plot](../outputs/exp_24h_cannibalization.svg)

*(Interactive Plotly version: [exp_24h_cannibalization.html](../outputs/exp_24h_cannibalization.html); CSV: [exp_24h_cannibalisation.csv](../outputs/exp_24h_cannibalisation.csv).)*

| 24-Hour Outcome (ITT, `n = 42,000`) | `free_delivery` | `control` | Unadj Diff (`95% CI`) | Unadj `p` | CUPED Adj Diff (`95% CI`) | CUPED `p` |
| --- | ---: | ---: | --- | ---: | --- | ---: |
| **Night orders (00-04 IST)** | 0.7467 | 0.6501 | **+0.0966** [+0.0670, +0.1262] | `1.66e-10` | **+0.0969** [+0.0672, +0.1265] | `1.51e-10` |
| Day orders: 04-08 IST (06-07 active) | 0.1037 | 0.1025 | +0.0012 [-0.0051, +0.0075] | `0.7132` | +0.0013 [-0.0050, +0.0075] | `0.6923` |
| Day orders: 08-12 IST | 0.6282 | 0.6201 | +0.0081 [-0.0092, +0.0254] | `0.3593` | +0.0086 [-0.0073, +0.0246] | `0.2892` |
| Day orders: 12-16 IST | 0.7290 | 0.7236 | +0.0054 [-0.0136, +0.0244] | `0.5772` | +0.0066 [-0.0107, +0.0239] | `0.4549` |
| Day orders: 16-20 IST | 1.0490 | 1.0442 | +0.0049 [-0.0194, +0.0291] | `0.6953` | +0.0059 [-0.0156, +0.0274] | `0.5912` |
| Day orders: 20-24 IST (late evening) | 0.9441 | 0.9310 | +0.0131 [-0.0095, +0.0357] | `0.2550` | +0.0139 [-0.0063, +0.0340] | `0.1789` |
| **Day orders TOTAL (06-24 IST)** | 3.4539 | 3.4213 | **+0.0326** [-0.0260, +0.0912] | `0.2752` | **+0.0362** [-0.0092, +0.0816] | `0.1181` |
| **Total 24-hour orders (Night + Day)** | 4.2006 | 4.0714 | **+0.1292** [+0.0635, +0.1949] | `0.0001` | **+0.1331** [+0.0790, +0.1872] | `1.41e-06` |
| Night gross GMV / user (₹) | ₹355.09 | ₹308.51 | +₹46.57 [+₹32.03, +₹61.11] | `3.47e-10` | +₹46.61 [+₹32.06, +₹61.17] | `3.44e-10` |
| Day gross GMV / user (₹) | ₹1,991.34 | ₹1,963.94 | +₹27.40 [-₹7.69, +₹62.48] | `0.1259` | +₹29.40 [+₹1.50, +₹57.30] | `0.0389` |
| Total 24-hour gross GMV / user (₹) | ₹2,346.43 | ₹2,272.46 | +₹73.97 [+₹35.99, +₹111.95] | `0.0001` | +₹76.01 [+₹44.63, +₹107.40] | `2.07e-06` |
| **Night variable CM / user (Opt A, before store cost, ₹)** | ₹27.82 | ₹40.30 | **-₹12.48** [-₹14.16, -₹10.80] | `5.50e-48` | **-₹12.50** [-₹14.17, -₹10.82] | `3.65e-48` |
| **Day variable CM / user (Opt A, ₹)** | ₹336.55 | ₹331.54 | **+₹5.01** [-₹1.07, +₹11.09] | `0.1062` | **+₹5.35** [+₹0.44, +₹10.26] | `0.0326` |
| **Total 24-hour variable CM / user (Opt A, before store cost, ₹)** | ₹364.37 | ₹371.84 | **-₹7.47** [-₹13.77, -₹1.16] | `0.0204` | **-₹7.14** [-₹12.32, -₹1.97] | `0.0068` |
| Night variable CM / user (Opt B, before store cost, ₹) | ₹18.22 | ₹31.86 | -₹13.64 [-₹15.38, -₹11.90] | `3.45e-53` | -₹13.66 [-₹15.40, -₹11.91] | `3.14e-53` |
| Day variable CM / user (Opt B, ₹) | ₹300.68 | ₹295.80 | +₹4.87 [-₹1.12, +₹10.87] | `0.1113` | +₹5.14 [+₹0.07, +₹10.21] | `0.0468` |
| **Total 24-hour variable CM / user (Opt B, before store cost, ₹)** | ₹318.89 | ₹327.66 | **-₹8.77** [-₹15.02, -₹2.53] | `0.0059` | **-₹8.51** [-₹13.87, -₹3.16] | `0.0018` |
| Night variable CM / user (Opt C, before store cost, ₹) | ₹25.71 | ₹38.44 | -₹12.73 [-₹14.35, -₹11.12] | `7.31e-54` | -₹12.75 [-₹14.36, -₹11.14] | `4.41e-54` |
| Day variable CM / user (Opt C, ₹) | ₹328.66 | ₹323.68 | +₹4.98 [-₹0.99, +₹10.95] | `0.1019` | +₹5.31 [+₹0.47, +₹10.14] | `0.0314` |
| **Total 24-hour variable CM / user (Opt C, before store cost, ₹)** | ₹354.37 | ₹362.12 | **-₹7.75** [-₹13.93, -₹1.57] | `0.0140` | **-₹7.45** [-₹12.53, -₹2.36] | `0.0041` |

*Daytime halo caution:* Unadjusted daytime variable CM (`+₹5.01/user`, `p = 0.1062`) is not statistically significant, whereas CUPED daytime variable CM is borderline positive (`+₹5.35/user`, `p = 0.0326`). Even if that small daytime halo were completely real (rather than residual noise from the Section 2 `pre_active` imbalance), it recovers less than half of the `-₹12.48/user` night loss, leaving total 24-hour variable profit significantly negative under every option and specification.

## 5. Exploratory Subgroup Heterogeneity (`EXPLORATORY` — Not Confirmatory)

> **EXPLORATORY DISCLOSURE:** Every subgroup slice below is **EXPLORATORY** (post-hoc, not pre-specified). Before interpreting individual subgroup differences, inspect the **joint `treatment × subgroup` interaction F-test** and **Holm-Bonferroni adjusted p-values**. None of the three dimensions shows statistically significant treatment-effect heterogeneity at `α = 0.05`.

### 5.1 Exploratory Joint Interaction Tests (`treatment × subgroup`, HC3 Robust Wald F-Test)

| Exploratory Dimension | Night Orders Interaction `F` / `p-value` | Night Variable CM (Opt A) Interaction `F` / `p-value` | Heterogeneity Conclusion |
| --- | --- | --- | --- |
| **City (EXPLORATORY)** | `F = 1.17`, `p = 0.3210` | `F = 0.62`, `p = 0.6042` | No significant heterogeneity (both `p >= 0.05`) |
| **Pre-Launch Activity Tier (EXPLORATORY)** | `F = 2.28`, `p = 0.0767` | `F = 1.63`, `p = 0.1793` | No significant heterogeneity (both `p >= 0.05`) |
| **Customer Signup Cohort (EXPLORATORY)** | `F = 1.90`, `p = 0.1264` | `F = 1.57`, `p = 0.1931` | No significant heterogeneity (both `p >= 0.05`) |

### 5.2 Exploratory Subgroup Estimates (All Labeled `EXPLORATORY`, Holm-Adjusted Within Each Dimension)

| Status | Dimension | Subgroup | `n_T` / `n_C` | Orders Diff (`% Lift`) | Orders `p_raw` / `p_holm` | **Var CM Diff (Opt A, `95% CI`)** | Var CM `p_holm` |
| --- | --- | --- | ---: | --- | --- | --- | ---: |
| `EXPLORATORY` | city | Bengaluru | 7,255 / 7,119 | +0.0713 (+10.7%) | `0.0057` / `0.0114` | **-₹12.85** [-₹15.73, -₹9.98] | `8.01e-18` |
| `EXPLORATORY` | city | Mumbai | 6,387 / 6,254 | +0.1178 (+18.1%) | `2.05e-05` / `8.20e-05` | **-₹12.26** [-₹15.31, -₹9.22] | `9.92e-15` |
| `EXPLORATORY` | city | Gurugram | 3,729 / 3,798 | +0.1374 (+21.9%) | `0.0001` / `0.0004` | **-₹10.43** [-₹14.38, -₹6.47] | `2.44e-07` |
| `EXPLORATORY` | city | Hyderabad | 3,727 / 3,731 | +0.0675 (+10.5%) | `0.0558` / `0.0558` | **-₹14.23** [-₹18.24, -₹10.22] | `7.62e-12` |
| `EXPLORATORY` | pre_activity_tier | 0 pre orders | 2,781 / 2,975 | +0.1812 (+30.1%) | `1.12e-05` / `4.47e-05` | **-₹8.19** [-₹12.58, -₹3.80] | `0.0003` |
| `EXPLORATORY` | pre_activity_tier | 1-2 pre orders | 7,197 / 6,967 | +0.0678 (+10.5%) | `0.0081` / `0.0115` | **-₹13.42** [-₹16.28, -₹10.55] | `1.95e-19` |
| `EXPLORATORY` | pre_activity_tier | 3-5 pre orders | 6,882 / 6,645 | +0.0738 (+11.1%) | `0.0057` / `0.0115` | **-₹13.76** [-₹16.75, -₹10.77] | `5.93e-19` |
| `EXPLORATORY` | pre_activity_tier | 6+ pre orders | 4,238 / 4,315 | +0.1241 (+18.8%) | `0.0003` / `0.0008` | **-₹11.83** [-₹15.63, -₹8.03] | `2.20e-09` |
| `EXPLORATORY` | signup_cohort | 2025-Q3 (Oldest) | 4,756 / 4,963 | +0.0914 (+13.6%) | `0.0046` / `0.0091` | **-₹13.16** [-₹16.65, -₹9.66] | `5.23e-13` |
| `EXPLORATORY` | signup_cohort | 2025-Q4 | 4,892 / 4,837 | +0.1460 (+23.2%) | `3.08e-06` / `1.23e-05` | **-₹10.52** [-₹13.99, -₹7.05] | `5.69e-09` |
| `EXPLORATORY` | signup_cohort | 2026-Q1 | 4,708 / 4,618 | +0.1156 (+18.0%) | `0.0003` / `0.0009` | **-₹10.52** [-₹14.00, -₹7.05] | `5.69e-09` |
| `EXPLORATORY` | signup_cohort | 2026-Q2/Q3 (Newest) | 6,742 / 6,484 | +0.0518 (+7.9%) | `0.0519` / `0.0519` | **-₹14.76** [-₹17.81, -₹11.71] | `1.13e-20` |

### 5.3 Exploratory Basket & Promo Mechanism Decomposition (`EXPLORATORY`)

| Status | Exploratory Night Mechanism (ITT, `n = 42,000`) | `free_delivery` | `control` | Diff (`95% CI`) | `% Lift` | `p-value` |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| `EXPLORATORY` | Night orders with GMV < ₹300 (variable-negative) / user | 0.1598 | 0.1402 | +0.0196 ([+0.0104, +0.0288]) | +13.98% | `2.82e-05` |
| `EXPLORATORY` | Night orders with GMV >= ₹300 / user | 0.5869 | 0.5100 | +0.0770 ([+0.0528, +0.1011]) | +15.09% | `4.24e-10` |
| `EXPLORATORY` | Night orders using NIGHT15 promo / user | 0.1345 | 0.1186 | +0.0158 ([+0.0077, +0.0240]) | +13.33% | `0.0001` |
| `EXPLORATORY` | Refunded night orders / user | 0.0350 | 0.0296 | +0.0054 ([+0.0018, +0.0090]) | +18.12% | `0.0035` |

**Exploratory takeaway:** Across all 12 exploratory slices (4 cities, 4 pre-launch activity tiers, 4 signup cohorts), **not a single subgroup is variable-margin-positive** under `free_delivery` (every subgroup loses `-₹8.19` to `-₹14.76/user`, all Holm `p <= 0.0003`), and `free_delivery` lifted `<₹300` variable-negative baskets (`+13.98%`) at essentially the same rate as `>=₹300` baskets (`+15.09%`). Thus, there is no exploratory evidence that targeted free delivery for a specific city or customer tier would flip the policy positive.

## 6. Plain-English Verdict & Ways This Result Could Be Wrong

### Plain-English Verdict
**End the free-delivery night subsidy.** Free delivery lost money across every margin test while showing steep novelty decay: (1) **No conversion effect was detected** (`+0.35 pp`, `95% CI: [-0.43 pp, +1.14 pp]`, `p = 0.3773`); the measured lift came primarily from higher repeat frequency among users who placed night orders. (2) **The order lift faded sharply over time** — starting at `+36.6%` in Week 9, dropping to `+3.67%` across Weeks 15–16 (`p = 0.2287`), and reaching **`-0.03%` (`95% CI: [-7.50%, +7.44%]`, `p = 0.9940`) by Week 16 — not distinguishable from zero**, with user-clustered interaction tests confirming steep decay (`p = 5.37e-14`). (3) **It destroyed variable margin immediately and worsened over time** — losing **`-₹12.48` per assigned user** on night variable margin over Weeks 9–16 (`95% CI: [-₹14.16, -₹10.80]`), and losing **`-₹4.00` per user every two weeks** by Weeks 15–16 while the order lift had faded to a level not distinguishable from zero. (4) **Even counting all 24 hours of customer spending** (no daytime cannibalisation was detected; ruling out cannibalisation above `9.5%` applies to the CUPED estimate only, vs `26.9%` unadjusted), total 24-hour variable profit still dropped by **`-₹7.47` per assigned user** (`95% CI: [-₹13.77, -₹1.16]`, `p = 0.0204`; CUPED `-₹7.14`, `p = 0.0068`), and remains negative under all three refund rules (Options A, B, and C) and in every exploratory subgroup. Note that Phase 4 Scenario `S7` (`+₹263,484.51` Opt A recovery) uses the 8-week average order drop (`-12.93%`); under the **`S7_w15_16` sensitivity (`[ASSUMPTION ABOUT THE FUTURE]`**, extrapolating Weeks 15–16 rates `×4`), ending free delivery recovers `+₹337,838.23` over 8 weeks relative to the W15–16 status-quo run rate, though all-4-city Night Owl still remains negative (`-₹320,559.67` Opt A).

### Ways This Result Could Be Wrong (Limitations & Threats to Validity)

1. **Detected baseline covariate imbalance (`pre_active` & `tenure`):** Although SMDs are small (`max |SMD| = 0.0306`), 2 baseline covariates differ at `p < 0.01` and the omnibus balance test rejects strict randomization (`p = 0.0013`). While adjusting for observed covariates via CUPED does not change the night conclusion (`-₹12.48` -> `-₹12.50`), an unobserved imbalance correlated with the assignment quirk could bias estimates.
2. **Shared-marketplace interference (SUTVA violation):** Both arms share the same 16 dark stores and 240 riders. Early novelty volume in `free_delivery` (Weeks 9–10) could have congested riders and slowed deliveries for `control` users (inflating measured early lift and exaggerating apparent novelty decay), or conversely shared store capacity could behave differently at 100% rollout.
3. **Novelty decay vs. calendar / seasonal confounding:** We observe 8 weeks (`2026-09-28` to `2026-11-22`). If `free_delivery` users were disproportionately sensitive to an external Oct–Nov seasonal event, some of the Week 9 -> Week 16 drop could be time-varying elasticity rather than pure novelty fatigue — though control volume actually rose slightly (`1,659` -> `1,761`), pointing strongly toward treatment-specific novelty decay.
4. **Post-removal backlash / habit loss is untested:** The RCT compares *always paying ₹25* (`control`) vs *always paying ₹0* (`free_delivery`). Removing `₹0` delivery from existing `free_delivery` users could trigger short-term churn or daytime backlash that a static comparison against `control` cannot directly measure.
5. **Conditional-on-ordering selection bias (AOV & per-order margin):** AOV (`+₹0.99`, `p = 0.7081`) and variable margin per order (`-₹24.73`) are measured conditional on placing a night order. If `free_delivery` induced marginal orders with different unobserved basket propensities, per-order comparisons blend causal basket effects with compositional change.
6. **Fixed-cost step functions & unmeasured operational costs:** Treating store cost as strictly fixed (`₹2,300/store-night`) and rider cost as strictly linear per order from `cost_rider_by_hour.parquet` ignores step-function capacity (e.g., if a big drop in volume lets stores reduce staffing or if high volume requires surge rider payouts) and omits unmeasured costs such as customer support for night refunds/cancellations.
7. **Long-term LTV beyond 8 weeks & scope of the RCT:** An 8-week window cannot observe 6-to-12-month retention, cross-category habit formation, or competitive switching. Finally, this RCT only identifies the causal effect of **`₹0` vs `₹25` night delivery fee given Night Owl is open** — it does **not** causally measure whether launching Night Owl itself cannibalised daytime demand (since no control city was held out from Night Owl).
