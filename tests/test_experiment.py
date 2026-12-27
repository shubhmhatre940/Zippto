"""Phase 5 verification tests: Experiment evaluation, randomisation SMDs,
novelty decay, 24-hour cannibalisation, and exploratory subgroups.

Strictly processed-only: all tests pass from data/processed/ alone (zero data/raw dependency).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

REPO_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
OUT_DIR = REPO_ROOT / "outputs"
EXP_JSON = OUT_DIR / "experiment_deep_dive.json"
ANSWERS_JSON = OUT_DIR / "answers_12_questions.json"
EXP_MD = REPO_ROOT / "docs" / "experiment_analysis.md"

MONEY_TOL = 0.01


def _load_exp() -> dict:
    assert EXP_JSON.exists(), "Run src/analyze_experiment.py first."
    return json.loads(EXP_JSON.read_text(encoding="utf-8"))


def test_core_night_table_reconciles_with_phase2_and_phase3():
    """Independently recompute all 5 core table metrics from data/processed/ and reconcile with Phase 3."""
    d = _load_exp()
    core_rows = {r["metric_key"]: r for r in d["core_night"]["core_rows"]}
    assert list(core_rows.keys()) == [
        "night_conversion_pct",
        "night_orders_per_assigned_user",
        "night_aov_conditional",
        "night_var_cm_per_order_a_conditional",
        "night_var_cm_per_assigned_user_a",
    ]

    # Conditional-on-ordering flags must be explicit
    assert core_rows["night_aov_conditional"]["is_conditional_on_ordering"] is True
    assert core_rows["night_var_cm_per_order_a_conditional"]["is_conditional_on_ordering"] is True
    assert core_rows["night_conversion_pct"]["is_conditional_on_ordering"] is False
    assert core_rows["night_orders_per_assigned_user"]["is_conditional_on_ordering"] is False
    assert core_rows["night_var_cm_per_assigned_user_a"]["is_conditional_on_ordering"] is False

    exp_assign = pd.read_parquet(PROCESSED_DIR / "experiment_assignment.parquet")
    orders = pd.read_parquet(PROCESSED_DIR / "orders_delivered.parquet")
    night = orders[(orders["is_since_launch"]) & (orders["is_night"])].copy()
    night["var_cm_a"] = night["cm_headline"] + night["night_store_cost_allocated"]

    agg = night.groupby("customer_id", as_index=False).agg(
        night_orders=("order_id", "count"),
        night_var_cm_a=("var_cm_a", "sum"),
    )
    users = exp_assign.merge(agg, on="customer_id", how="left")
    users["night_orders"] = users["night_orders"].fillna(0).astype(int)
    users["night_var_cm_a"] = users["night_var_cm_a"].fillna(0.0)
    users["night_converted"] = (users["night_orders"] > 0).astype(float) * 100.0

    t_u = users[users["experiment_group"] == "free_delivery"]
    c_u = users[users["experiment_group"] == "control"]
    assert len(t_u) + len(c_u) == 42000

    # Check exact ITT means
    assert abs(core_rows["night_conversion_pct"]["mean_t"] - t_u["night_converted"].mean()) < 1e-6
    assert abs(core_rows["night_conversion_pct"]["mean_c"] - c_u["night_converted"].mean()) < 1e-6
    assert abs(core_rows["night_orders_per_assigned_user"]["mean_t"] - t_u["night_orders"].mean()) < 1e-6
    assert abs(core_rows["night_orders_per_assigned_user"]["mean_c"] - c_u["night_orders"].mean()) < 1e-6
    assert abs(core_rows["night_var_cm_per_assigned_user_a"]["mean_t"] - t_u["night_var_cm_a"].mean()) <= MONEY_TOL
    assert abs(core_rows["night_var_cm_per_assigned_user_a"]["mean_c"] - c_u["night_var_cm_a"].mean()) <= MONEY_TOL

    # Check exact conditional order-weighted AOV and Variable Margin / Order
    t_o = night[night["experiment_group"] == "free_delivery"]
    c_o = night[night["experiment_group"] == "control"]
    assert abs(core_rows["night_aov_conditional"]["mean_t"] - t_o["gmv"].mean()) <= MONEY_TOL
    assert abs(core_rows["night_aov_conditional"]["mean_c"] - c_o["gmv"].mean()) <= MONEY_TOL
    assert abs(core_rows["night_var_cm_per_order_a_conditional"]["mean_t"] - t_o["var_cm_a"].mean()) <= MONEY_TOL
    assert abs(core_rows["night_var_cm_per_order_a_conditional"]["mean_c"] - c_o["var_cm_a"].mean()) <= MONEY_TOL

    # Exact algebraic decomposition: (orders/user) * (var_cm/order) == var_cm/user
    for arm in ("mean_t", "mean_c"):
        prod = (
            core_rows["night_orders_per_assigned_user"][arm]
            * core_rows["night_var_cm_per_order_a_conditional"][arm]
        )
        assert abs(prod - core_rows["night_var_cm_per_assigned_user_a"][arm]) <= MONEY_TOL

    # Reconcile with Phase 3 Q12 JSON
    q12 = json.loads(ANSWERS_JSON.read_text(encoding="utf-8"))["q12_significance"]
    assert abs(core_rows["night_orders_per_assigned_user"]["pct_lift"] - q12["pct_lift"]) < 1e-2
    assert (
        abs(
            core_rows["night_var_cm_per_assigned_user_a"]["diff"]
            - q12["experiment_economics_headline_opt_a"]["incremental_cm_per_assigned_user_before_store"]["diff"]
        )
        <= MONEY_TOL
    )


def test_randomisation_checks_smd_and_omnibus_reported_honestly():
    """Verify SRM, pooled-SD SMD math, omnibus balance test, and zero fee violations."""
    d = _load_exp()
    rand = d["randomisation"]
    srm = rand["srm"]
    assert srm["n_free_delivery"] == 21098
    assert srm["n_control"] == 20902
    assert srm["n_total"] == 42000
    expected_chi2 = ((21098 - 21000) ** 2 + (20902 - 21000) ** 2) / 21000.0
    assert abs(srm["chi2_stat"] - expected_chi2) < 1e-9

    # Independently recompute SMD for pre_active and tenure_days_at_launch
    exp_assign = pd.read_parquet(PROCESSED_DIR / "experiment_assignment.parquet")
    customers = pd.read_parquet(PROCESSED_DIR / "customers.parquet")
    orders = pd.read_parquet(PROCESSED_DIR / "orders_delivered.parquet")
    pre = orders[~orders["is_since_launch"]].groupby("customer_id", as_index=False).size().rename(columns={"size": "pre_orders"})
    u = exp_assign.merge(customers, on="customer_id", how="inner").merge(pre, on="customer_id", how="left")
    u["pre_orders"] = u["pre_orders"].fillna(0)
    u["pre_active"] = (u["pre_orders"] > 0).astype(float)
    u["tenure_days"] = (pd.Timestamp("2026-09-28") - pd.to_datetime(u["signup_date"])).dt.days.astype(float)

    bal = {r["covariate"]: r for r in rand["balance_rows"]}
    for col_df, col_key in [("pre_active", "pre_active"), ("tenure_days", "tenure_days_at_launch")]:
        xt = u.loc[u["experiment_group"] == "free_delivery", col_df].to_numpy()
        xc = u.loc[u["experiment_group"] == "control", col_df].to_numpy()
        expected_smd = (xt.mean() - xc.mean()) / math.sqrt((xt.var(ddof=1) + xc.var(ddof=1)) / 2.0)
        assert abs(bal[col_key]["smd"] - expected_smd) < 1e-6

    # Must honestly detect the actual baseline imbalance (not assume pass)
    assert rand["summary"]["count_p_lt_0_05"] >= 2
    assert rand["summary"]["omnibus_p_value"] < 0.01
    assert rand["summary"]["max_abs_smd"] < 0.05
    assert rand["compliance"]["night_fee_violations"] == 0
    assert rand["compliance"]["day_fee_violations"] == 0


def test_novelty_weekly_conservation_clustered_interaction_and_first_vs_last():
    """Verify weekly conservation, user-clustered interaction tests, and W9-10 vs W15-16 decay."""
    d = _load_exp()
    nov = d["novelty"]
    wk = nov["weekly_rows"]
    assert len(wk) == 8
    assert [r["week_num"] for r in wk] == list(range(9, 17))

    # Weekly order totals sum to exact 8-week night order counts
    assert sum(r["orders_total_t"] for r in wk) == 15754
    assert sum(r["orders_total_c"] for r in wk) == 13589

    # Sum of weekly variable CM diffs equals exact 8-week ITT variable CM diff
    core_cm_diff = {r["metric_key"]: r for r in d["core_night"]["core_rows"]}["night_var_cm_per_assigned_user_a"]["diff"]
    assert abs(sum(r["var_cm_a_diff"] for r in wk) - core_cm_diff) <= MONEY_TOL

    # Clustered interaction tests on full 336,000-row panel / 42,000 user clusters
    inter = nov["interaction_tests"]["night_orders"]
    assert inter["n_panel_rows"] == 42000 * 8
    assert inter["n_user_clusters"] == 42000
    assert inter["linear_interaction"]["slope_per_week"] < 0.0
    assert inter["linear_interaction"]["p_value"] < 1e-10
    assert inter["categorical_joint_wald"]["df_num"] == 7
    assert inter["categorical_joint_wald"]["p_value"] < 1e-10

    # First 2w vs Last 2w decay verification
    fvl = {r["metric_key"]: r for r in nov["first_vs_last_2w"]}
    ord_fvl = fvl["night_orders"]
    assert ord_fvl["first_2w_w9_10"]["pct_lift"] > 25.0
    assert ord_fvl["first_2w_w9_10"]["p_value"] < 1e-10
    assert ord_fvl["last_2w_w15_16"]["p_value"] > 0.05
    assert ord_fvl["change_last_minus_first"]["diff"] < 0.0
    assert ord_fvl["change_last_minus_first"]["p_value"] < 1e-10

    cm_fvl = fvl["night_var_cm_a"]
    # Variable margin loss worsens from First 2w to Last 2w
    assert cm_fvl["last_2w_w15_16"]["diff"] < cm_fvl["first_2w_w9_10"]["diff"] < 0.0
    assert cm_fvl["change_last_minus_first"]["p_value"] < 1e-5


def test_24h_cannibalisation_additive_identities_and_all_options_negative():
    """Verify exact additive identities across day bands and Night + Day == Total 24h."""
    d = _load_exp()
    by_col = {r["column"]: r for r in d["cannibalisation_24h"]["rows"]}

    day_bands = ["day_orders_04_08", "day_orders_08_12", "day_orders_12_16", "day_orders_16_20", "day_orders_20_24"]
    for field in ("mean_t", "mean_c", "diff"):
        assert abs(sum(by_col[b][field] for b in day_bands) - by_col["day_orders"][field]) < 1e-9
        assert abs(by_col["night_orders"][field] + by_col["day_orders"][field] - by_col["total_orders"][field]) < 1e-9
        assert abs(by_col["night_gmv"][field] + by_col["day_gmv"][field] - by_col["total_gmv"][field]) <= MONEY_TOL
        for opt in ("a", "b", "c"):
            assert (
                abs(
                    by_col[f"night_var_cm_{opt}"][field]
                    + by_col[f"day_var_cm_{opt}"][field]
                    - by_col[f"total_var_cm_{opt}"][field]
                )
                <= MONEY_TOL
            )

    # Total 24-hour variable CM is significantly negative across A, B, and C (unadjusted AND CUPED)
    for opt in ("a", "b", "c"):
        row = by_col[f"total_var_cm_{opt}"]
        assert row["diff"] < 0.0 and row["p_value"] < 0.05
        assert row["adj_diff"] < 0.0 and row["adj_p_value"] < 0.01


def test_exploratory_subgroups_labeled_and_complete():
    """Verify every subgroup slice is labeled EXPLORATORY, partitions all 42,000 users, and Holm p >= raw p."""
    d = _load_exp()
    sub = d["exploratory_subgroups"]
    rows = sub["rows"]
    assert len(rows) == 12
    for dim in ("city", "pre_activity_tier", "signup_cohort"):
        dim_rows = [r for r in rows if r["dimension"] == dim]
        assert len(dim_rows) == 4
        assert sum(r["n_t"] for r in dim_rows) == 21098
        assert sum(r["n_c"] for r in dim_rows) == 20902
        assert sub["interaction_tests"][dim]["status_label"] == "EXPLORATORY"
        for r in dim_rows:
            assert r["status_label"] == "EXPLORATORY"
            assert r["orders_p_holm"] >= r["orders_p_raw"] - 1e-12
            assert r["var_cm_a_p_holm"] >= r["var_cm_a_p_raw"] - 1e-12
            assert r["var_cm_a_diff"] < 0.0


def test_report_structure_charts_and_required_disclosures():
    """Verify all Phase 5 files exist and docs/experiment_analysis.md satisfies every prompt requirement."""
    expected_files = [
        EXP_JSON,
        EXP_MD,
        OUT_DIR / "exp_core_night_table.csv",
        OUT_DIR / "exp_randomisation_balance.csv",
        OUT_DIR / "exp_weekly_novelty.csv",
        OUT_DIR / "exp_24h_cannibalisation.csv",
        OUT_DIR / "exp_subgroups_exploratory.csv",
        OUT_DIR / "exp_weekly_novelty.svg",
        OUT_DIR / "exp_weekly_novelty.html",
        OUT_DIR / "exp_24h_cannibalization.svg",
        OUT_DIR / "exp_24h_cannibalization.html",
    ]
    for path in expected_files:
        assert path.exists() and path.stat().st_size > 0, f"Missing or empty Phase 5 output: {path}"

    md = EXP_MD.read_text(encoding="utf-8")
    # 1. Core table right at start with conditional-on-ordering labels
    assert md.index("## 1. Core Night Orders Experiment Table") < md.index("## 2. Randomisation & Balance Checks")
    assert "Night AOV (GMV / order) [Conditional on ordering]" in md
    assert "Night variable margin / order (before store cost, Opt A) [Conditional on ordering]" in md
    assert "-₹12.48" in md
    # 2. Randomisation checks using SMDs reported honestly (not assuming pass)
    assert "SMD" in md
    assert "does NOT cleanly pass" in md
    assert "0.0306" in md
    assert "0.0013" in md or "0.00128" in md
    # 3. Novelty with clustered interaction tests and First 2w vs Last 2w
    assert "Clustered" in md and "First 2 Weeks (W9–10) vs. Last 2 Weeks (W15–16)" in md
    # 4. Exploratory subgroup labeling
    assert "EXPLORATORY" in md
    # 5. 24-hour cannibalisation included; cohort retention & refund drivers skipped
    assert "## 4. 24-Hour Cannibalisation Analysis" in md
    assert "## Cohort Retention" not in md
    assert "## Refund Drivers" not in md
    # 6. Plain-English verdict and list of ways result could be wrong + wording precision checks
    assert "### Plain-English Verdict" in md
    assert "### Ways This Result Could Be Wrong" in md
    assert "not distinguishable from zero" in md
    assert "zero lift" not in md.lower()
    assert "no conversion effect was detected" in md.lower()
    assert "failed to convert" not in md.lower()
    assert "did not bring in new" not in md.lower()
    assert "applies to the cuped" in md.lower()
    assert "S7_w15_16" in md
    assert "ASSUMPTION ABOUT THE FUTURE" in md

    # Reconcile S7_w15_16 between Phase 4 unit_economics_summary.json and Phase 5 experiment_deep_dive.json
    ue_path = OUT_DIR / "unit_economics_summary.json"
    if ue_path.exists():
        ue_sc = {s["scenario_code"]: s for s in json.loads(ue_path.read_text(encoding="utf-8"))["scenarios"]}
        exp_s7 = _load_exp()["novelty"]["s7_w15_16_sensitivity"]["s7_w15_16_8w_run_rate"]
        assert "S7_w15_16" in ue_sc
        assert "ASSUMPTION" in ue_sc["S7_w15_16"]["evidence_type"]
        assert abs(ue_sc["S7_w15_16"]["cm_after_store_a_total"] - exp_s7["new_cm_a"]) <= MONEY_TOL
        assert abs(ue_sc["S7_w15_16"]["cm_after_store_b_total"] - exp_s7["new_cm_b"]) <= MONEY_TOL
        assert abs(ue_sc["S7_w15_16"]["cm_after_store_c_total"] - exp_s7["new_cm_c"]) <= MONEY_TOL
        assert exp_s7["new_cm_a"] < 0 and exp_s7["new_cm_b"] < 0 and exp_s7["new_cm_c"] < 0
