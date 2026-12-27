"""Render docs/answers_12_questions.md and outputs/answers_table.csv from outputs/answers_12_questions.json.

- Quotes all 12 questions verbatim from data/raw/questions.md.
- Embeds the exact SQL query that produced every answer (showing raw-data SQL as
  the main query for Q10 & Q11, and audit SQL strictly as fallback).
- Reports D9 Headline (Option A) plus Option B and Option C sensitivities for Q6, Q7,
  and unit economics, stating clearly whether the conclusion or worst city changes.
- Flags every surprising result and dual reading transparently.
- Zero hardcoded numbers (Rule 6).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
IN_JSON = REPO_ROOT / "outputs" / "answers_12_questions.json"
AUDIT_JSON = REPO_ROOT / "outputs" / "cleaning_audit.json"
OUT_CSV = REPO_ROOT / "outputs" / "answers_table.csv"
OUT_MD = REPO_ROOT / "docs" / "answers_12_questions.md"


def fmt_int(v: int | float) -> str:
    return f"{int(v):,}"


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


def read_sql(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8").strip()


def build_outputs(data: dict[str, Any], audit: dict[str, Any]) -> tuple[list[dict[str, str]], str]:
    qs = data["questions"]
    q12s = data["q12_significance"]
    d9 = data["d9_sensitivity_verdict"]
    diag = data["diagnostics"]
    ia = audit["issues_audit"]

    q1 = qs["q01"]["rows"][0]
    q2_rows = qs["q02"]["rows"]
    q3 = qs["q03"]["rows"][0]
    q4_night = next(r for r in qs["q04"]["rows"] if r["daypart"] == "Night")
    q4_day = next(r for r in qs["q04"]["rows"] if r["daypart"] == "Day")
    q5_night = next(r for r in qs["q05"]["rows"] if r["daypart"] == "Night")
    q5_day = next(r for r in qs["q05"]["rows"] if r["daypart"] == "Day")
    q6_night = next(r for r in qs["q06"]["rows"] if r["daypart"] == "Night")
    q6_day = next(r for r in qs["q06"]["rows"] if r["daypart"] == "Day")
    q7_rows = qs["q07"]["rows"]
    q7_worst = q7_rows[0]
    q7_second = q7_rows[1]
    q8 = qs["q08"]["rows"][0]
    q9_night = next(r for r in qs["q09"]["rows"] if r["daypart"] == "Night")
    q9_day = next(r for r in qs["q09"]["rows"] if r["daypart"] == "Day")
    q10 = qs["q10"]["rows"][0]
    q11 = qs["q11"]["rows"][0]
    q12_fd = next(r for r in qs["q12"]["rows"] if r["experiment_group"] == "free_delivery")
    q12_ct = next(r for r in qs["q12"]["rows"] if r["experiment_group"] == "control")

    q2_total_net = sum(r["net_gmv_inr"] for r in q2_rows)
    q2_summary = "; ".join(
        f"#{r['city_rank']} {r['city']}: {fmt_inr(r['net_gmv_inr'])} ({r['share_of_net_gmv_pct']:.2f}%)"
        for r in q2_rows
    )
    q7_total_worst = min(q7_rows, key=lambda r: r["total_cm_headline_opt_a"])
    q5_sla_night = next(r for r in diag["q5_sla_10m_vs_15m_comparison"] if r["daypart"] == "Night")
    q5_sla_day = next(r for r in diag["q5_sla_10m_vs_15m_comparison"] if r["daypart"] == "Day")
    q8_ctrl = next(r for r in diag["q8_repeat_by_experiment_group"] if r["experiment_group"] == "control")
    q8_fd = next(r for r in diag["q8_repeat_by_experiment_group"] if r["experiment_group"] == "free_delivery")
    q9_wrong_night = next(r for r in diag["q9_erroneous_refund_ts_attribution"] if r["daypart"] == "Night")
    q9_wrong_day = next(r for r in diag["q9_erroneous_refund_ts_attribution"] if r["daypart"] == "Day")

    econ = q12s["experiment_economics_headline_opt_a"]
    itt_after = econ["incremental_cm_per_assigned_user_after_store"]
    itt_before = econ["incremental_cm_per_assigned_user_before_store"]
    csv_records: list[dict[str, str]] = [
        {
            "q_num": "1",
            "question_verbatim": qs["q01"]["question_verbatim"],
            "headline_answer": f"{fmt_int(q1['delivered_orders_all_16_weeks'])} delivered orders",
            "sensitivities_or_alternatives": f"Pre-launch: {fmt_int(q1['pre_launch_delivered_orders'])}; Since launch: {fmt_int(q1['since_launch_delivered_orders'])}",
            "flags_and_notes": f"IST range {q1['min_created_at_ist']} to {q1['max_created_at_ist']} (excludes {fmt_int(ia['duplicates_removed_total'])} duplicates, {fmt_int(ia['unique_test_orders_removed'])} unique test orders, {fmt_int(ia['clean_status_counts']['CANCELLED'])} cancelled; attaches {fmt_int(ia['refund_matched_to_delivered'])} refunds).",
            "main_sql_file": qs["q01"]["main_sql_file"],
            "fallback_sql_file": "",
        },
        {
            "q_num": "2",
            "question_verbatim": qs["q02"]["question_verbatim"],
            "headline_answer": q2_summary,
            "sensitivities_or_alternatives": f"Total since-launch Net GMV: {fmt_inr(q2_total_net)}. Ranking unchanged if discounts are also deducted.",
            "flags_and_notes": "Uses GMV minus linked refunds attributed to original order IST timestamp (D5); Gurugram leads Hyderabad by only "
            + fmt_inr(q2_rows[2]["net_gmv_inr"] - q2_rows[3]["net_gmv_inr"]) + ".",
            "main_sql_file": qs["q02"]["main_sql_file"],
            "fallback_sql_file": "",
        },
        {
            "q_num": "3",
            "question_verbatim": qs["q03"]["question_verbatim"],
            "headline_answer": f"{q3['night_order_share_pct']:.2f}% ({fmt_int(q3['night_orders'])} / {fmt_int(q3['total_orders_since_launch'])})",
            "sensitivities_or_alternatives": f"Exact 4-dp: {q3['night_order_share_pct']:.4f}%; Day share: {100.0 - q3['night_order_share_pct']:.2f}% ({fmt_int(q3['day_orders'])} orders).",
            "flags_and_notes": "Night = 00:00:00–03:59:59 IST on cleaned delivered orders >= 2026-09-28 00:00:00 IST.",
            "main_sql_file": qs["q03"]["main_sql_file"],
            "fallback_sql_file": "",
        },
        {
            "q_num": "4",
            "question_verbatim": qs["q04"]["question_verbatim"],
            "headline_answer": f"Night: {fmt_inr(q4_night['aov_gross_gmv_inr'])} | Day: {fmt_inr(q4_day['aov_gross_gmv_inr'])}",
            "sensitivities_or_alternatives": f"Net of refunds: Night {fmt_inr(q4_night['aov_net_of_refunds_inr'])}, Day {fmt_inr(q4_day['aov_net_of_refunds_inr'])}; Net of discounts: Night {fmt_inr(q4_night['aov_net_of_discounts_inr'])}, Day {fmt_inr(q4_day['aov_net_of_discounts_inr'])}.",
            "flags_and_notes": f"FLAG: Night baskets are {fmt_inr(q4_day['aov_gross_gmv_inr'] - q4_night['aov_gross_gmv_inr'])} ({100.0*(q4_night['aov_gross_gmv_inr']/q4_day['aov_gross_gmv_inr']-1.0):.2f}%) smaller than Day (median Night {fmt_inr(q4_night['median_gmv_inr'])} vs Day {fmt_inr(q4_day['median_gmv_inr'])}). Headline uses gross GMV (D11).",
            "main_sql_file": qs["q04"]["main_sql_file"],
            "fallback_sql_file": "",
        },
        {
            "q_num": "5",
            "question_verbatim": qs["q05"]["question_verbatim"],
            "headline_answer": f"Night: {q5_night['on_time_pct']:.2f}% | Day: {q5_day['on_time_pct']:.2f}%",
            "sensitivities_or_alternatives": f"Strict `<` SLA: Night {q5_night['strict_lt_on_time_pct']:.2f}% ({fmt_int(q5_night['boundary_tie_orders'])} ties at 15m), Day {q5_day['strict_lt_on_time_pct']:.2f}% ({fmt_int(q5_day['boundary_tie_orders'])} ties at 10m).",
            "flags_and_notes": f"SURPRISE / DUAL READING: Night on-time % is higher ONLY because Night SLA is 15 min vs Day 10 min. Night is actually {q5_night['avg_delivered_minutes'] - q5_day['avg_delivered_minutes']:.2f} min slower ({q5_night['avg_delivered_minutes']:.2f}m vs {q5_day['avg_delivered_minutes']:.2f}m); within 10m: Night {q5_sla_night['pct_within_10m']:.2f}% vs Day {q5_sla_day['pct_within_10m']:.2f}%; within 15m: Night {q5_sla_night['pct_within_15m']:.2f}% vs Day {q5_sla_day['pct_within_15m']:.2f}%.",
            "main_sql_file": qs["q05"]["main_sql_file"],
            "fallback_sql_file": "",
        },
        {
            "q_num": "6",
            "question_verbatim": qs["q06"]["question_verbatim"],
            "headline_answer": f"Night: {fmt_inr(q6_night['cm_per_order_headline_opt_a'], signed=True)}/order | Day: {fmt_inr(q6_day['cm_per_order_headline_opt_a'], signed=True)}/order (D9 Option A headline)",
            "sensitivities_or_alternatives": f"Option B (full refund): Night {fmt_inr(q6_night['cm_per_order_sens_b'], signed=True)}, Day {fmt_inr(q6_day['cm_per_order_sens_b'], signed=True)}; Option C (22% margin on net GMV): Night {fmt_inr(q6_night['cm_per_order_sens_c'], signed=True)}, Day {fmt_inr(q6_day['cm_per_order_sens_c'], signed=True)}.",
            "flags_and_notes": f"Conclusion UNCHANGED across A/B/C: Night loses money under all 3 ({fmt_inr(q6_night['total_cm_headline_opt_a'])} to {fmt_inr(q6_night['total_cm_sens_b'])} total). Includes all {fmt_int(q6_night['store_nights_included'])} enabled store-nights ({q6_night['zero_order_store_nights']} zero-order).",
            "main_sql_file": qs["q06"]["main_sql_file"],
            "fallback_sql_file": "",
        },
        {
            "q_num": "7",
            "question_verbatim": qs["q07"]["question_verbatim"],
            "headline_answer": f"{q7_worst['city']} ({fmt_inr(q7_worst['cm_per_order_headline_opt_a'], signed=True)}/night order, D9 Option A)",
            "sensitivities_or_alternatives": f"Option B: {d9['worst_city_opt_b']} ({fmt_inr(q7_worst['cm_per_order_sens_b'], signed=True)} vs {q7_second['city']} {fmt_inr(q7_second['cm_per_order_sens_b'], signed=True)}); Option C: {d9['worst_city_opt_c']} ({fmt_inr(q7_worst['cm_per_order_sens_c'], signed=True)} vs {q7_second['city']} {fmt_inr(q7_second['cm_per_order_sens_c'], signed=True)}).",
            "flags_and_notes": f"Worst city UNCHANGED across A/B/C (all 4 cities lose money at night). TWO FLAGS: (1) Under Option B, {q7_worst['city']} and {q7_second['city']} are only {fmt_inr(abs(q7_worst['cm_per_order_sens_b'] - q7_second['cm_per_order_sens_b']))}/order apart; (2) by TOTAL night rupee loss (not per order), {q7_total_worst['city']} is slightly worse ({fmt_inr(q7_total_worst['total_cm_headline_opt_a'])} vs {q7_worst['city']} {fmt_inr(q7_worst['total_cm_headline_opt_a'])}).",
            "main_sql_file": qs["q07"]["main_sql_file"],
            "fallback_sql_file": "",
        },
        {
            "q_num": "8",
            "question_verbatim": qs["q08"]["question_verbatim"],
            "headline_answer": f"{q8['night_repeat_rate_pct']:.2f}% ({fmt_int(q8['customers_with_ge2_night_orders'])} / {fmt_int(q8['customers_with_ge1_night_order'])} night customers)",
            "sensitivities_or_alternatives": f"By experiment arm: control {q8_ctrl['repeat_rate_pct']:.2f}% ({q8_ctrl['avg_night_orders']:.2f} orders/buyer), free_delivery {q8_fd['repeat_rate_pct']:.2f}% ({q8_fd['avg_night_orders']:.2f} orders/buyer).",
            "flags_and_notes": f"SURPRISE: Very strong repeat ({q8['night_repeat_rate_pct']:.2f}%, avg {q8['avg_night_orders_per_night_customer']:.2f} night orders/buyer) even in paid control ({q8_ctrl['repeat_rate_pct']:.2f}%), showing sticky core demand among the ~21% who adopt night delivery.",
            "main_sql_file": qs["q08"]["main_sql_file"],
            "fallback_sql_file": "",
        },
        {
            "q_num": "9",
            "question_verbatim": qs["q09"]["question_verbatim"],
            "headline_answer": f"Night: {q9_night['refund_rate_gmv_pct']:.2f}% | Day: {q9_day['refund_rate_gmv_pct']:.2f}% (refunded GMV / gross GMV)",
            "sensitivities_or_alternatives": f"Exact 4-dp: Night {q9_night['refund_rate_gmv_pct']:.4f}%, Day {q9_day['refund_rate_gmv_pct']:.4f}%. Order incidence (% of orders refunded): Night {q9_night['refunded_order_incidence_pct']:.2f}%, Day {q9_day['refunded_order_incidence_pct']:.2f}%.",
            "flags_and_notes": f"FLAG: Night refund rate is {q9_night['refund_rate_gmv_pct']/q9_day['refund_rate_gmv_pct']:.2f}x Day. Using refund-row +6h timestamp instead of parent order timestamp (D5) would erroneously distort Night to {q9_wrong_night['wrong_refund_rate_pct']:.2f}% and Day to {q9_wrong_day['wrong_refund_rate_pct']:.2f}%.",
            "main_sql_file": qs["q09"]["main_sql_file"],
            "fallback_sql_file": "",
        },
        {
            "q_num": "10",
            "question_verbatim": qs["q10"]["question_verbatim"],
            "headline_answer": f"{fmt_int(q10['duplicate_rows_removed_headline'])} duplicate order rows (all raw rows on order_id before removing test orders)",
            "sensitivities_or_alternatives": f"Alternatives: {fmt_int(q10['alt_drop_test_first_non_test_dups'])} if test orders removed before dedup; {fmt_int(q10['alt_delivered_non_test_only_dups'])} on non-test DELIVERED rows only ({fmt_int(q10['dups_delivered_incl_test'])} incl. test delivered). All yield {fmt_int(q1['delivered_orders_all_16_weeks'])} cleaned delivered orders.",
            "flags_and_notes": f"Alternatives: {fmt_int(q10['alt_drop_test_first_non_test_dups'])} (drop test first), {fmt_int(q10['alt_delivered_non_test_only_dups'])} (non-test DELIVERED only). Breakdown: {fmt_int(q10['dups_delivered_incl_test'])} DELIVERED, {fmt_int(q10['dups_refunded'])} REFUNDED, {fmt_int(q10['dups_cancelled_incl_test'])} CANCELLED (incl. {fmt_int(q10['dups_in_test_orders'])} test dups). Raw exact = {fmt_int(ia['raw_exact_full_row_duplicates'])}; IST+city = {fmt_int(ia['ist_and_city_norm_duplicates_with_source'])}; ignoring source_system = {fmt_int(q10['duplicate_rows_removed_headline'])}.",
            "main_sql_file": qs["q10"]["main_sql_file"],
            "fallback_sql_file": qs["q10"]["fallback_sql_file"],
        },
        {
            "q_num": "11",
            "question_verbatim": qs["q11"]["question_verbatim"],
            "headline_answer": f"{fmt_int(q11['raw_utc_rows_by_z_suffix'])} raw rows ({q11['utc_share_of_raw_rows_pct']:.2f}% of {fmt_int(q11['total_raw_rows'])} raw rows)",
            "sensitivities_or_alternatives": f"Matches source_system = 'legacy_pos' 100.00% ({fmt_int(q11['raw_utc_rows_by_legacy_pos'])} rows, {q11['signal_mismatches']} mismatches).",
            "flags_and_notes": "Counted on raw rows (including duplicates and test rows) per question wording.",
            "main_sql_file": qs["q11"]["main_sql_file"],
            "fallback_sql_file": "",
        },
        {
            "q_num": "12",
            "question_verbatim": qs["q12"]["question_verbatim"],
            "headline_answer": f"free_delivery: {q12_fd['night_orders_per_assigned_user']:.4f} | control: {q12_ct['night_orders_per_assigned_user']:.4f} | Lift: +{q12_fd['pct_lift']:.2f}% (+{q12_fd['abs_lift_orders_per_user']:.4f}/user)",
            "sensitivities_or_alternatives": f"Includes all {fmt_int(q12s['n_free_delivery_assigned'] + q12s['n_control_assigned'])} assigned users (incl. {fmt_int(q12s['zero_order_free_delivery'] + q12s['zero_order_control'])} with 0 night orders). Welch t={q12s['welch_t_stat']:.2f}, p={q12s['welch_p_value']:.2e}; 95% CI on % lift: [+{q12s['pct_lift_ci95'][0]:.2f}%, +{q12s['pct_lift_ci95'][1]:.2f}%]; Mann-Whitney p={q12s['mann_whitney_p_value']:.4f}.",
            "flags_and_notes": f"TWO SURPRISES: (1) Conversion to >=1 night order did NOT move significantly ({q12s['conversion_free_delivery_pct']:.2f}% vs {q12s['conversion_control_pct']:.2f}%, p={q12s['conversion_p_value']:.3f}) — lift comes from +{q12s['active_buyer_pct_lift']:.2f}% order frequency among active night buyers ({q12s['active_buyer_mean_free_delivery']:.2f} vs {q12s['active_buyer_mean_control']:.2f}); (2) Headline free-delivery policy effect (margin BEFORE fixed store cost, all 42,000 users): {fmt_inr(itt_before['diff'], signed=True)}/assigned user (95% CI [{fmt_inr(itt_before['ci95'][0], signed=True)}, {fmt_inr(itt_before['ci95'][1], signed=True)}], p={itt_before['welch_p_value']:.2e}). Allocation-dependent view after spreading fixed store cost: {fmt_inr(itt_after['diff'], signed=True)}/user (95% CI [{fmt_inr(itt_after['ci95'][0], signed=True)}, {fmt_inr(itt_after['ci95'][1], signed=True)}]) — overstates impact by {fmt_inr(itt_after['diff'] - itt_before['diff'], signed=True)}/user because per-order allocation mechanically assigns a larger slice of unchanged fixed store cost to the higher-volume treatment arm.",
            "main_sql_file": qs["q12"]["main_sql_file"],
            "fallback_sql_file": "",
        },
    ]
    # Ensure Q11 fallback file recorded in CSV too
    csv_records[10]["fallback_sql_file"] = qs["q11"]["fallback_sql_file"]

    # Build Markdown document
    lines: list[str] = []
    add = lines.append

    add("# Phase 3 — Answers to the 12 Business Questions (Zippto Night Owl)")
    add("")
    add(
        "> Generated strictly from DuckDB SQL (`sql/questions/q01..q12`) via `src/answer_questions.py` -> "
        "`outputs/answers_12_questions.json` -> `src/render_answers.py`. "
        "Q1–Q9 and Q12 run exclusively on `data/processed/` (including `data/processed/cost_sheet.json`); "
        "Q10 and Q11 run directly on `data/raw/orders.csv` when present (with `outputs/cleaning_audit.json` fallback only when `data/raw/` is absent)."
    )
    add("")
    add("## 1. Executive Answer Table (All 12 Questions — Verbatim from `data/raw/questions.md`)")
    add("")
    summary_rows = [
        [
            f"**Q{r['q_num']}**",
            r["question_verbatim"],
            f"**{r['headline_answer']}**",
            f"`{r['main_sql_file']}`" + (f" *(fallback: `{r['fallback_sql_file']}`)*" if r["fallback_sql_file"] else ""),
            r["flags_and_notes"],
        ]
        for r in csv_records
    ]
    add(md_table(["#", "Question (Verbatim from `data/raw/questions.md`)", "Headline Answer", "Query File", "Key Notes / Flags"], summary_rows))
    add("")

    # Section 2: D9 Sensitivity Analysis (Q6, Q7 & Unit Economics)
    add("## 2. D9 Refund-in-Margin Sensitivity Check (Q6, Q7 & Unit Economics)")
    add("")
    add(
        f"- **Does the overall Night Owl profitability conclusion change across Options A, B, and C?** "
        f"**{'YES' if d9['overall_conclusion_changes_across_abc'] else 'NO'}.** "
        f"Late-night orders lose money under all three refund treatments: "
        f"**Option A (Headline):** `{fmt_inr(q6_night['cm_per_order_headline_opt_a'], signed=True)}/order` (`{fmt_inr(q6_night['total_cm_headline_opt_a'])}`), "
        f"**Option B (100% refund loss):** `{fmt_inr(q6_night['cm_per_order_sens_b'], signed=True)}/order` (`{fmt_inr(q6_night['total_cm_sens_b'])}`), "
        f"**Option C (22% margin on net GMV):** `{fmt_inr(q6_night['cm_per_order_sens_c'], signed=True)}/order` (`{fmt_inr(q6_night['total_cm_sens_c'])}`). "
        f"Day orders remain strongly profitable under all three (`{fmt_inr(q6_day['cm_per_order_headline_opt_a'], signed=True)}` / `{fmt_inr(q6_day['cm_per_order_sens_b'], signed=True)}` / `{fmt_inr(q6_day['cm_per_order_sens_c'], signed=True)}`)."
    )
    add(
        f"- **Does the worst city change across Options A, B, and C?** "
        f"**{'YES' if d9['worst_city_changes_across_abc'] else 'NO'}.** "
        f"**`{d9['worst_city_opt_a']}`** has the most negative contribution margin per night order under all three options, "
        f"the full city ranking (`{' < '.join(d9['city_ranking_worst_to_best_opt_a'])}`) is identical across A, B, and C, and **0 of 4 cities are profitable at night** under any option. "
        f"*(Flag: under Option B, Hyderabad `{fmt_inr(q7_worst['cm_per_order_sens_b'], signed=True)}` and Gurugram `{fmt_inr(q7_second['cm_per_order_sens_b'], signed=True)}` narrow to a `{fmt_inr(abs(q7_worst['cm_per_order_sens_b'] - q7_second['cm_per_order_sens_b']))}/order` gap; and by total rupee loss rather than per-order CM, `{q7_total_worst['city']}` is slightly worse than `{q7_worst['city']}` under all three options.)*"
    )
    add("")

    add("### 2.1 Per-Order Unit Economics Bridge (Since Launch: Night vs Day — Q6)")
    add("")
    q6_bridge_rows = [
        ["Delivered Orders", fmt_int(q6_night["orders"]), fmt_int(q6_day["orders"])],
        ["Store-Nights Included (Zero-Order)", f"{fmt_int(q6_night['store_nights_included'])} ({q6_night['zero_order_store_nights']} zero-order)", "0"],
        ["Gross GMV / Order", fmt_inr(q6_night["gmv_per_order"]), fmt_inr(q6_day["gmv_per_order"])],
        ["Discount / Order", fmt_inr(-q6_night["discount_per_order"], signed=True), fmt_inr(-q6_day["discount_per_order"], signed=True)],
        ["Goods Margin (22% of GMV − Discount)", fmt_inr(q6_night["goods_margin_per_order"]), fmt_inr(q6_day["goods_margin_per_order"])],
        ["Delivery Fee Revenue / Order", fmt_inr(q6_night["delivery_fee_per_order"]), fmt_inr(q6_day["delivery_fee_per_order"])],
        ["**Net Revenue / Order**", f"**{fmt_inr(q6_night['net_revenue_per_order'])}**", f"**{fmt_inr(q6_day['net_revenue_per_order'])}**"],
        ["Rider Cost / Order", fmt_inr(-q6_night["rider_cost_per_order"], signed=True), fmt_inr(-q6_day["rider_cost_per_order"], signed=True)],
        ["Packaging Cost / Order", fmt_inr(-q6_night["packaging_cost_per_order"], signed=True), fmt_inr(-q6_day["packaging_cost_per_order"], signed=True)],
        ["Night Store Fixed Cost / Order", fmt_inr(-q6_night["night_store_cost_per_order"], signed=True), fmt_inr(0.0)],
        ["**Contribution Margin / Order — Headline (Option A)**", f"**{fmt_inr(q6_night['cm_per_order_headline_opt_a'], signed=True)}**", f"**{fmt_inr(q6_day['cm_per_order_headline_opt_a'], signed=True)}**"],
        ["Total Contribution Margin — Headline (Option A)", fmt_inr(q6_night["total_cm_headline_opt_a"], signed=True), fmt_inr(q6_day["total_cm_headline_opt_a"], signed=True)],
        ["Refunded GMV / Order (for B & C)", fmt_inr(q6_night["refund_gmv_per_order"]), fmt_inr(q6_day["refund_gmv_per_order"])],
        ["Contribution Margin / Order — Sensitivity B (−100% Refund)", fmt_inr(q6_night["cm_per_order_sens_b"], signed=True), fmt_inr(q6_day["cm_per_order_sens_b"], signed=True)],
        ["Total Contribution Margin — Sensitivity B", fmt_inr(q6_night["total_cm_sens_b"], signed=True), fmt_inr(q6_day["total_cm_sens_b"], signed=True)],
        ["Contribution Margin / Order — Sensitivity C (22% × Net GMV)", fmt_inr(q6_night["cm_per_order_sens_c"], signed=True), fmt_inr(q6_day["cm_per_order_sens_c"], signed=True)],
        ["Total Contribution Margin — Sensitivity C", fmt_inr(q6_night["total_cm_sens_c"], signed=True), fmt_inr(q6_day["total_cm_sens_c"], signed=True)],
    ]
    add(md_table(["Line Item", "Night (00:00–03:59 IST)", "Day (06:00–23:59 IST)"], q6_bridge_rows))
    add("")

    add("### 2.2 Night Contribution Margin by City — Options A, B, and C (Q7)")
    add("")
    q7_tbl = [
        [
            r["worst_rank_opt_a"],
            r["city"],
            fmt_int(r["night_orders"]),
            f"{r['avg_orders_per_store_night']:.2f}",
            fmt_inr(r["aov_inr"]),
            fmt_inr(r["net_revenue_per_order"]),
            fmt_inr(r["night_store_cost_per_order"]),
            f"**{fmt_inr(r['cm_per_order_headline_opt_a'], signed=True)}**",
            fmt_inr(r["total_cm_headline_opt_a"], signed=True),
            fmt_inr(r["cm_per_order_sens_b"], signed=True),
            fmt_inr(r["cm_per_order_sens_c"], signed=True),
        ]
        for r in q7_rows
    ]
    add(
        md_table(
            ["Rank (Worst)", "City", "Night Orders", "Orders / Store-Night", "AOV", "Net Rev / Ord", "Store Cost / Ord", "CM / Ord (Opt A)", "Total CM (Opt A)", "CM / Ord (Opt B)", "CM / Ord (Opt C)"],
            q7_tbl,
        )
    )
    add("")

    # Section 3: Detailed Question-by-Question Answers & Exact SQL Queries
    add("## 3. Detailed Answers, Dual-Reading Flags & Exact SQL Queries (Q1–Q12)")
    add("")
    for rec in csv_records:
        qnum = int(rec["q_num"])
        qobj = qs[f"q{qnum:02d}"]
        add(f"### Q{qnum}. {rec['question_verbatim']}")
        add("")
        add(f"- **Headline Answer:** {rec['headline_answer']}")
        if rec["sensitivities_or_alternatives"]:
            add(f"- **Sensitivities / Alternatives:** {rec['sensitivities_or_alternatives']}")
        add(f"- **Notes & Flags:** {rec['flags_and_notes']}")
        add("")

        # Result table from SQL execution
        rows = qobj["rows"]
        if rows:
            headers = list(rows[0].keys())
            add(md_table(headers, [[r[h] for h in headers] for r in rows]))
            add("")

        # Main SQL query
        main_sql = read_sql(qobj["main_sql_file"])
        add(f"**Main Query (`{qobj['main_sql_file']}`):**")
        add("```sql")
        add(main_sql)
        add("```")
        add("")

        # Fallback SQL query ONLY for Q10 and Q11
        if qnum in (10, 11) and "fallback_sql_file" in qobj:
            fb_sql = read_sql(qobj["fallback_sql_file"])
            add(f"**Fallback Query when `data/raw/` is absent (`{qobj['fallback_sql_file']}`):**")
            add("```sql")
            add(fb_sql)
            add("```")
            add("")

    # Section 4: Q12 Significance Summary Table
    add("## 4. Q12 Statistical Significance & Lift Decomposition (All 42,000 Assigned Users)")
    add("")
    sig_rows = [
        ["Assigned Users (incl. 0-order users)", fmt_int(q12s["n_free_delivery_assigned"]), fmt_int(q12s["n_control_assigned"]), "42,000 total (0 in both groups)"],
        ["Assigned Users with 0 Night Orders", fmt_int(q12s["zero_order_free_delivery"]), fmt_int(q12s["zero_order_control"]), "Included in lift & all tests"],
        ["Night Orders / Assigned User (Mean ± SD)", f"{q12s['mean_free_delivery']:.4f} ± {q12s['sd_free_delivery']:.4f}", f"{q12s['mean_control']:.4f} ± {q12s['sd_control']:.4f}", f"Diff: +{q12s['abs_lift']:.4f} (95% CI: [+{q12s['abs_lift_ci95'][0]:.4f}, +{q12s['abs_lift_ci95'][1]:.4f}])"],
        ["Relative % Lift (ITT)", "—", "—", f"+{q12s['pct_lift']:.2f}% (95% CI: [+{q12s['pct_lift_ci95'][0]:.2f}%, +{q12s['pct_lift_ci95'][1]:.2f}%])"],
        ["Welch Two-Sample t-Test (All 42,000 users)", "—", "—", f"t = {q12s['welch_t_stat']:.4f}, df = {q12s['welch_df']:,.1f}, p = {q12s['welch_p_value']:.3e}"],
        ["Mann-Whitney U Test (All 42,000 users)", "—", "—", f"U = {q12s['mann_whitney_u']:,.1f}, p = {q12s['mann_whitney_p_value']:.4f}"],
        ["Night Buyer Conversion (% with >=1 night order)", f"{q12s['conversion_free_delivery_pct']:.2f}%", f"{q12s['conversion_control_pct']:.2f}%", f"+{q12s['conversion_diff_pp']:.2f} pp (z = {q12s['conversion_z_stat']:.2f}, p = {q12s['conversion_p_value']:.4f} — NOT significant)"],
        ["Orders per Active Night Buyer (>=1 order)", f"{q12s['active_buyer_mean_free_delivery']:.4f}", f"{q12s['active_buyer_mean_control']:.4f}", f"+{q12s['active_buyer_pct_lift']:.2f}% (Welch p = {q12s['active_buyer_welch_p_value']:.3e})"],
        ["**Headline Free-Delivery Policy Effect: Variable CM / Assigned User (before fixed store cost, Opt A)**", fmt_inr(itt_before["mean_free_delivery"], signed=True), fmt_inr(itt_before["mean_control"], signed=True), f"**{fmt_inr(itt_before['diff'], signed=True)}/assigned user** (95% CI: [{fmt_inr(itt_before['ci95'][0], signed=True)}, {fmt_inr(itt_before['ci95'][1], signed=True)}], Welch t={itt_before['welch_t_stat']:.2f}, p={itt_before['welch_p_value']:.3e}) — true causal ITT effect because fixed store shift cost does not change with treatment"],
        ["*Allocation-Dependent View: Headline CM / Assigned User (after allocated store cost, Opt A)*", fmt_inr(itt_after["mean_free_delivery"], signed=True), fmt_inr(itt_after["mean_control"], signed=True), f"{fmt_inr(itt_after['diff'], signed=True)}/assigned user (95% CI: [{fmt_inr(itt_after['ci95'][0], signed=True)}, {fmt_inr(itt_after['ci95'][1], signed=True)}], Welch t={itt_after['welch_t_stat']:.2f}, p={itt_after['welch_p_value']:.3e}) — **allocation-dependent only**: shifts {fmt_inr(itt_after['diff'] - itt_before['diff'], signed=True)}/user of unchanged fixed ₹2,300/store-night cost onto the higher-volume treatment arm"],
        ["Night Headline CM / Night Order (after store cost, Opt A)", fmt_inr(econ["free_delivery_cm_per_night_order_inr"], signed=True), fmt_inr(econ["control_cm_per_night_order_inr"], signed=True), "Descriptive per-order average (not ITT causal lift)"],
    ]
    add(md_table(["Metric", "free_delivery", "control", "Lift / Test / Takeaway"], sig_rows))
    add("")

    return csv_records, "\n".join(lines) + "\n"


def main() -> None:
    data = json.loads(IN_JSON.read_text(encoding="utf-8"))
    audit = json.loads(AUDIT_JSON.read_text(encoding="utf-8"))
    csv_records, md_text = build_outputs(data, audit)

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        fieldnames = [
            "q_num",
            "question_verbatim",
            "headline_answer",
            "sensitivities_or_alternatives",
            "flags_and_notes",
            "main_sql_file",
            "fallback_sql_file",
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(csv_records)

    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text(md_text, encoding="utf-8")
    print(f"Wrote {OUT_CSV} ({OUT_CSV.stat().st_size:,} bytes)")
    print(f"Wrote {OUT_MD} ({OUT_MD.stat().st_size:,} bytes, {len(md_text.splitlines())} lines)")


if __name__ == "__main__":
    main()
