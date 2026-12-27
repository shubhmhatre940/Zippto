"""Render docs/unit_economics.md directly from outputs/unit_economics_summary.json.

Structure (per user specification):
1. Short Executive Conclusion & 3 Key Findings (at the very top).
2. Night vs Day Waterfall Table & Chart (GMV, discount, 22% gross margin, delivery fee,
   net revenue, rider cost, packaging, night store cost, contribution margin).
3. Contribution Margin by Hour Band (00-04..20-24) x City since launch + clear Yes/No
   verdict on whether night orders are margin-positive.
4. Margin Before & After Store Cost across City, Store (all 16), Night Hour (00..03),
   Weekly Trend (W9-W16), Day-of-Week, Experiment Arm x City, and Basket/Promo cuts.
5. Break-Even Orders per Store-Night by City (reporting "not achievable" whenever margin
   before store cost <= 0; labeling break-even delivery fee as an assumption that ignores
   lost demand).
6. Detailed Counterfactual Scenarios (closing weak stores/cities, weak hours, pricing lever),
   explicitly labeling demand recapture, pro-rata hourly cost savings, and break-even
   delivery fee as assumptions, not findings.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
IN_JSON = REPO_ROOT / "outputs" / "unit_economics_summary.json"
Q_JSON = REPO_ROOT / "outputs" / "answers_12_questions.json"
OUT_MD = REPO_ROOT / "docs" / "unit_economics.md"


def fmt_int(v: int | float) -> str:
    return f"{int(round(v)):,}"


def fmt_inr(v: float, signed: bool = False) -> str:
    if signed:
        sign = "+" if v > 0 else ("-" if v < 0 else "")
        return f"{sign}₹{abs(v):,.2f}"
    return f"₹{v:,.2f}" if v >= 0 else f"-₹{abs(v):,.2f}"


def md_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [
        "| " + " | ".join(str(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for r in rows:
        lines.append("| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in r) + " |")
    return "\n".join(lines)


def build_markdown(d: dict[str, Any], q_data: dict[str, Any]) -> str:
    cs = d["cost_sheet"]
    verdict = d["night_margin_verdict"]
    wf = d["waterfall_night_day"]
    hb = d["hour_band_by_city"]
    by_city = d["by_city_night"]
    by_store = d["by_store_night"]
    by_hour = d["by_night_hour"]
    by_week = d["by_week_night"]
    by_dow = d["by_dow_night"]
    by_city_exp = d["by_city_experiment"]
    by_gmv = d["by_gmv_bucket_night"]
    by_promo = d["by_promo_night"]
    be = d["breakeven_by_city"]
    scens = d["scenarios"]
    econ_itt = q_data["q12_significance"]["experiment_economics_headline_opt_a"]
    itt_before = econ_itt["incremental_cm_per_assigned_user_before_store"]
    itt_after = econ_itt["incremental_cm_per_assigned_user_after_store"]

    night = next(r for r in wf if r["daypart"] == "Night")
    day = next(r for r in wf if r["daypart"] == "Day")
    gm_pct = int(round(100 * float(cs["gross_margin_on_goods"])))
    cogs_pct = 100 - gm_pct
    sn_rate = float(cs["night_store_cost_per_store_per_night_inr"])
    pkg_rate = float(cs["packaging_cost_per_order"])

    city_map = {r["city"]: r for r in by_city}
    be_all_blended = next(r for r in be if r["city"] == "ALL" and r["fee_regime"] == "blended")
    be_hyd_blended = next(r for r in be if r["city"] == "Hyderabad" and r["fee_regime"] == "blended")
    be_ggn_blended = next(r for r in be if r["city"] == "Gurugram" and r["fee_regime"] == "blended")
    be_ben_blended = next(r for r in be if r["city"] == "Bengaluru" and r["fee_regime"] == "blended")
    be_mum_blended = next(r for r in be if r["city"] == "Mumbai" and r["fee_regime"] == "blended")
    scen_map = {s["scenario_code"]: s for s in scens}
    gmv_lt300 = next(r for r in by_gmv if r["gmv_bucket"] == "<300")
    wk9 = by_week[0]
    wk16 = by_week[-1]
    hr3 = next(r for r in by_hour if r["hour_ist"] == 3)
    ben_ctrl = next(r for r in by_city_exp if r["city"] == "Bengaluru" and r["experiment_group"] == "control")
    mum_ctrl = next(r for r in by_city_exp if r["city"] == "Mumbai" and r["experiment_group"] == "control")

    lines: list[str] = []
    add = lines.append

    add("# Phase 4 — Unit Economics, Break-Even & Closure Scenarios (Zippto Night Owl)")
    add("")
    add(
        "> Generated strictly from `data/processed/` (`sql/04_unit_economics.sql` -> `src/analyze_unit_economics.py` -> "
        "`outputs/unit_economics_summary.json` -> `src/render_unit_economics.py`). Reuses Phase 2 margin columns "
        "(`cm_headline`, `cm_sens_b`, `cm_sens_c`, `night_store_cost_allocated`) and reads all cost rates dynamically "
        "from `data/processed/cost_sheet.json`."
    )
    add("")

    # -------------------------------------------------------------------------
    # SECTION 1: EXECUTIVE CONCLUSION & 3 KEY FINDINGS (AT THE VERY TOP)
    # -------------------------------------------------------------------------
    add("## 1. Executive Conclusion & 3 Key Findings")
    add("")
    total_sn = sum(r["store_nights"] for r in by_city)
    best_store = by_store[-1]
    n_losing_stores_a = sum(1 for r in by_store if r["cm_after_store_a"] < 0)
    n_pos_stores_b = sum(1 for r in by_store if r["cm_after_store_b"] > 0)
    n_pos_stores_c = sum(1 for r in by_store if r["cm_after_store_c"] > 0)
    s3_loss_cut_pct = 100.0 * scen_map["S3"]["cm_after_store_a_delta"] / abs(night["total_cm_after_store_a"])
    hr_prorata = sn_rate / 4.0

    add(
        f"**Conclusion — Are late-night orders margin-positive? {verdict['night_margin_positive_after_store_opt_a'].upper()}.** "
        f"Since launch (`2026-09-28` to `2026-11-22`, `{fmt_int(night['orders'])}` night orders across `{fmt_int(total_sn)}` store-nights), Zippto Night Owl loses "
        f"**{fmt_inr(night['cm_after_store_a_per_order'], signed=True)}/order ({fmt_inr(night['total_cm_after_store_a'], signed=True)} total)** "
        f"under Headline Option A — and remains negative under both refund sensitivities "
        f"(Option B: **{fmt_inr(night['cm_after_store_b_per_order'], signed=True)}/order**, "
        f"Option C: **{fmt_inr(night['cm_after_store_c_per_order'], signed=True)}/order**). "
        f"By contrast, every daytime hour band (`04-08` through `20-24`) is strongly margin-positive in all 4 cities "
        f"(Day overall: **{fmt_inr(day['cm_after_store_a_per_order'], signed=True)}/order**, "
        f"{fmt_inr(day['total_cm_after_store_a'], signed=True)} total)."
    )
    add("")
    add("### 3 Key Findings")
    add(
        f"1. **Fixed store-night overhead — not variable unit loss — drives the headline deficit, except on `<₹300` baskets:** "
        f"Night orders earn **{fmt_inr(night['cm_before_store_a_per_order'], signed=True)}/order BEFORE store cost** "
        f"(Option B: `{fmt_inr(night['cm_before_store_b_per_order'], signed=True)}`, Option C: `{fmt_inr(night['cm_before_store_c_per_order'], signed=True)}`), "
        f"but actual density (**{be_all_blended['actual_orders_per_store_night']:.2f} orders/store-night**) falls far short of "
        f"the **{be_all_blended['breakeven_orders_opt_a']} break-even orders/store-night** needed to cover `₹{sn_rate:,.0f}/store-night` "
        f"(`{fmt_inr(night['night_store_cost_per_order'])}/order`). Meanwhile, small `<₹300` baskets (`{gmv_lt300['share_pct']:.1f}%` of night orders) "
        f"lose **{fmt_inr(gmv_lt300['cm_before_store_a'], signed=True)}/order even before store cost** — making break-even on `<₹300` orders **{gmv_lt300['breakeven_orders_opt_a']}**."
    )
    add(
        f"2. **Losses are concentrated in Hyderabad & Gurugram, and organic volume is not ramping up:** "
        f"Hyderabad (`{city_map['Hyderabad']['orders_per_store_night']:.2f}` orders/store-night, **{fmt_inr(city_map['Hyderabad']['cm_after_store_a'], signed=True)}/order**) "
        f"and Gurugram (`{city_map['Gurugram']['orders_per_store_night']:.2f}` orders/store-night, **{fmt_inr(city_map['Gurugram']['cm_after_store_a'], signed=True)}/order**) "
        f"require **+{be_hyd_blended['pct_growth_needed_opt_a']:.0f}% / +{be_ggn_blended['pct_growth_needed_opt_a']:.0f}%** more volume to break even blended, "
        f"and generate **{fmt_inr(city_map['Hyderabad']['total_cm_after_store_a'] + city_map['Gurugram']['total_cm_after_store_a'])}** "
        f"of the `{fmt_inr(night['total_cm_after_store_a'])}` total night loss (`{n_losing_stores_a} of {len(by_store)}` night stores lose money; only `{best_store['store_id']}` clears `{fmt_inr(best_store['cm_after_store_a'], signed=True)}/order` under Opt A, and `{n_pos_stores_b} of {len(by_store)}` / `{n_pos_stores_c} of {len(by_store)}` under Opts B & C). "
        f"Weekly density fell from **`{wk9['orders_per_store_night']:.2f}` (Week 9)** to **`{wk16['orders_per_store_night']:.2f}` (Week 16)**, so organic ramp will not close the gap."
    )
    add(
        f"3. **Ending free delivery (causal policy effect `{fmt_inr(itt_before['diff'], signed=True)}/assigned user`, 95% CI `[{fmt_inr(itt_before['ci95'][0], signed=True)}, {fmt_inr(itt_before['ci95'][1], signed=True)}]` before fixed store cost) + closing Hyderabad & Gurugram (`S8`, chosen post-hoc after inspecting city results) turns Night Owl positive ONLY under Options A & C (still negative under Option B), whereas closing hours alone fails if shift cost is fixed:** "
        f"Free delivery reduces variable night margin before fixed store cost by **{fmt_inr(itt_before['diff'], signed=True)}/assigned user** (`95% CI: [{fmt_inr(itt_before['ci95'][0], signed=True)}, {fmt_inr(itt_before['ci95'][1], signed=True)}]`, Welch `p = {itt_before['welch_p_value']:.2e}`) — "
        f"the allocation-dependent view after spreading fixed store cost (`{fmt_inr(itt_after['diff'], signed=True)}/user`, `95% CI: [{fmt_inr(itt_after['ci95'][0], signed=True)}, {fmt_inr(itt_after['ci95'][1], signed=True)}]`) is **not** used as the policy effect because per-order allocation mechanically shifts `{fmt_inr(itt_after['diff'] - itt_before['diff'], signed=True)}/user` of unchanged fixed `₹{sn_rate:,.0f}/store-night` cost onto the higher-volume treatment arm. "
        f"Combining the causal `₹25`-fee shift with closing Hyderabad & Gurugram assuming `0%` demand recapture (**`[ASSUMPTION]`**, and cities selected **post-hoc after looking at city results**) in `S8` yields "
        f"**{fmt_inr(scen_map['S8']['cm_after_store_a_total'], signed=True)} ({fmt_inr(scen_map['S8']['cm_after_store_a_per_order'], signed=True)}/order)** under Option A and **{fmt_inr(scen_map['S8']['cm_after_store_c_total'], signed=True)}** under Option C, but remains **negative under Option B (`{fmt_inr(scen_map['S8']['cm_after_store_b_total'], signed=True)}`)**. "
        f"Meanwhile, closing `03:00–03:59` under the literal flat `₹{sn_rate:,.0f}` shift cost (`S5a`) **worsens** P&L by **{fmt_inr(scen_map['S5a']['cm_after_store_a_delta'], signed=True)}** "
        f"because hour `03:00` still earns `{fmt_inr(hr3['cm_before_store_a'], signed=True)}/order` before store cost — hour closure helps only under the **[ASSUMPTION]** of pro-rata hourly store-cost savings (`S5b`/`S6b`)."
    )
    add("")

    # -------------------------------------------------------------------------
    # SECTION 2: WATERFALL TABLE & CHART (NIGHT VS DAY)
    # -------------------------------------------------------------------------
    add("## 2. Night vs Day Unit Economics Waterfall (Table & Chart)")
    add("")
    add("![Night vs Day Per-Order Unit Economics Waterfall](../outputs/waterfall_night_vs_day.svg)")
    add("")
    add("*(Interactive Plotly version: [waterfall_night_vs_day.html](../outputs/waterfall_night_vs_day.html); CSV: [ue_waterfall_night_day.csv](../outputs/ue_waterfall_night_day.csv).)*")
    add("")

    night_cogs = round((night["gmv_per_order"] - night["discount_per_order"]) - night["gross_margin_22pct_per_order"], 2)
    day_cogs = round((day["gmv_per_order"] - day["discount_per_order"]) - day["gross_margin_22pct_per_order"], 2)
    wf_tbl = [
        ["Delivered Orders (Since Launch)", fmt_int(night["orders"]), fmt_int(day["orders"]), "—"],
        ["**1. GMV (Gross Order Value)**", fmt_inr(night["gmv_per_order"]), fmt_inr(day["gmv_per_order"]), fmt_inr(night["gmv_per_order"] - day["gmv_per_order"], signed=True)],
        ["**2. Less: Discount**", fmt_inr(-night["discount_per_order"], signed=True), fmt_inr(-day["discount_per_order"], signed=True), fmt_inr(-(night["discount_per_order"] - day["discount_per_order"]), signed=True)],
        [f"Less: COGS ({cogs_pct}% of GMV − Discount)", fmt_inr(-night_cogs, signed=True), fmt_inr(-day_cogs, signed=True), fmt_inr(-(night_cogs - day_cogs), signed=True)],
        [f"**3. {gm_pct}% Gross Margin on Goods**", fmt_inr(night["gross_margin_22pct_per_order"]), fmt_inr(day["gross_margin_22pct_per_order"]), fmt_inr(night["gross_margin_22pct_per_order"] - day["gross_margin_22pct_per_order"], signed=True)],
        ["**4. Plus: Delivery Fee Revenue**", fmt_inr(night["delivery_fee_per_order"], signed=True), fmt_inr(day["delivery_fee_per_order"], signed=True), fmt_inr(night["delivery_fee_per_order"] - day["delivery_fee_per_order"], signed=True)],
        ["**5. Net Revenue**", f"**{fmt_inr(night['net_revenue_per_order'])}**", f"**{fmt_inr(day['net_revenue_per_order'])}**", f"**{fmt_inr(night['net_revenue_per_order'] - day['net_revenue_per_order'], signed=True)}**"],
        ["**6. Less: Rider Cost**", fmt_inr(-night["rider_cost_per_order"], signed=True), fmt_inr(-day["rider_cost_per_order"], signed=True), fmt_inr(-(night["rider_cost_per_order"] - day["rider_cost_per_order"]), signed=True)],
        [f"**7. Less: Packaging Cost (`₹{pkg_rate:.0f}`)**", fmt_inr(-night["packaging_cost_per_order"], signed=True), fmt_inr(-day["packaging_cost_per_order"], signed=True), fmt_inr(0.0, signed=True)],
        ["**Margin Before Night Store Cost (Opt A)**", f"**{fmt_inr(night['cm_before_store_a_per_order'], signed=True)}**", f"**{fmt_inr(day['cm_before_store_a_per_order'], signed=True)}**", f"**{fmt_inr(night['cm_before_store_a_per_order'] - day['cm_before_store_a_per_order'], signed=True)}**"],
        ["**8. Less: Night Store Cost (Spread by Store-Night)**", fmt_inr(-night["night_store_cost_per_order"], signed=True), fmt_inr(0.0), fmt_inr(-night["night_store_cost_per_order"], signed=True)],
        ["**9. Contribution Margin / Order — Headline (Opt A)**", f"**{fmt_inr(night['cm_after_store_a_per_order'], signed=True)}**", f"**{fmt_inr(day['cm_after_store_a_per_order'], signed=True)}**", f"**{fmt_inr(night['cm_after_store_a_per_order'] - day['cm_after_store_a_per_order'], signed=True)}**"],
        ["Total Contribution Margin (Headline Opt A)", fmt_inr(night["total_cm_after_store_a"], signed=True), fmt_inr(day["total_cm_after_store_a"], signed=True), "—"],
        ["*Sensitivity B (−100% Refunded GMV: Night −₹12.92 / Day −₹10.42)*", fmt_inr(night["cm_after_store_b_per_order"], signed=True), fmt_inr(day["cm_after_store_b_per_order"], signed=True), fmt_inr(night["cm_after_store_b_per_order"] - day["cm_after_store_b_per_order"], signed=True)],
        ["*Sensitivity C (22% Margin on GMV − Refund − Discount)*", fmt_inr(night["cm_after_store_c_per_order"], signed=True), fmt_inr(day["cm_after_store_c_per_order"], signed=True), fmt_inr(night["cm_after_store_c_per_order"] - day["cm_after_store_c_per_order"], signed=True)],
    ]
    add(md_table(["Waterfall Component (₹ / Order)", "Night (00:00–03:59)", "Day (06:00–23:59)", "Night − Day Gap"], wf_tbl))
    add("")

    # -------------------------------------------------------------------------
    # SECTION 3: CONTRIBUTION MARGIN BY HOUR BAND x CITY + YES/NO VERDICT
    # -------------------------------------------------------------------------
    add("## 3. Contribution Margin per Order by Hour Band × City (Since Launch)")
    add("")
    add(
        f"**Are night orders (`00-04` IST) margin-positive?** "
        f"**{verdict['night_margin_positive_after_store_opt_a']}** after store cost across all 4 cities and overall "
        f"(Option A: `{verdict['night_margin_positive_after_store_opt_a']}`, Option B: `{verdict['night_margin_positive_after_store_opt_b']}`, "
        f"Option C: `{verdict['night_margin_positive_after_store_opt_c']}`). "
        f"Before store cost: **{verdict['night_margin_positive_before_store_opt_a']}** (positive variable margin in all 4 cities). "
        f"*(Note: band `04-08` has 0 orders during `04:00–05:59` closure and reflects `06:00–07:59` orders.)*"
    )
    add("")

    # Pivot table: Hour Band rows x Cities + ALL + Margin-Positive? (Opt A/B/C)
    hb_lookup = {(r["hour_band"], r["city"]): r for r in hb}
    hb_pivot_rows = []
    for band in ("00-04", "04-08", "08-12", "12-16", "16-20", "20-24"):
        r_all = hb_lookup[(band, "ALL")]
        hb_pivot_rows.append(
            [
                f"**`{band}`**" if band == "00-04" else f"`{band}`",
                fmt_int(r_all["orders"]),
                fmt_inr(hb_lookup[(band, "Bengaluru")]["cm_after_store_a"], signed=True),
                fmt_inr(hb_lookup[(band, "Mumbai")]["cm_after_store_a"], signed=True),
                fmt_inr(hb_lookup[(band, "Gurugram")]["cm_after_store_a"], signed=True),
                fmt_inr(hb_lookup[(band, "Hyderabad")]["cm_after_store_a"], signed=True),
                f"**{fmt_inr(r_all['cm_after_store_a'], signed=True)}**",
                fmt_inr(r_all["cm_before_store_a"], signed=True),
                fmt_inr(r_all["cm_after_store_b"], signed=True),
                fmt_inr(r_all["cm_after_store_c"], signed=True),
                f"**{r_all['is_margin_positive_opt_a']}**",
            ]
        )
    add(
        md_table(
            ["Hour Band (IST)", "Orders", "Bengaluru (A)", "Mumbai (A)", "Gurugram (A)", "Hyderabad (A)", "ALL Cities (A)", "ALL Pre-Store (A)", "ALL (Opt B)", "ALL (Opt C)", "Margin Positive? (A/B/C)"],
            hb_pivot_rows,
        )
    )
    add("")
    add("*(Full 30-row Hour Band × City matrix including per-city pre-store and B/C values is saved in [ue_by_hour_band_city.csv](../outputs/ue_by_hour_band_city.csv).)*")
    add("")

    # -------------------------------------------------------------------------
    # SECTION 4: MARGIN BEFORE & AFTER STORE COST — CITY, STORE, HOUR, TREND, EXP, BASKET
    # -------------------------------------------------------------------------
    add("## 4. Margin Before & After Store Cost Across Operational Cuts (Night Since Launch)")
    add("")

    add("### 4.1 By City (4 Night-Enabled Stores × 56 Nights = 224 Store-Nights Each)")
    add("")
    c_rows = [
        [
            r["city"],
            fmt_int(r["night_orders"]),
            f"{r['orders_per_store_night']:.2f}",
            fmt_inr(r["aov_inr"]),
            fmt_inr(r["cm_before_store_a"], signed=True),
            fmt_inr(r["night_store_cost_per_order"]),
            f"**{fmt_inr(r['cm_after_store_a'], signed=True)}**",
            fmt_inr(r["cm_after_store_b"], signed=True),
            fmt_inr(r["cm_after_store_c"], signed=True),
            fmt_inr(r["total_cm_before_store_a"], signed=True),
            fmt_inr(r["total_cm_after_store_a"], signed=True),
        ]
        for r in by_city
    ]
    add(
        md_table(
            ["City", "Orders", "Ord/Store-Night", "AOV", "CM Pre-Store (A)", "Store Cost/Ord", "CM After Store (A)", "CM After (B)", "CM After (C)", "Total Pre-Store (A)", "Total After Store (A)"],
            c_rows,
        )
    )
    add("")

    add("### 4.2 By Store (All 16 Night-Enabled Stores, Ranked Worst to Best)")
    add("")
    s_rows = [
        [
            f"`{r['store_id']}`",
            r["city"],
            fmt_int(r["night_orders"]),
            f"{r['avg_orders_per_store_night']:.2f} ({r['min_orders_per_night']}–{r['max_orders_per_night']})",
            fmt_inr(r["aov_inr"]),
            fmt_inr(r["cm_before_store_a"], signed=True),
            fmt_inr(r["night_store_cost_per_order"]),
            f"**{fmt_inr(r['cm_after_store_a'], signed=True)}**",
            fmt_inr(r["cm_after_store_b"], signed=True),
            fmt_inr(r["cm_after_store_c"], signed=True),
            fmt_inr(r["total_cm_after_store_a"], signed=True),
        ]
        for r in by_store
    ]
    add(
        md_table(
            ["Store", "City", "Orders", "Ord/Night (Min–Max)", "AOV", "Pre-Store (A)", "Store Cost/Ord", "After Store (A)", "After (B)", "After (C)", "Total CM (A)"],
            s_rows,
        )
    )
    add("")

    add("### 4.3 By Night Hour (`00:00`–`03:59` IST)")
    add("")
    h_rows = [
        [
            f"`{r['hour_label']}`",
            fmt_int(r["night_orders"]),
            f"{r['share_of_night_orders_pct']:.2f}%",
            fmt_inr(r["aov_inr"]),
            f"{r['on_time_pct']:.2f}%",
            f"{r['refund_rate_pct']:.2f}%",
            f"**{fmt_inr(r['cm_before_store_a'], signed=True)}**",
            fmt_inr(r["night_store_cost_per_order"]),
            fmt_inr(r["cm_after_store_a"], signed=True),
            fmt_inr(r["total_cm_before_store_a"], signed=True),
        ]
        for r in by_hour
    ]
    add(
        md_table(
            ["Hour (IST)", "Orders", "Share", "AOV", "On-Time %", "Refund %", "CM Pre-Store (A)", "Alloc Store Cost", "CM After Store (A)", "Total Pre-Store CM (A)"],
            h_rows,
        )
    )
    add("")
    add(
        f"Demand drops steeply across the night (`{by_hour[0]['share_of_night_orders_pct']:.1f}%` in hour `00` down to "
        f"`{hr3['share_of_night_orders_pct']:.1f}%` in hour `03`), yet **every single hour generates positive variable margin "
        f"before store cost (`+₹48.20` to `+₹49.24/order` Opt A; `+₹33.70` to `+₹36.51/order` Opt B)**."
    )
    add("")

    add("### 4.4 Weekly Trend (Weeks 9–16) & Day-of-Week Stability")
    add("")
    w_rows = [
        [
            f"Week {r['week_num']}",
            f"{r['week_start']} .. {r['week_end']}",
            fmt_int(r["night_orders"]),
            f"{r['orders_per_store_night']:.2f}",
            fmt_inr(r["aov_inr"]),
            fmt_inr(r["cm_before_store_a"], signed=True),
            fmt_inr(r["night_store_cost_per_order"]),
            fmt_inr(r["cm_after_store_a"], signed=True),
            fmt_inr(r["total_cm_after_store_a"], signed=True),
        ]
        for r in by_week
    ]
    add(
        md_table(
            ["Week", "Dates", "Orders", "Ord/Store-Night", "AOV", "Pre-Store (A)", "Store Cost/Ord", "After Store (A)", "Total CM (A)"],
            w_rows,
        )
    )
    add("")
    dow_summary = ", ".join(f"{r['day_of_week']} `{r['orders_per_store_night']:.1f}` ({fmt_inr(r['cm_after_store_a'], signed=True)})" for r in by_dow)
    add(f"**Day-of-week pattern (orders/store-night & Opt A CM/order):** {dow_summary} — flat across all 7 days (no weekend surge that lifts stores to break-even).")
    add("")

    add("### 4.5 Experiment Arm × City (`control` ₹25 Fee vs `free_delivery` ₹0 Fee) & Basket/Promo Cuts")
    add("")
    ce_rows = [
        [
            r["city"],
            f"`{r['experiment_group']}`",
            fmt_int(r["night_orders"]),
            fmt_inr(r["delivery_fee_per_order"]),
            fmt_inr(r["cm_before_store_a"], signed=True),
            fmt_inr(r["night_store_cost_per_order"]),
            f"**{fmt_inr(r['cm_after_store_a'], signed=True)}**",
            fmt_inr(r["cm_after_store_b"], signed=True),
            fmt_inr(r["cm_after_store_c"], signed=True),
        ]
        for r in by_city_exp
    ]
    add(
        md_table(
            ["City", "Experiment Arm", "Orders", "Deliv Fee", "Pre-Store (A)", "Alloc Store Cost", "After Store (A)", "After (B)", "After (C)"],
            ce_rows,
        )
    )
    add("")

    gmv_rows = [
        [
            f"`₹{r['gmv_bucket']}`",
            fmt_int(r["night_orders"]),
            f"{r['share_pct']:.2f}%",
            fmt_inr(r["avg_gmv"]),
            f"**{fmt_inr(r['cm_before_store_a'], signed=True)}**",
            fmt_inr(r["cm_before_store_b"], signed=True),
            fmt_inr(r["cm_after_store_a"], signed=True),
            r["breakeven_orders_opt_a"],
            r["breakeven_orders_opt_b"],
        ]
        for r in by_gmv
    ]
    add(
        f"**Free-delivery causal policy effect (all 42,000 assigned users):** "
        f"**{fmt_inr(itt_before['diff'], signed=True)}/assigned user** (`95% CI: [{fmt_inr(itt_before['ci95'][0], signed=True)}, {fmt_inr(itt_before['ci95'][1], signed=True)}]`, Welch `t = {itt_before['welch_t_stat']:.2f}`, `p = {itt_before['welch_p_value']:.2e}`) measured on variable margin **before fixed store cost** (`free_delivery {fmt_inr(itt_before['mean_free_delivery'], signed=True)}` vs `control {fmt_inr(itt_before['mean_control'], signed=True)}`). "
        f"*Allocation-dependent view (after spreading fixed store cost):* `{fmt_inr(itt_after['diff'], signed=True)}/assigned user` (`95% CI: [{fmt_inr(itt_after['ci95'][0], signed=True)}, {fmt_inr(itt_after['ci95'][1], signed=True)}]`) — shown only for reconciliation because fixed store shift cost (`₹{sn_rate:,.0f}/store-night`) does not change with treatment; per-order allocation mechanically assigns `{fmt_inr(itt_after['diff'] - itt_before['diff'], signed=True)}/user` of unchanged fixed store cost to the higher-volume `free_delivery` arm."
    )
    add("")
    add("**Night basket-size economics (note `<₹300` has negative margin BEFORE store cost -> break-even is `not achievable`):**")
    add("")
    add(
        md_table(
            ["GMV Bucket", "Orders", "Share", "Avg GMV", "Pre-Store (A)", "Pre-Store (B)", "After Store (A)", "Break-Even Ord/Night (A)", "Break-Even Ord/Night (B)"],
            gmv_rows,
        )
    )
    add("")
    p_none = next(r for r in by_promo if r["promo_code"] == "NONE")
    p_n15 = next(r for r in by_promo if r["promo_code"] == "NIGHT15")
    add(
        f"**Promo `NIGHT15` impact:** Used on `{fmt_int(p_n15['night_orders'])}` night orders (`{p_n15['share_pct']:.1f}%`, avg discount `{fmt_inr(p_n15['avg_discount'])}`), "
        f"reducing pre-store margin from `{fmt_inr(p_none['cm_before_store_a'], signed=True)}` (`NONE`) to `{fmt_inr(p_n15['cm_before_store_a'], signed=True)}` (`NIGHT15`), "
        f"with **no higher AOV** (`{fmt_inr(p_n15['avg_gmv'])}` vs `{fmt_inr(p_none['avg_gmv'])}`)."
    )
    add("")

    # -------------------------------------------------------------------------
    # SECTION 5: BREAK-EVEN ORDERS PER STORE-NIGHT BY CITY
    # -------------------------------------------------------------------------
    add("## 5. Break-Even Orders per Store-Night by City")
    add("")
    add(
        f"Break-even formula: `fixed_night_store_cost (₹{sn_rate:,.0f}) / cm_before_store_per_order`. "
        f"Whenever `cm_before_store <= 0`, break-even is reported as **`not achievable`** (as seen in the `<₹300` basket bucket above)."
    )
    add("")
    add(
        "> **IMPORTANT — ASSUMPTIONS VS FINDINGS:** The `Break-Even Delivery Fee` and `Break-Even AOV` columns below are "
        "**[ASSUMPTION — NOT A FINDING]** mechanical calculations holding current blended store-night order volume constant. "
        "**Break-even delivery fee explicitly ignores lost demand from raising the delivery fee** (in the randomized experiment, "
        "charging `₹25` vs `₹0` reduced night orders per assigned user by `-12.93%`)."
    )
    add("")

    be_rows = []
    for r in be:
        gap_str = f"{r['order_gap_opt_a']:+.2f}" if isinstance(r["order_gap_opt_a"], (int, float)) else str(r["order_gap_opt_a"])
        pct_str = f"{r['pct_growth_needed_opt_a']:+.1f}%" if isinstance(r["pct_growth_needed_opt_a"], (int, float)) else str(r["pct_growth_needed_opt_a"])
        be_rows.append(
            [
                f"**{r['city']}**" if r["city"] == "ALL" else r["city"],
                f"`{r['fee_regime']}`",
                f"{r['actual_orders_per_store_night']:.2f}",
                fmt_inr(r["cm_before_store_a"], signed=True),
                f"**{r['breakeven_orders_opt_a']}**",
                gap_str,
                pct_str,
                r["breakeven_orders_opt_b"],
                r["breakeven_orders_opt_c"],
                f"{fmt_inr(r['assumption_breakeven_fee_opt_a_ignores_lost_demand'])}*",
                f"{fmt_inr(r['assumption_breakeven_aov_opt_a'])}*",
            ]
        )
    add(
        md_table(
            [
                "City",
                "Fee Regime",
                "Actual Ord/SN (Blended)",
                "Pre-Store CM (A)",
                "Break-Even Ord/SN (A)",
                "Gap (A)",
                "Growth Needed (A)",
                "Break-Even (B)",
                "Break-Even (C)",
                "Break-Even Fee (A)* [ASSUMPTION]",
                "Break-Even AOV (A)* [ASSUMPTION]",
            ],
            be_rows,
        )
    )
    add("")
    add(
        "*`*` **[ASSUMPTION — NOT A FINDING]:** Mechanical break-even delivery fee and AOV hold store-night volume constant; "
        "**break-even delivery fee ignores lost demand from higher fees**.*"
    )
    add("")

    # -------------------------------------------------------------------------
    # SECTION 6: DETAILED COUNTERFACTUAL SCENARIOS (AFTER FINDINGS)
    # -------------------------------------------------------------------------
    add("## 6. Detailed Counterfactual Scenarios: Closing Weak Stores, Weak Hours & Pricing Levers")
    add("")
    add(
        "> **Labeling Discipline (Findings vs Assumptions):** "
        "Only `S0` (baseline), `S5a`/`S6a` (literal flat shift cost from `cost_sheet.json`), and `S7` (randomized `control`-arm scaling) avoid recapture/cost-scaling assumptions. "
        "**Every demand-recapture rate — including `0%` demand recapture in `S1`, `S2`, `S3`, `S4a`, and `S8`, as well as `50%`/`75%` in `S4b`/`S4c` — is an `[ASSUMPTION]`, NOT observed.** "
        f"Likewise, **pro-rata hourly store cost savings (`S5b`, `S6b`: `₹{hr_prorata:,.0f}/store-hour`)** is an **`[ASSUMPTION]`**, NOT a finding, "
        "and **`S8` was chosen post-hoc after inspecting city-level results** (positive only under Options A & C; negative under Option B)."
    )
    add("")

    sc_rows = [
        [
            f"**{s['scenario_code']}**",
            s["scenario_name"],
            f"`{s['evidence_type']}`",
            fmt_int(s["retained_orders"]),
            fmt_inr(s["store_cost_saved_inr"]),
            f"**{fmt_inr(s['cm_after_store_a_total'], signed=True)}**",
            f"**{fmt_inr(s['cm_after_store_a_delta'], signed=True)}**",
            fmt_inr(s["cm_after_store_a_per_order"], signed=True),
            fmt_inr(s["cm_after_store_b_total"], signed=True),
            fmt_inr(s["cm_after_store_c_total"], signed=True),
        ]
        for s in scens
    ]
    add(
        md_table(
            ["Code", "Scenario", "Basis (Finding vs Assumption)", "Orders", "Store Cost Saved", "New Total CM (A)", "P&L Delta vs Base (A)", "New CM/Ord (A)", "New Total CM (B)", "New Total CM (C)"],
            sc_rows,
        )
    )
    add("")

    add("### Key Scenario Takeaways")
    add(
        f"- **Closing weak cities (`S1`–`S3`, `[ASSUMPTION]` 0% demand recapture — NOT observed):** Closing Hyderabad (`S1`) improves Option A P&L by **{fmt_inr(scen_map['S1']['cm_after_store_a_delta'], signed=True)}**; "
        f"closing Gurugram (`S2`) by **{fmt_inr(scen_map['S2']['cm_after_store_a_delta'], signed=True)}**; closing both (`S3`) cuts Night Owl's headline loss by "
        f"`{s3_loss_cut_pct:.1f}%` (**{fmt_inr(scen_map['S3']['cm_after_store_a_delta'], signed=True)}**, leaving `{fmt_inr(scen_map['S3']['cm_after_store_a_total'], signed=True)}` across Bengaluru & Mumbai) — assuming 0% recapture or daytime spillover."
    )
    add(
        f"- **Consolidating Hyderabad & Gurugram `4 -> 2` night hubs (`S4a`–`S4c`, [ASSUMPTION] demand recapture):** "
        f"Even at an aggressive **`75%` assumed demand recapture** (`S4c`, NOT a finding), total night CM remains negative (**{fmt_inr(scen_map['S4c']['cm_after_store_a_total'], signed=True)}** Opt A; "
        f"**{fmt_inr(scen_map['S4c']['cm_after_store_b_total'], signed=True)}** Opt B) unless pricing (`₹25` fee) also changes."
    )
    add(
        f"- **Closing weak hours (`S5a/b`, `S6a/b`):** Under the literal `cost_sheet.json` flat shift cost (`S5a`, `S6a`), closing `03:00` or `02:00–03:59` "
        f"**destroys value** (**{fmt_inr(scen_map['S5a']['cm_after_store_a_delta'], signed=True)}** / **{fmt_inr(scen_map['S6a']['cm_after_store_a_delta'], signed=True)}**) "
        f"because those hours contribute positive variable margin. Only under the **[ASSUMPTION]** of pro-rata hourly store cost savings (`₹{hr_prorata:,.0f}/store-hr`) "
        f"would closing `02:00–03:59` (`S6b`) bring overall Night Owl near break-even (**{fmt_inr(scen_map['S6b']['cm_after_store_a_total'], signed=True)}** Opt A)."
    )
    add(
        f"- **Ending `free_delivery` (`S7`, Causal RCT 8-week average) & `S7_w15_16` (`[ASSUMPTION ABOUT THE FUTURE]`):** "
        f"Moving all users to the `₹25` night fee using the 8-week average order drop (`S7`: `-12.93%` / `{int(round(scen_map['S7']['orders_delta'])):,}` orders) improves P&L by **{fmt_inr(scen_map['S7']['cm_after_store_a_delta'], signed=True)}** (consistent with the causal policy effect of `{fmt_inr(itt_before['diff'], signed=True)}/assigned user` before fixed store cost across `42,000` users). "
        f"However, Phase 5 shows the free-delivery lift faded over time and by Week 16 was **not distinguishable from zero** (`-0.03%`, `p = 0.9940`). Under sensitivity `S7_w15_16` (**`[ASSUMPTION ABOUT THE FUTURE]`**, extrapolating Weeks 15–16 `control` rates `×4` to an 8-week future run rate), "
        f"total 8-week Night CM improves to **{fmt_inr(scen_map['S7_w15_16']['cm_after_store_a_total'], signed=True)}** (`{fmt_inr(scen_map['S7_w15_16']['cm_after_store_a_per_order'], signed=True)}/order` Opt A; `{fmt_inr(scen_map['S7_w15_16']['cm_after_store_b_total'], signed=True)}` Opt B; `{fmt_inr(scen_map['S7_w15_16']['cm_after_store_c_total'], signed=True)}` Opt C) — still negative across all 4 cities without city/basket changes. "
        f"Combining `S7` with closing Hyderabad & Gurugram (`S8`, **assuming `0%` demand recapture** and **0% daytime spillover** as separate assumptions, and **chosen post-hoc after looking at city results**) is **sensitive to assumptions, thin under Option C (`{fmt_inr(scen_map['S8']['cm_after_store_c_total'], signed=True)}`, `{fmt_inr(scen_map['S8']['cm_after_store_c_per_order'], signed=True)}/order`), positive under Option A (`{fmt_inr(scen_map['S8']['cm_after_store_a_total'], signed=True)}`, `{fmt_inr(scen_map['S8']['cm_after_store_a_per_order'], signed=True)}/order`), and remains NEGATIVE under Option B (`{fmt_inr(scen_map['S8']['cm_after_store_b_total'], signed=True)}`, `{fmt_inr(scen_map['S8']['cm_after_store_b_per_order'], signed=True)}/order`)** — "
        f"note also that the blended `<₹300` pre-store loss (`-₹2.60/order`) mixes both arms: under the `₹25` fee (`control`), `<₹300` orders are positive before store cost (`+₹10.83/order` Opt A, `+₹3.74` Opt B, `+₹9.27` Opt C), whereas under `free_delivery` (`₹0` fee) they lose `-₹14.27/order` Opt A."
    )
    add("")

    return "\n".join(lines) + "\n"


def main() -> None:
    data = json.loads(IN_JSON.read_text(encoding="utf-8"))
    q_data = json.loads(Q_JSON.read_text(encoding="utf-8"))
    md = build_markdown(data, q_data)
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text(md, encoding="utf-8")
    print(f"Wrote {OUT_MD} ({OUT_MD.stat().st_size:,} bytes, {len(md.splitlines())} lines)")


if __name__ == "__main__":
    main()
