"""Phase 5: Experiment Evaluation, Randomisation Balance (SMDs), Novelty Decay,
24-Hour Cannibalisation & Exploratory Subgroup Heterogeneity.

- Strictly processed-only (reads exclusively from data/processed/ via sql/05_experiment_analysis.sql).
- Reuses Phase 2 margin columns (cm_headline, cm_sens_b, cm_sens_c, night_store_cost_allocated)
  and reads cost rates dynamically from data/processed/cost_sheet.json.
- Core Night Orders table reports both group values, difference, % lift, 95% CI, and p-value,
  explicitly labeling AOV and margin per order as conditional on ordering (with user-clustered SEs).
- Randomisation checks use Standardised Mean Differences (SMDs) and are reported strictly as found.
- Novelty analysis includes weekly lift with CIs, treatment x week interaction tests with SEs
  clustered by user (both linear trend and unrestricted categorical joint Wald test), and
  First 2 weeks (W9-10) vs Last 2 weeks (W15-16) within-user change tests.
- 24-hour cannibalisation covers Night, Day (and hour bands), and Total 24h Orders, GMV,
  and Variable CM (before fixed store cost) across Options A, B, and C (unadjusted + CUPED).
- Subgroup results are explicitly labeled EXPLORATORY with joint interaction & Holm-adjusted p-values.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from scipy import stats
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.stats.multitest import multipletests

REPO_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
SQL_FILE = REPO_ROOT / "sql" / "05_experiment_analysis.sql"
OUT_DIR = REPO_ROOT / "outputs"
OUT_JSON = OUT_DIR / "experiment_deep_dive.json"
OUT_NOVELTY_HTML = OUT_DIR / "exp_weekly_novelty.html"
OUT_NOVELTY_SVG = OUT_DIR / "exp_weekly_novelty.svg"
OUT_CANNIB_HTML = OUT_DIR / "exp_24h_cannibalization.html"
OUT_CANNIB_SVG = OUT_DIR / "exp_24h_cannibalization.svg"


def to_builtin(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): to_builtin(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_builtin(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        val = float(obj)
        return None if (math.isnan(val) or math.isinf(val)) else val
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    return obj


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(dict.fromkeys(k for r in rows for k in r.keys()))
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def welch_itt_metrics(y_t: np.ndarray, y_c: np.ndarray) -> dict[str, Any]:
    """Exact two-sample Welch t-test, 95% CI on diff, and delta-method 95% CI on % lift."""
    y_t = np.asarray(y_t, dtype=float)
    y_c = np.asarray(y_c, dtype=float)
    n_t, n_c = len(y_t), len(y_c)
    m_t, m_c = float(np.mean(y_t)), float(np.mean(y_c))
    v_t, v_c = float(np.var(y_t, ddof=1)), float(np.var(y_c, ddof=1))
    se_t = math.sqrt(v_t / n_t)
    se_c = math.sqrt(v_c / n_c)
    diff = m_t - m_c
    se_diff = math.sqrt(v_t / n_t + v_c / n_c)

    if se_diff == 0.0:
        t_stat, df, p_val, t_crit = 0.0, float(n_t + n_c - 2), 1.0, 1.96
    else:
        t_stat = diff / se_diff
        num = (v_t / n_t + v_c / n_c) ** 2
        den = ((v_t / n_t) ** 2) / (n_t - 1) + ((v_c / n_c) ** 2) / (n_c - 1)
        df = float(num / den)
        p_val = float(2.0 * stats.t.sf(abs(t_stat), df))
        t_crit = float(stats.t.ppf(0.975, df))

    ci_diff_low = diff - t_crit * se_diff
    ci_diff_high = diff + t_crit * se_diff

    if abs(m_c) > 1e-12:
        pct_lift = 100.0 * (diff / abs(m_c))
        # Exact delta method for ratio (m_t - m_c) / |m_c| with independent samples
        # Var((m_t - m_c)/m_c) = (m_t/m_c)^2 * (var(m_t)/m_t^2 + var(m_c)/m_c^2)
        #                      = var(m_t)/m_c^2 + (m_t^2 / m_c^4)*var(m_c)
        var_rel = (se_t ** 2) / (m_c ** 2) + ((m_t ** 2) / (m_c ** 4)) * (se_c ** 2)
        se_pct = 100.0 * math.sqrt(var_rel)
        ci_pct_low = pct_lift - t_crit * se_pct
        ci_pct_high = pct_lift + t_crit * se_pct
    else:
        pct_lift = se_pct = ci_pct_low = ci_pct_high = None

    return {
        "n_t": n_t,
        "n_c": n_c,
        "mean_t": m_t,
        "mean_c": m_c,
        "sd_t": math.sqrt(v_t),
        "sd_c": math.sqrt(v_c),
        "diff": diff,
        "se_diff": se_diff,
        "ci_diff_low": ci_diff_low,
        "ci_diff_high": ci_diff_high,
        "pct_lift": pct_lift,
        "se_pct_lift": se_pct,
        "ci_pct_low": ci_pct_low,
        "ci_pct_high": ci_pct_high,
        "t_stat": t_stat,
        "df": df,
        "p_value": p_val,
    }


def clustered_order_level_metrics(df_orders: pd.DataFrame, y_col: str) -> dict[str, Any]:
    """Order-weighted group comparison conditional on ordering, with SEs clustered by customer_id."""
    y = df_orders[y_col].to_numpy(dtype=float)
    treat = df_orders["is_treated"].to_numpy(dtype=float)
    groups = pd.factorize(df_orders["customer_id"])[0]
    X = sm.add_constant(treat)
    fit = sm.OLS(y, X).fit(cov_type="cluster", cov_kwds={"groups": groups})

    b0 = float(fit.params[0])  # exact control order-weighted mean
    b1 = float(fit.params[1])  # exact diff (free_delivery - control)
    m_c = b0
    m_t = b0 + b1
    se_diff = float(fit.bse[1])
    t_stat = float(fit.tvalues[1])
    p_val = float(fit.pvalues[1])
    ci = fit.conf_int()
    ci_diff_low, ci_diff_high = float(ci[1, 0]), float(ci[1, 1])

    n_clusters = int(df_orders["customer_id"].nunique())
    t_crit = float(stats.t.ppf(0.975, df=n_clusters - 1))

    V = np.asarray(fit.cov_params(), dtype=float)
    if abs(b0) > 1e-12:
        sign_c = 1.0 if b0 > 0 else -1.0
        pct_lift = 100.0 * (b1 / abs(b0))
        # g(b0, b1) = b1 / (sign_c * b0) -> grad = [-b1 / (sign_c * b0^2), 1 / (sign_c * b0)]
        grad = np.array([-b1 / (sign_c * (b0 ** 2)), 1.0 / (sign_c * b0)], dtype=float)
        var_rel = float(grad @ V @ grad)
        se_pct = 100.0 * math.sqrt(max(var_rel, 0.0))
        ci_pct_low = pct_lift - t_crit * se_pct
        ci_pct_high = pct_lift + t_crit * se_pct
    else:
        pct_lift = se_pct = ci_pct_low = ci_pct_high = None

    return {
        "n_orders_t": int((treat == 1).sum()),
        "n_orders_c": int((treat == 0).sum()),
        "n_clusters": n_clusters,
        "mean_t": m_t,
        "mean_c": m_c,
        "diff": b1,
        "se_diff": se_diff,
        "ci_diff_low": ci_diff_low,
        "ci_diff_high": ci_diff_high,
        "pct_lift": pct_lift,
        "se_pct_lift": se_pct,
        "ci_pct_low": ci_pct_low,
        "ci_pct_high": ci_pct_high,
        "t_stat": t_stat,
        "p_value": p_val,
    }


def cuped_adjusted_itt(df_users: pd.DataFrame, y_col: str) -> dict[str, Any]:
    """Covariate-adjusted OLS (HC3 robust SE) adjusting for pre-launch behavior, pre_active, tenure, and city."""
    formula = (
        f"{y_col} ~ is_treated + pre_active + pre_orders + pre_gmv + pre_late_evening_orders "
        f"+ tenure_days_at_launch + C(city)"
    )
    fit = smf.ols(formula, data=df_users).fit(cov_type="HC3")
    diff = float(fit.params["is_treated"])
    se = float(fit.bse["is_treated"])
    ci = fit.conf_int().loc["is_treated"]
    return {
        "adj_diff": diff,
        "adj_se": se,
        "adj_ci_low": float(ci[0]),
        "adj_ci_high": float(ci[1]),
        "adj_t_stat": float(fit.tvalues["is_treated"]),
        "adj_p_value": float(fit.pvalues["is_treated"]),
        "r_squared": float(fit.rsquared),
    }


def compute_core_night_table(
    df_users: pd.DataFrame, df_night_orders: pd.DataFrame
) -> dict[str, Any]:
    """Build the 5-row core table for night orders + companion D9/allocation sensitivities."""
    t_mask = df_users["is_treated"] == 1
    c_mask = df_users["is_treated"] == 0

    conv = welch_itt_metrics(
        df_users.loc[t_mask, "night_converted"].to_numpy() * 100.0,
        df_users.loc[c_mask, "night_converted"].to_numpy() * 100.0,
    )
    orders_per_user = welch_itt_metrics(
        df_users.loc[t_mask, "night_orders"].to_numpy(),
        df_users.loc[c_mask, "night_orders"].to_numpy(),
    )
    aov_cond = clustered_order_level_metrics(df_night_orders, "gmv")
    var_cm_order_a = clustered_order_level_metrics(df_night_orders, "cm_before_store_a")
    var_cm_user_a = welch_itt_metrics(
        df_users.loc[t_mask, "night_var_cm_a"].to_numpy(),
        df_users.loc[c_mask, "night_var_cm_a"].to_numpy(),
    )

    core_rows = [
        {
            "metric_key": "night_conversion_pct",
            "metric_label": "Night buyer conversion (%)",
            "unit": "pct",
            "estimand_scope": "ITT (all 42,000 assigned users)",
            "is_conditional_on_ordering": False,
            **conv,
        },
        {
            "metric_key": "night_orders_per_assigned_user",
            "metric_label": "Night orders per assigned user",
            "unit": "orders",
            "estimand_scope": "ITT (all 42,000 assigned users)",
            "is_conditional_on_ordering": False,
            **orders_per_user,
        },
        {
            "metric_key": "night_aov_conditional",
            "metric_label": "Night AOV (GMV / order) [Conditional on ordering]",
            "unit": "inr",
            "estimand_scope": "Conditional on ordering (29,343 night orders; SEs clustered by user)",
            "is_conditional_on_ordering": True,
            **aov_cond,
        },
        {
            "metric_key": "night_var_cm_per_order_a_conditional",
            "metric_label": "Night variable margin / order (before store cost, Opt A) [Conditional on ordering]",
            "unit": "inr",
            "estimand_scope": "Conditional on ordering (29,343 night orders; SEs clustered by user)",
            "is_conditional_on_ordering": True,
            **var_cm_order_a,
        },
        {
            "metric_key": "night_var_cm_per_assigned_user_a",
            "metric_label": "Night variable margin / assigned user (before store cost, Opt A)",
            "unit": "inr",
            "estimand_scope": "ITT (all 42,000 assigned users; headline policy effect)",
            "is_conditional_on_ordering": False,
            **var_cm_user_a,
        },
    ]

    # Companion sensitivities: D9 Options B & C, orders/active buyer, and allocation-dependent views
    active_t = df_users.loc[t_mask & (df_users["night_orders"] > 0), "night_orders"].to_numpy()
    active_c = df_users.loc[c_mask & (df_users["night_orders"] > 0), "night_orders"].to_numpy()
    freq_active = welch_itt_metrics(active_t, active_c)

    var_cm_order_b = clustered_order_level_metrics(df_night_orders, "cm_before_store_b")
    var_cm_order_c = clustered_order_level_metrics(df_night_orders, "cm_before_store_c")
    alloc_cm_order_a = clustered_order_level_metrics(df_night_orders, "cm_after_store_a")

    var_cm_user_b = welch_itt_metrics(
        df_users.loc[t_mask, "night_var_cm_b"].to_numpy(),
        df_users.loc[c_mask, "night_var_cm_b"].to_numpy(),
    )
    var_cm_user_c = welch_itt_metrics(
        df_users.loc[t_mask, "night_var_cm_c"].to_numpy(),
        df_users.loc[c_mask, "night_var_cm_c"].to_numpy(),
    )
    alloc_cm_user_a = welch_itt_metrics(
        df_users.loc[t_mask, "night_alloc_cm_a"].to_numpy(),
        df_users.loc[c_mask, "night_alloc_cm_a"].to_numpy(),
    )

    sensitivities = [
        {
            "metric_key": "night_orders_per_active_buyer_conditional",
            "metric_label": "Night orders per active night buyer [Conditional on ordering]",
            "unit": "orders",
            "estimand_scope": "Conditional on ordering (8,968 active night buyers)",
            "is_conditional_on_ordering": True,
            **freq_active,
        },
        {
            "metric_key": "night_var_cm_per_order_b_conditional",
            "metric_label": "Night variable margin / order (Opt B: -100% refund) [Conditional on ordering]",
            "unit": "inr",
            "estimand_scope": "Conditional on ordering (SEs clustered by user)",
            "is_conditional_on_ordering": True,
            **var_cm_order_b,
        },
        {
            "metric_key": "night_var_cm_per_order_c_conditional",
            "metric_label": "Night variable margin / order (Opt C: 22% net GMV) [Conditional on ordering]",
            "unit": "inr",
            "estimand_scope": "Conditional on ordering (SEs clustered by user)",
            "is_conditional_on_ordering": True,
            **var_cm_order_c,
        },
        {
            "metric_key": "night_var_cm_per_assigned_user_b",
            "metric_label": "Night variable margin / assigned user (Opt B: -100% refund)",
            "unit": "inr",
            "estimand_scope": "ITT (all 42,000 assigned users; policy effect under D9 Opt B)",
            "is_conditional_on_ordering": False,
            **var_cm_user_b,
        },
        {
            "metric_key": "night_var_cm_per_assigned_user_c",
            "metric_label": "Night variable margin / assigned user (Opt C: 22% net GMV)",
            "unit": "inr",
            "estimand_scope": "ITT (all 42,000 assigned users; policy effect under D9 Opt C)",
            "is_conditional_on_ordering": False,
            **var_cm_user_c,
        },
        {
            "metric_key": "night_alloc_cm_per_order_a_conditional",
            "metric_label": "Night margin / order AFTER allocated store cost (Opt A) [Conditional; allocation-dependent]",
            "unit": "inr",
            "estimand_scope": "Conditional on ordering & allocation-dependent (SEs clustered by user)",
            "is_conditional_on_ordering": True,
            **alloc_cm_order_a,
        },
        {
            "metric_key": "night_alloc_cm_per_assigned_user_a",
            "metric_label": "Night margin / assigned user AFTER allocated store cost (Opt A) [Allocation-dependent view]",
            "unit": "inr",
            "estimand_scope": "Allocation-dependent only (NOT policy effect; shifts fixed store cost)",
            "is_conditional_on_ordering": False,
            **alloc_cm_user_a,
        },
    ]

    # CUPED precision check on core ITT outcomes
    cuped_core = {
        "night_conversion_pct": cuped_adjusted_itt(
            df_users.assign(night_conv_pct=df_users["night_converted"] * 100.0), "night_conv_pct"
        ),
        "night_orders_per_assigned_user": cuped_adjusted_itt(df_users, "night_orders"),
        "night_var_cm_per_assigned_user_a": cuped_adjusted_itt(df_users, "night_var_cm_a"),
    }

    return {
        "core_rows": core_rows,
        "sensitivities": sensitivities,
        "cuped_core": cuped_core,
    }


def compute_randomisation_checks(
    df_users: pd.DataFrame, compliance_rows: list[dict[str, Any]]
) -> dict[str, Any]:
    """SRM test, pre-launch covariate SMDs (reported strictly as found), omnibus F-test, compliance."""
    t_mask = df_users["is_treated"] == 1
    c_mask = df_users["is_treated"] == 0
    n_t = int(t_mask.sum())
    n_c = int(c_mask.sum())
    n_total = n_t + n_c

    binom_res = stats.binomtest(n_t, n_total, p=0.5, alternative="two-sided")
    chi2_stat = ((n_t - n_total / 2.0) ** 2) / (n_total / 2.0) + (
        (n_c - n_total / 2.0) ** 2
    ) / (n_total / 2.0)
    chi2_p = float(stats.chi2.sf(chi2_stat, df=1))

    srm = {
        "n_free_delivery": n_t,
        "n_control": n_c,
        "n_total": n_total,
        "share_free_delivery_pct": round(100.0 * n_t / n_total, 4),
        "share_control_pct": round(100.0 * n_c / n_total, 4),
        "expected_each": n_total / 2.0,
        "diff_users": n_t - n_c,
        "chi2_stat": float(chi2_stat),
        "chi2_p_value": chi2_p,
        "exact_binom_p_value": float(binom_res.pvalue),
        "srm_flag_p_lt_0_01": bool(chi2_p < 0.01),
        "srm_flag_p_lt_0_05": bool(chi2_p < 0.05),
    }

    # Build baseline & pre-launch covariates (Weeks 1-8)
    work = df_users.copy()
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        work[f"city_{city.lower()}"] = (work["city"] == city).astype(float)

    covariate_specs = [
        ("city_bengaluru", "City: Bengaluru (share)", "share"),
        ("city_mumbai", "City: Mumbai (share)", "share"),
        ("city_gurugram", "City: Gurugram (share)", "share"),
        ("city_hyderabad", "City: Hyderabad (share)", "share"),
        ("tenure_days_at_launch", "Account tenure at launch (days since signup)", "days"),
        ("pre_active", "Pre-launch active buyer (Weeks 1-8, share)", "share"),
        ("pre_orders", "Pre-launch delivered orders / user (Weeks 1-8)", "orders"),
        ("pre_gmv", "Pre-launch gross GMV / user (Weeks 1-8, ₹)", "inr"),
        ("pre_net_gmv", "Pre-launch net GMV / user (Weeks 1-8, ₹)", "inr"),
        ("pre_var_cm_a", "Pre-launch variable CM / user (Weeks 1-8, Opt A, ₹)", "inr"),
        ("pre_late_evening_orders", "Pre-launch late-evening (20-24) orders / user", "orders"),
        ("pre_promo_orders", "Pre-launch promo (SAVE15) orders / user", "orders"),
        ("pre_refund_gmv", "Pre-launch refunded GMV / user (Weeks 1-8, ₹)", "inr"),
    ]

    balance_rows: list[dict[str, Any]] = []
    for col, label, unit in covariate_specs:
        x_t = work.loc[t_mask, col].to_numpy(dtype=float)
        x_c = work.loc[c_mask, col].to_numpy(dtype=float)
        m_t = float(np.mean(x_t))
        m_c = float(np.mean(x_c))
        v_t = float(np.var(x_t, ddof=1))
        v_c = float(np.var(x_c, ddof=1))
        pooled_sd = math.sqrt((v_t + v_c) / 2.0)
        smd = (m_t - m_c) / pooled_sd if pooled_sd > 0 else 0.0
        t_res = stats.ttest_ind(x_t, x_c, equal_var=False)
        p_val = float(t_res.pvalue)
        abs_smd = abs(smd)
        if abs_smd >= 0.10:
            smd_band = "IMBALANCED (|SMD| >= 0.10)"
        elif abs_smd >= 0.05:
            smd_band = "BORDERLINE (0.05 <= |SMD| < 0.10)"
        else:
            smd_band = "|SMD| < 0.05"
        balance_rows.append(
            {
                "covariate": col,
                "label": label,
                "unit": unit,
                "mean_t": m_t,
                "mean_c": m_c,
                "sd_t": math.sqrt(v_t),
                "sd_c": math.sqrt(v_c),
                "diff": m_t - m_c,
                "smd": smd,
                "abs_smd": abs_smd,
                "p_value": p_val,
                "p_lt_0_05": bool(p_val < 0.05),
                "smd_band": smd_band,
            }
        )

    # Joint omnibus F-test predicting treatment assignment from non-collinear baseline covariates
    omni_formula = (
        "is_treated ~ C(city) + tenure_days_at_launch + pre_active + pre_orders "
        "+ pre_gmv + pre_late_evening_orders + pre_promo_orders + pre_refund_gmv"
    )
    omni_fit = smf.ols(omni_formula, data=work).fit(cov_type="HC3")
    # Wald test that all non-intercept coefficients == 0
    k = len(omni_fit.params)
    R = np.zeros((k - 1, k))
    for i in range(1, k):
        R[i - 1, i] = 1.0
    omni_wald = omni_fit.f_test(R)

    max_abs_smd_row = max(balance_rows, key=lambda r: r["abs_smd"])
    min_p_row = min(balance_rows, key=lambda r: r["p_value"])
    n_p_lt_05 = sum(1 for r in balance_rows if r["p_lt_0_05"])
    n_smd_ge_05 = sum(1 for r in balance_rows if r["abs_smd"] >= 0.05)
    n_smd_ge_10 = sum(1 for r in balance_rows if r["abs_smd"] >= 0.10)

    # Check post-launch cancellations by arm (secondary integrity check)
    cancel_night = welch_itt_metrics(
        df_users.loc[t_mask, "night_cancelled_orders"].to_numpy(),
        df_users.loc[c_mask, "night_cancelled_orders"].to_numpy(),
    )
    cancel_day = welch_itt_metrics(
        df_users.loc[t_mask, "day_cancelled_orders"].to_numpy(),
        df_users.loc[c_mask, "day_cancelled_orders"].to_numpy(),
    )

    # Delivery fee compliance check
    night_violations = sum(
        int(r["orders"])
        for r in compliance_rows
        if r["daypart"] == "Night"
        and (
            (r["experiment_group"] == "free_delivery" and float(r["delivery_fee"]) != 0.0)
            or (r["experiment_group"] == "control" and float(r["delivery_fee"]) != 25.0)
        )
    )
    day_violations = sum(
        int(r["orders"])
        for r in compliance_rows
        if r["daypart"] == "Day" and float(r["delivery_fee"]) != 15.0
    )

    return {
        "srm": srm,
        "balance_rows": balance_rows,
        "summary": {
            "covariates_checked": len(balance_rows),
            "max_abs_smd": max_abs_smd_row["abs_smd"],
            "max_abs_smd_covariate": max_abs_smd_row["label"],
            "min_p_value": min_p_row["p_value"],
            "min_p_covariate": min_p_row["label"],
            "count_abs_smd_ge_0_05": n_smd_ge_05,
            "count_abs_smd_ge_0_10": n_smd_ge_10,
            "count_p_lt_0_05": n_p_lt_05,
            "omnibus_f_stat": float(np.asarray(omni_wald.fvalue).squeeze()),
            "omnibus_df_num": int(omni_wald.df_num),
            "omnibus_df_denom": float(omni_wald.df_denom),
            "omnibus_p_value": float(np.asarray(omni_wald.pvalue).squeeze()),
            "omnibus_r_squared": float(omni_fit.rsquared),
        },
        "compliance": {
            "rows": compliance_rows,
            "night_fee_violations": night_violations,
            "day_fee_violations": day_violations,
        },
        "post_launch_cancellations": {
            "night_cancelled_per_user": cancel_night,
            "day_cancelled_per_user": cancel_day,
        },
    }


def compute_novelty_analysis(
    df_users: pd.DataFrame, df_panel: pd.DataFrame, cost_sheet: dict[str, Any]
) -> dict[str, Any]:
    """Weekly lift with CIs, treatment x week clustered-SE interaction tests, First 2w vs Last 2w."""
    weekly_rows: list[dict[str, Any]] = []
    for wk in range(9, 17):
        sub = df_panel[df_panel["week_num"] == wk]
        t_sub = sub[sub["is_treated"] == 1]
        c_sub = sub[sub["is_treated"] == 0]
        ord_res = welch_itt_metrics(
            t_sub["night_orders"].to_numpy(), c_sub["night_orders"].to_numpy()
        )
        conv_res = welch_itt_metrics(
            t_sub["night_converted"].to_numpy() * 100.0,
            c_sub["night_converted"].to_numpy() * 100.0,
        )
        cm_res = welch_itt_metrics(
            t_sub["night_var_cm_a"].to_numpy(), c_sub["night_var_cm_a"].to_numpy()
        )
        weekly_rows.append(
            {
                "week_num": wk,
                "week_idx": wk - 9,
                "orders_total_t": int(t_sub["night_orders"].sum()),
                "orders_total_c": int(c_sub["night_orders"].sum()),
                "orders_mean_t": ord_res["mean_t"],
                "orders_mean_c": ord_res["mean_c"],
                "orders_diff": ord_res["diff"],
                "orders_ci_low": ord_res["ci_diff_low"],
                "orders_ci_high": ord_res["ci_diff_high"],
                "orders_pct_lift": ord_res["pct_lift"],
                "orders_pct_ci_low": ord_res["ci_pct_low"],
                "orders_pct_ci_high": ord_res["ci_pct_high"],
                "orders_p_value": ord_res["p_value"],
                "conv_t_pct": conv_res["mean_t"],
                "conv_c_pct": conv_res["mean_c"],
                "conv_diff_pp": conv_res["diff"],
                "conv_ci_low_pp": conv_res["ci_diff_low"],
                "conv_ci_high_pp": conv_res["ci_diff_high"],
                "conv_p_value": conv_res["p_value"],
                "var_cm_a_t": cm_res["mean_t"],
                "var_cm_a_c": cm_res["mean_c"],
                "var_cm_a_diff": cm_res["diff"],
                "var_cm_a_ci_low": cm_res["ci_diff_low"],
                "var_cm_a_ci_high": cm_res["ci_diff_high"],
                "var_cm_a_pct_lift": cm_res["pct_lift"],
                "var_cm_a_pct_ci_low": cm_res["ci_pct_low"],
                "var_cm_a_pct_ci_high": cm_res["ci_pct_high"],
                "var_cm_a_p_value": cm_res["p_value"],
            }
        )

    # Clustered-SE treatment x week interaction models (clustered by customer_id across 336,000 rows)
    groups = pd.factorize(df_panel["customer_id"])[0]
    df_panel_work = df_panel.copy()
    df_panel_work["night_converted_pct"] = df_panel_work["night_converted"] * 100.0

    interaction_tests: dict[str, Any] = {}
    for outcome_key, col_name, label in [
        ("night_orders", "night_orders", "Night orders / user-week"),
        ("night_converted_pct", "night_converted_pct", "Weekly night conversion (%)"),
        ("night_var_cm_a", "night_var_cm_a", "Night variable CM / user-week (Opt A, ₹)"),
    ]:
        # 1) Linear trend interaction: y ~ is_treated + week_idx + is_treated:week_idx
        fit_lin = smf.ols(
            f"{col_name} ~ is_treated + week_idx + is_treated:week_idx",
            data=df_panel_work,
        ).fit(cov_type="cluster", cov_kwds={"groups": groups})
        ci_lin = fit_lin.conf_int().loc["is_treated:week_idx"]

        # 2) Unrestricted categorical week interaction: y ~ is_treated * C(week_num)
        fit_cat = smf.ols(
            f"{col_name} ~ is_treated * C(week_num)",
            data=df_panel_work,
        ).fit(cov_type="cluster", cov_kwds={"groups": groups})
        interact_names = [p for p in fit_cat.params.index if "is_treated:C(week_num)" in p]
        R = np.zeros((len(interact_names), len(fit_cat.params)))
        for idx, pname in enumerate(interact_names):
            R[idx, list(fit_cat.params.index).index(pname)] = 1.0
        wald = fit_cat.f_test(R)

        interaction_tests[outcome_key] = {
            "label": label,
            "n_panel_rows": int(len(df_panel_work)),
            "n_user_clusters": int(df_panel_work["customer_id"].nunique()),
            "linear_interaction": {
                "baseline_w9_effect": float(fit_lin.params["is_treated"]),
                "slope_per_week": float(fit_lin.params["is_treated:week_idx"]),
                "se_clustered": float(fit_lin.bse["is_treated:week_idx"]),
                "ci_low": float(ci_lin[0]),
                "ci_high": float(ci_lin[1]),
                "t_stat": float(fit_lin.tvalues["is_treated:week_idx"]),
                "p_value": float(fit_lin.pvalues["is_treated:week_idx"]),
                "implied_7wk_change": float(7.0 * fit_lin.params["is_treated:week_idx"]),
            },
            "categorical_joint_wald": {
                "f_stat": float(np.asarray(wald.fvalue).squeeze()),
                "df_num": int(wald.df_num),
                "df_denom": float(wald.df_denom),
                "p_value": float(np.asarray(wald.pvalue).squeeze()),
            },
        }

    # First 2 weeks (W9-10) vs Last 2 weeks (W15-16) — plus within-user paired change test
    t_mask = df_users["is_treated"] == 1
    c_mask = df_users["is_treated"] == 0
    first_vs_last: list[dict[str, Any]] = []
    for metric_key, label, c_first, c_last, scale in [
        ("night_orders", "Night orders / assigned user (2-week total)", "night_orders_w9_10", "night_orders_w15_16", 1.0),
        ("night_converted_pct", "2-week night buyer conversion (%)", "night_converted_w9_10", "night_converted_w15_16", 100.0),
        ("night_var_cm_a", "Night variable CM / assigned user (Opt A, 2-week total, ₹)", "night_var_cm_a_w9_10", "night_var_cm_a_w15_16", 1.0),
        ("night_var_cm_b", "Night variable CM / assigned user (Opt B, 2-week total, ₹)", "night_var_cm_b_w9_10", "night_var_cm_b_w15_16", 1.0),
        ("night_var_cm_c", "Night variable CM / assigned user (Opt C, 2-week total, ₹)", "night_var_cm_c_w9_10", "night_var_cm_c_w15_16", 1.0),
    ]:
        y1_t = df_users.loc[t_mask, c_first].to_numpy(dtype=float) * scale
        y1_c = df_users.loc[c_mask, c_first].to_numpy(dtype=float) * scale
        y2_t = df_users.loc[t_mask, c_last].to_numpy(dtype=float) * scale
        y2_c = df_users.loc[c_mask, c_last].to_numpy(dtype=float) * scale
        res_first = welch_itt_metrics(y1_t, y1_c)
        res_last = welch_itt_metrics(y2_t, y2_c)
        # Paired within-user change (Last 2w - First 2w) naturally accounts for user clustering!
        res_change = welch_itt_metrics(y2_t - y1_t, y2_c - y1_c)
        pct_retained = (
            100.0 * (res_last["diff"] / res_first["diff"])
            if abs(res_first["diff"]) > 1e-12
            else None
        )
        first_vs_last.append(
            {
                "metric_key": metric_key,
                "label": label,
                "first_2w_w9_10": res_first,
                "last_2w_w15_16": res_last,
                "change_last_minus_first": res_change,
                "pct_of_initial_diff_retained": pct_retained,
            }
        )

    # S7 sensitivity using Weeks 15-16 vs Phase 4 S7 (8-week average)
    # Explicitly labeled as an ASSUMPTION ABOUT THE FUTURE
    fixed_sn_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    store_cost_8w = 896.0 * fixed_sn_cost
    store_cost_2w = 224.0 * fixed_sn_cost

    def _s7_city_scaled(ord_col: str, va_col: str, vb_col: str, vc_col: str) -> dict[str, float]:
        tot_ord = tot_va = tot_vb = tot_vc = 0.0
        for city, g in df_users.groupby("city"):
            ct = g[g["is_treated"] == 0]
            sc = len(g) / len(ct)
            tot_ord += float(ct[ord_col].sum()) * sc
            tot_va += float(ct[va_col].sum()) * sc
            tot_vb += float(ct[vb_col].sum()) * sc
            tot_vc += float(ct[vc_col].sum()) * sc
        return {"orders": tot_ord, "var_a": tot_va, "var_b": tot_vb, "var_c": tot_vc}

    base_8w_ord = float(df_users["night_orders"].sum())
    base_8w_va = float(df_users["night_var_cm_a"].sum())
    base_8w_vb = float(df_users["night_var_cm_b"].sum())
    base_8w_vc = float(df_users["night_var_cm_c"].sum())
    s7_8w = _s7_city_scaled("night_orders", "night_var_cm_a", "night_var_cm_b", "night_var_cm_c")
    fd_8w_rate = float(df_users.loc[t_mask, "night_orders"].mean())
    ct_8w_rate = float(df_users.loc[c_mask, "night_orders"].mean())

    base_2w_ord = float(df_users["night_orders_w15_16"].sum())
    base_2w_va = float(df_users["night_var_cm_a_w15_16"].sum())
    base_2w_vb = float(df_users["night_var_cm_b_w15_16"].sum())
    base_2w_vc = float(df_users["night_var_cm_c_w15_16"].sum())
    s7_2w = _s7_city_scaled("night_orders_w15_16", "night_var_cm_a_w15_16", "night_var_cm_b_w15_16", "night_var_cm_c_w15_16")
    fd_2w_rate = float(df_users.loc[t_mask, "night_orders_w15_16"].mean())
    ct_2w_rate = float(df_users.loc[c_mask, "night_orders_w15_16"].mean())

    s7_w15_16_sensitivity = {
        "evidence_label": "ASSUMPTION about the future (extrapolating Weeks 15-16 rates x4 to an 8-week horizon)",
        "s7_8w_avg": {
            "basis": "Phase 4 S7 (8-week average Weeks 9-16)",
            "fd_order_drop_pct": round(100.0 * (ct_8w_rate / fd_8w_rate - 1.0), 2),
            "baseline_orders": round(base_8w_ord, 1),
            "retained_orders": round(s7_8w["orders"], 1),
            "orders_delta": round(s7_8w["orders"] - base_8w_ord, 1),
            "baseline_cm_a": round(base_8w_va - store_cost_8w, 2),
            "new_cm_a": round(s7_8w["var_a"] - store_cost_8w, 2),
            "delta_cm_a_vs_own_baseline": round(s7_8w["var_a"] - base_8w_va, 2),
            "new_cm_a_per_order": round((s7_8w["var_a"] - store_cost_8w) / s7_8w["orders"], 2),
            "new_cm_b": round(s7_8w["var_b"] - store_cost_8w, 2),
            "delta_cm_b_vs_own_baseline": round(s7_8w["var_b"] - base_8w_vb, 2),
            "new_cm_c": round(s7_8w["var_c"] - store_cost_8w, 2),
            "delta_cm_c_vs_own_baseline": round(s7_8w["var_c"] - base_8w_vc, 2),
        },
        "s7_w15_16_2w_observed": {
            "basis": "Weeks 15-16 observed 2-week window (224 store-nights)",
            "fd_order_drop_pct": round(100.0 * (ct_2w_rate / fd_2w_rate - 1.0), 2),
            "baseline_orders": round(base_2w_ord, 1),
            "retained_orders": round(s7_2w["orders"], 1),
            "orders_delta": round(s7_2w["orders"] - base_2w_ord, 1),
            "baseline_cm_a": round(base_2w_va - store_cost_2w, 2),
            "new_cm_a": round(s7_2w["var_a"] - store_cost_2w, 2),
            "delta_cm_a_vs_own_baseline": round(s7_2w["var_a"] - base_2w_va, 2),
            "new_cm_a_per_order": round((s7_2w["var_a"] - store_cost_2w) / s7_2w["orders"], 2),
            "new_cm_b": round(s7_2w["var_b"] - store_cost_2w, 2),
            "delta_cm_b_vs_own_baseline": round(s7_2w["var_b"] - base_2w_vb, 2),
            "new_cm_c": round(s7_2w["var_c"] - store_cost_2w, 2),
            "delta_cm_c_vs_own_baseline": round(s7_2w["var_c"] - base_2w_vc, 2),
        },
        "s7_w15_16_8w_run_rate": {
            "basis": "S7_w15_16: Weeks 15-16 x4 (8-week future run rate) [ASSUMPTION ABOUT THE FUTURE]",
            "fd_order_drop_pct": round(100.0 * (ct_2w_rate / fd_2w_rate - 1.0), 2),
            "baseline_orders": round(base_2w_ord * 4.0, 1),
            "retained_orders": round(s7_2w["orders"] * 4.0, 1),
            "orders_delta": round((s7_2w["orders"] - base_2w_ord) * 4.0, 1),
            "baseline_cm_a": round(base_2w_va * 4.0 - store_cost_8w, 2),
            "new_cm_a": round(s7_2w["var_a"] * 4.0 - store_cost_8w, 2),
            "delta_cm_a_vs_own_baseline": round((s7_2w["var_a"] - base_2w_va) * 4.0, 2),
            "delta_cm_a_vs_s0_actual": round((s7_2w["var_a"] * 4.0 - store_cost_8w) - (base_8w_va - store_cost_8w), 2),
            "new_cm_a_per_order": round((s7_2w["var_a"] * 4.0 - store_cost_8w) / (s7_2w["orders"] * 4.0), 2),
            "new_cm_b": round(s7_2w["var_b"] * 4.0 - store_cost_8w, 2),
            "delta_cm_b_vs_own_baseline": round((s7_2w["var_b"] - base_2w_vb) * 4.0, 2),
            "new_cm_c": round(s7_2w["var_c"] * 4.0 - store_cost_8w, 2),
            "delta_cm_c_vs_own_baseline": round((s7_2w["var_c"] - base_2w_vc) * 4.0, 2),
        },
    }

    return {
        "weekly_rows": weekly_rows,
        "interaction_tests": interaction_tests,
        "first_vs_last_2w": first_vs_last,
        "s7_w15_16_sensitivity": s7_w15_16_sensitivity,
    }


def compute_24h_cannibalisation(df_users: pd.DataFrame) -> dict[str, Any]:
    """24-hour cannibalisation vs net incrementality across Night, Day (by hour band), and Total 24h."""
    t_mask = df_users["is_treated"] == 1
    c_mask = df_users["is_treated"] == 0

    specs = [
        ("orders", "night_orders", "Night orders (00-04 IST)"),
        ("orders", "day_orders_04_08", "Day orders: 04-08 IST (06-07 active)"),
        ("orders", "day_orders_08_12", "Day orders: 08-12 IST"),
        ("orders", "day_orders_12_16", "Day orders: 12-16 IST"),
        ("orders", "day_orders_16_20", "Day orders: 16-20 IST"),
        ("orders", "day_orders_20_24", "Day orders: 20-24 IST (late evening)"),
        ("orders", "day_orders", "Day orders TOTAL (06-24 IST)"),
        ("orders", "total_orders", "Total 24-hour orders (Night + Day)"),
        ("gmv", "night_gmv", "Night gross GMV / user (₹)"),
        ("gmv", "day_gmv", "Day gross GMV / user (₹)"),
        ("gmv", "total_gmv", "Total 24-hour gross GMV / user (₹)"),
        ("cm_a", "night_var_cm_a", "Night variable CM / user (Opt A, before store cost, ₹)"),
        ("cm_a", "day_var_cm_a", "Day variable CM / user (Opt A, ₹)"),
        ("cm_a", "total_var_cm_a", "Total 24-hour variable CM / user (Opt A, before store cost, ₹)"),
        ("cm_b", "night_var_cm_b", "Night variable CM / user (Opt B, before store cost, ₹)"),
        ("cm_b", "day_var_cm_b", "Day variable CM / user (Opt B, ₹)"),
        ("cm_b", "total_var_cm_b", "Total 24-hour variable CM / user (Opt B, before store cost, ₹)"),
        ("cm_c", "night_var_cm_c", "Night variable CM / user (Opt C, before store cost, ₹)"),
        ("cm_c", "day_var_cm_c", "Day variable CM / user (Opt C, ₹)"),
        ("cm_c", "total_var_cm_c", "Total 24-hour variable CM / user (Opt C, before store cost, ₹)"),
    ]

    rows: list[dict[str, Any]] = []
    by_col: dict[str, dict[str, Any]] = {}
    for family, col, label in specs:
        itt = welch_itt_metrics(
            df_users.loc[t_mask, col].to_numpy(dtype=float),
            df_users.loc[c_mask, col].to_numpy(dtype=float),
        )
        cuped = cuped_adjusted_itt(df_users, col)
        row = {
            "family": family,
            "column": col,
            "label": label,
            **itt,
            **cuped,
        }
        rows.append(row)
        by_col[col] = row

    # Cannibalisation summary & worst-case bound from Day 95% CI
    d_night = by_col["night_orders"]["diff"]
    d_day = by_col["day_orders"]["diff"]
    d_day_ci_low = by_col["day_orders"]["ci_diff_low"]
    d_day_cuped = by_col["day_orders"]["adj_diff"]
    d_day_cuped_low = by_col["day_orders"]["adj_ci_low"]

    summary = {
        "night_orders_diff": d_night,
        "day_orders_diff": d_day,
        "day_orders_p_value": by_col["day_orders"]["p_value"],
        "total_24h_orders_diff": by_col["total_orders"]["diff"],
        "total_24h_orders_p_value": by_col["total_orders"]["p_value"],
        "point_estimate_cannibalisation_pct": (
            round(100.0 * (-d_day / d_night), 2) if d_day < 0 else 0.0
        ),
        "worst_case_cannibalisation_pct_unadj_ci_low": (
            round(100.0 * (-d_day_ci_low / d_night), 2) if d_day_ci_low < 0 else 0.0
        ),
        "worst_case_cannibalisation_pct_cuped_ci_low": (
            round(100.0 * (-d_day_cuped_low / d_night), 2) if d_day_cuped_low < 0 else 0.0
        ),
        "day_orders_cuped_diff": d_day_cuped,
        "day_orders_cuped_p_value": by_col["day_orders"]["adj_p_value"],
        "late_evening_20_24_diff": by_col["day_orders_20_24"]["diff"],
        "late_evening_20_24_p_value": by_col["day_orders_20_24"]["p_value"],
        "total_24h_var_cm_a_diff": by_col["total_var_cm_a"]["diff"],
        "total_24h_var_cm_a_ci": [
            by_col["total_var_cm_a"]["ci_diff_low"],
            by_col["total_var_cm_a"]["ci_diff_high"],
        ],
        "total_24h_var_cm_a_p_value": by_col["total_var_cm_a"]["p_value"],
        "total_24h_var_cm_a_cuped_diff": by_col["total_var_cm_a"]["adj_diff"],
        "total_24h_var_cm_a_cuped_ci": [
            by_col["total_var_cm_a"]["adj_ci_low"],
            by_col["total_var_cm_a"]["adj_ci_high"],
        ],
        "total_24h_var_cm_a_cuped_p_value": by_col["total_var_cm_a"]["adj_p_value"],
    }

    return {"rows": rows, "summary": summary}


def compute_exploratory_subgroups(df_users: pd.DataFrame) -> dict[str, Any]:
    """EXPLORATORY subgroup heterogeneity with joint interaction tests and Holm-adjusted p-values."""
    dimensions = [
        ("city", "City (EXPLORATORY)", ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]),
        (
            "pre_activity_tier",
            "Pre-Launch Activity Tier (EXPLORATORY)",
            ["0 pre orders", "1-2 pre orders", "3-5 pre orders", "6+ pre orders"],
        ),
        (
            "signup_cohort",
            "Customer Signup Cohort (EXPLORATORY)",
            ["2025-Q3 (Oldest)", "2025-Q4", "2026-Q1", "2026-Q2/Q3 (Newest)"],
        ),
    ]

    all_rows: list[dict[str, Any]] = []
    interaction_tests: dict[str, Any] = {}

    for col, dim_label, levels in dimensions:
        dim_rows: list[dict[str, Any]] = []
        for lvl in levels:
            sub = df_users[df_users[col] == lvl]
            t_sub = sub[sub["is_treated"] == 1]
            c_sub = sub[sub["is_treated"] == 0]
            ord_res = welch_itt_metrics(
                t_sub["night_orders"].to_numpy(), c_sub["night_orders"].to_numpy()
            )
            cm_res = welch_itt_metrics(
                t_sub["night_var_cm_a"].to_numpy(), c_sub["night_var_cm_a"].to_numpy()
            )
            dim_rows.append(
                {
                    "status_label": "EXPLORATORY",
                    "dimension": col,
                    "dimension_label": dim_label,
                    "subgroup": lvl,
                    "n_t": ord_res["n_t"],
                    "n_c": ord_res["n_c"],
                    "orders_mean_t": ord_res["mean_t"],
                    "orders_mean_c": ord_res["mean_c"],
                    "orders_diff": ord_res["diff"],
                    "orders_ci_low": ord_res["ci_diff_low"],
                    "orders_ci_high": ord_res["ci_diff_high"],
                    "orders_pct_lift": ord_res["pct_lift"],
                    "orders_p_raw": ord_res["p_value"],
                    "var_cm_a_t": cm_res["mean_t"],
                    "var_cm_a_c": cm_res["mean_c"],
                    "var_cm_a_diff": cm_res["diff"],
                    "var_cm_a_ci_low": cm_res["ci_diff_low"],
                    "var_cm_a_ci_high": cm_res["ci_diff_high"],
                    "var_cm_a_p_raw": cm_res["p_value"],
                }
            )

        # Holm-Bonferroni adjustment within each exploratory dimension
        _, p_ord_holm, _, _ = multipletests(
            [r["orders_p_raw"] for r in dim_rows], method="holm"
        )
        _, p_cm_holm, _, _ = multipletests(
            [r["var_cm_a_p_raw"] for r in dim_rows], method="holm"
        )
        for r, po_h, pc_h in zip(dim_rows, p_ord_holm, p_cm_holm):
            r["orders_p_holm"] = float(po_h)
            r["var_cm_a_p_holm"] = float(pc_h)
        all_rows.extend(dim_rows)

        # Joint interaction F-test (HC3 robust) for both night_orders and night_var_cm_a
        dim_inter: dict[str, Any] = {}
        for outcome in ["night_orders", "night_var_cm_a"]:
            fit = smf.ols(f"{outcome} ~ is_treated * C({col})", data=df_users).fit(
                cov_type="HC3"
            )
            int_terms = [p for p in fit.params.index if f"is_treated:C({col})" in p]
            R = np.zeros((len(int_terms), len(fit.params)))
            for idx, pname in enumerate(int_terms):
                R[idx, list(fit.params.index).index(pname)] = 1.0
            wald = fit.f_test(R)
            dim_inter[outcome] = {
                "f_stat": float(np.asarray(wald.fvalue).squeeze()),
                "df_num": int(wald.df_num),
                "df_denom": float(wald.df_denom),
                "p_value": float(np.asarray(wald.pvalue).squeeze()),
            }
        interaction_tests[col] = {
            "status_label": "EXPLORATORY",
            "dimension_label": dim_label,
            **dim_inter,
        }

    # Exploratory basket (<₹300 vs >=₹300) and NIGHT15 promo decomposition (ITT)
    t_mask = df_users["is_treated"] == 1
    c_mask = df_users["is_treated"] == 0
    small_bask = welch_itt_metrics(
        df_users.loc[t_mask, "night_small_basket_orders"].to_numpy(),
        df_users.loc[c_mask, "night_small_basket_orders"].to_numpy(),
    )
    large_bask = welch_itt_metrics(
        (df_users.loc[t_mask, "night_orders"] - df_users.loc[t_mask, "night_small_basket_orders"]).to_numpy(),
        (df_users.loc[c_mask, "night_orders"] - df_users.loc[c_mask, "night_small_basket_orders"]).to_numpy(),
    )
    promo_night15 = welch_itt_metrics(
        df_users.loc[t_mask, "night_promo_orders"].to_numpy(),
        df_users.loc[c_mask, "night_promo_orders"].to_numpy(),
    )
    refund_ord = welch_itt_metrics(
        df_users.loc[t_mask, "night_refund_orders"].to_numpy(),
        df_users.loc[c_mask, "night_refund_orders"].to_numpy(),
    )

    mechanisms = [
        {"status_label": "EXPLORATORY", "metric": "Night orders with GMV < ₹300 (variable-negative) / user", **small_bask},
        {"status_label": "EXPLORATORY", "metric": "Night orders with GMV >= ₹300 / user", **large_bask},
        {"status_label": "EXPLORATORY", "metric": "Night orders using NIGHT15 promo / user", **promo_night15},
        {"status_label": "EXPLORATORY", "metric": "Refunded night orders / user", **refund_ord},
    ]

    return {
        "rows": all_rows,
        "interaction_tests": interaction_tests,
        "mechanisms": mechanisms,
    }


def build_novelty_charts(novelty: dict[str, Any]) -> None:
    """Create Plotly HTML + crisp SVG chart of weekly night orders and % lift decay (Weeks 9-16)."""
    rows = novelty["weekly_rows"]
    weeks = [f"W{r['week_num']}" for r in rows]
    m_t = [r["orders_mean_t"] for r in rows]
    m_c = [r["orders_mean_c"] for r in rows]
    pct = [r["orders_pct_lift"] for r in rows]
    err_plus = [r["orders_pct_ci_high"] - r["orders_pct_lift"] for r in rows]
    err_minus = [r["orders_pct_lift"] - r["orders_pct_ci_low"] for r in rows]

    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=(
            "Weekly Night Orders / Assigned User (ITT, n=42,000)",
            "Weekly % Lift with 95% CI (Novelty Decay, W9 -> W16)",
        ),
        horizontal_spacing=0.12,
    )
    fig.add_trace(
        go.Scatter(x=weeks, y=m_t, mode="lines+markers", name="free_delivery (₹0)", line=dict(color="#1d4ed8", width=3)),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(x=weeks, y=m_c, mode="lines+markers", name="control (₹25)", line=dict(color="#64748b", width=3, dash="dash")),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=weeks,
            y=pct,
            mode="lines+markers",
            name="Weekly % Lift (95% CI)",
            line=dict(color="#dc2626", width=3),
            error_y=dict(type="data", symmetric=False, array=err_plus, arrayminus=err_minus, color="#dc2626"),
        ),
        row=1,
        col=2,
    )
    fig.add_hline(y=0, line_color="#0f172a", line_width=1.2, line_dash="dot", row=1, col=2)
    fig.update_yaxes(title_text="Night Orders / Assigned User", row=1, col=1)
    fig.update_yaxes(title_text="% Lift vs Control", row=1, col=2)
    fig.update_layout(
        title="Zippto Night Owl Experiment: Weekly Novelty Decay (Weeks 9–16)",
        template="plotly_white",
        height=460,
        width=1100,
        legend=dict(orientation="h", y=-0.18, x=0.25),
    )
    OUT_NOVELTY_HTML.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(str(OUT_NOVELTY_HTML), include_plotlyjs="cdn")

    # Standalone crisp SVG for Markdown embedding
    svg_w, svg_h = 1040, 400
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" viewBox="0 0 {svg_w} {svg_h}" font-family="Segoe UI, Arial, sans-serif">',
        f'<rect width="{svg_w}" height="{svg_h}" fill="#ffffff"/>',
        '<text x="520" y="28" text-anchor="middle" font-size="16" font-weight="700" fill="#0f172a">Night Owl Free-Delivery Experiment: Weekly Novelty Decay (Weeks 9–16, n = 42,000)</text>',
    ]

    # Left panel: mean orders/user
    lx0, lx1, ly0, ly1 = 70, 480, 70, 330
    ymax_l = 0.12
    parts.append(f'<text x="{(lx0+lx1)/2:.1f}" y="54" text-anchor="middle" font-size="12.5" font-weight="600" fill="#334155">Night Orders / Assigned User by Week</text>')
    for tick in [0.0, 0.03, 0.06, 0.09, 0.12]:
        y = ly1 - (tick / ymax_l) * (ly1 - ly0)
        parts.append(f'<line x1="{lx0}" y1="{y:.1f}" x2="{lx1}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<text x="{lx0-8}" y="{y+4:.1f}" text-anchor="end" font-size="10.5" fill="#475569">{tick:.2f}</text>')

    xs_l = [lx0 + 20 + i * ((lx1 - lx0 - 40) / 7.0) for i in range(8)]
    pts_t = " ".join(f"{xs_l[i]:.1f},{ly1 - (m_t[i]/ymax_l)*(ly1-ly0):.1f}" for i in range(8))
    pts_c = " ".join(f"{xs_l[i]:.1f},{ly1 - (m_c[i]/ymax_l)*(ly1-ly0):.1f}" for i in range(8))
    parts.append(f'<polyline fill="none" stroke="#1d4ed8" stroke-width="2.6" points="{pts_t}"/>')
    parts.append(f'<polyline fill="none" stroke="#64748b" stroke-width="2.4" stroke-dasharray="6,4" points="{pts_c}"/>')
    for i in range(8):
        yt = ly1 - (m_t[i] / ymax_l) * (ly1 - ly0)
        yc = ly1 - (m_c[i] / ymax_l) * (ly1 - ly0)
        parts.append(f'<circle cx="{xs_l[i]:.1f}" cy="{yt:.1f}" r="4" fill="#1d4ed8"/>')
        parts.append(f'<circle cx="{xs_l[i]:.1f}" cy="{yc:.1f}" r="3.8" fill="#64748b"/>')
        parts.append(f'<text x="{xs_l[i]:.1f}" y="{ly1+18}" text-anchor="middle" font-size="10.5" fill="#334155">{weeks[i]}</text>')
    parts.append(f'<line x1="{lx0}" y1="{ly1}" x2="{lx1}" y2="{ly1}" stroke="#64748b" stroke-width="1.2"/>')
    parts.append('<line x1="120" y1="376" x2="146" y2="376" stroke="#1d4ed8" stroke-width="3"/><text x="152" y="380" font-size="11" fill="#1e293b">free_delivery (₹0)</text>')
    parts.append('<line x1="280" y1="376" x2="306" y2="376" stroke="#64748b" stroke-width="2.5" stroke-dasharray="6,4"/><text x="312" y="380" font-size="11" fill="#1e293b">control (₹25)</text>')

    # Right panel: weekly % lift with 95% CI
    rx0, rx1, ry0, ry1 = 565, 995, 70, 330
    ymin_r, ymax_r = -15.0, 55.0

    def map_yr(v: float) -> float:
        return ry1 - ((v - ymin_r) / (ymax_r - ymin_r)) * (ry1 - ry0)

    parts.append(f'<text x="{(rx0+rx1)/2:.1f}" y="54" text-anchor="middle" font-size="12.5" font-weight="600" fill="#334155">Weekly % Lift with 95% CI (Clustered Interaction p &lt; 0.0001)</text>')
    for tick in [-10, 0, 10, 20, 30, 40, 50]:
        y = map_yr(tick)
        stroke = "#0f172a" if tick == 0 else "#e2e8f0"
        sw = "1.3" if tick == 0 else "1"
        dash = ' stroke-dasharray="4,3"' if tick == 0 else ""
        parts.append(f'<line x1="{rx0}" y1="{y:.1f}" x2="{rx1}" y2="{y:.1f}" stroke="{stroke}" stroke-width="{sw}"{dash}/>')
        parts.append(f'<text x="{rx0-8}" y="{y+4:.1f}" text-anchor="end" font-size="10.5" fill="#475569">{tick:+d}%</text>')

    xs_r = [rx0 + 22 + i * ((rx1 - rx0 - 44) / 7.0) for i in range(8)]
    pts_p = " ".join(f"{xs_r[i]:.1f},{map_yr(pct[i]):.1f}" for i in range(8))
    parts.append(f'<polyline fill="none" stroke="#dc2626" stroke-width="2.5" points="{pts_p}"/>')
    for i, r in enumerate(rows):
        yc = map_yr(r["orders_pct_lift"])
        ylo = map_yr(r["orders_pct_ci_low"])
        yhi = map_yr(r["orders_pct_ci_high"])
        parts.append(f'<line x1="{xs_r[i]:.1f}" y1="{ylo:.1f}" x2="{xs_r[i]:.1f}" y2="{yhi:.1f}" stroke="#dc2626" stroke-width="1.6"/>')
        parts.append(f'<line x1="{xs_r[i]-4:.1f}" y1="{ylo:.1f}" x2="{xs_r[i]+4:.1f}" y2="{ylo:.1f}" stroke="#dc2626" stroke-width="1.4"/>')
        parts.append(f'<line x1="{xs_r[i]-4:.1f}" y1="{yhi:.1f}" x2="{xs_r[i]+4:.1f}" y2="{yhi:.1f}" stroke="#dc2626" stroke-width="1.4"/>')
        parts.append(f'<circle cx="{xs_r[i]:.1f}" cy="{yc:.1f}" r="4.2" fill="#dc2626"/>')
        parts.append(f'<text x="{xs_r[i]:.1f}" y="{yhi-6:.1f}" text-anchor="middle" font-size="9.5" font-weight="600" fill="#991b1b">{r["orders_pct_lift"]:+.1f}%</text>')
        parts.append(f'<text x="{xs_r[i]:.1f}" y="{ry1+18}" text-anchor="middle" font-size="10.5" fill="#334155">{weeks[i]}</text>')
    parts.append(f'<line x1="{rx0}" y1="{ry1}" x2="{rx1}" y2="{ry1}" stroke="#64748b" stroke-width="1.2"/>')
    parts.append('<text x="780" y="380" text-anchor="middle" font-size="10.5" fill="#475569">Vertical bars = 95% delta-method CI on % lift</text>')
    parts.append("</svg>")
    OUT_NOVELTY_SVG.write_text("\n".join(parts), encoding="utf-8")


def build_cannibalisation_charts(cannib: dict[str, Any]) -> None:
    """Create Plotly HTML + crisp SVG chart of 24-hour ITT effects (Orders & Variable CM)."""
    by_col = {r["column"]: r for r in cannib["rows"]}
    ord_keys = [
        ("night_orders", "Night (00–04)"),
        ("day_orders_04_08", "Day 04–08"),
        ("day_orders_08_12", "Day 08–12"),
        ("day_orders_12_16", "Day 12–16"),
        ("day_orders_16_20", "Day 16–20"),
        ("day_orders_20_24", "Day 20–24"),
        ("day_orders", "Day TOTAL"),
        ("total_orders", "Total 24-Hour"),
    ]
    cm_keys = [
        ("night_var_cm_a", "Night CM (A)"),
        ("day_var_cm_a", "Day CM (A)"),
        ("total_var_cm_a", "Total 24h CM (A)"),
        ("total_var_cm_b", "Total 24h CM (B)"),
        ("total_var_cm_c", "Total 24h CM (C)"),
    ]

    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=(
            "24-Hour Orders / Assigned User ITT Diff (95% CI)",
            "24-Hour Variable CM / Assigned User ITT Diff (₹, 95% CI)",
        ),
        horizontal_spacing=0.15,
    )
    fig.add_trace(
        go.Bar(
            x=[lbl for _, lbl in ord_keys],
            y=[by_col[k]["diff"] for k, _ in ord_keys],
            error_y=dict(
                type="data",
                array=[by_col[k]["ci_diff_high"] - by_col[k]["diff"] for k, _ in ord_keys],
                visible=True,
            ),
            marker_color=["#1d4ed8", "#94a3b8", "#94a3b8", "#94a3b8", "#94a3b8", "#94a3b8", "#475569", "#0f766e"],
            showlegend=False,
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Bar(
            x=[lbl for _, lbl in cm_keys],
            y=[by_col[k]["diff"] for k, _ in cm_keys],
            error_y=dict(
                type="data",
                array=[by_col[k]["ci_diff_high"] - by_col[k]["diff"] for k, _ in cm_keys],
                visible=True,
            ),
            marker_color=["#dc2626", "#64748b", "#991b1b", "#7f1d1d", "#b91c1c"],
            showlegend=False,
        ),
        row=1,
        col=2,
    )
    fig.add_hline(y=0, line_color="#0f172a", line_width=1.2)
    fig.update_layout(
        title="24-Hour Cannibalisation & Variable Margin Impact (Unadjusted ITT, n = 42,000)",
        template="plotly_white",
        height=450,
        width=1100,
    )
    fig.write_html(str(OUT_CANNIB_HTML), include_plotlyjs="cdn")

    # Crisp SVG (horizontal forest plots: left = Orders/user, right = Variable CM/user)
    svg_w, svg_h = 1040, 390
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" viewBox="0 0 {svg_w} {svg_h}" font-family="Segoe UI, Arial, sans-serif">',
        f'<rect width="{svg_w}" height="{svg_h}" fill="#ffffff"/>',
        '<text x="520" y="28" text-anchor="middle" font-size="16" font-weight="700" fill="#0f172a">24-Hour Cannibalisation Check: ITT Treatment Effects with 95% CIs (n = 42,000)</text>',
    ]

    # Left panel: Orders / user forest plot
    lx0, lx1, ly0, ly1 = 150, 500, 72, 330
    xmin_l, xmax_l = -0.06, 0.22

    def map_xl(v: float) -> float:
        return lx0 + ((v - xmin_l) / (xmax_l - xmin_l)) * (lx1 - lx0)

    parts.append(f'<text x="{(lx0+lx1)/2:.1f}" y="54" text-anchor="middle" font-size="12.5" font-weight="600" fill="#334155">Orders / Assigned User (free_delivery − control)</text>')
    for tick in [-0.05, 0.0, 0.05, 0.10, 0.15, 0.20]:
        x = map_xl(tick)
        stroke = "#0f172a" if tick == 0 else "#e2e8f0"
        dash = ' stroke-dasharray="4,3"' if tick == 0 else ""
        parts.append(f'<line x1="{x:.1f}" y1="{ly0}" x2="{x:.1f}" y2="{ly1}" stroke="{stroke}" stroke-width="1.2"{dash}/>')
        parts.append(f'<text x="{x:.1f}" y="{ly1+16}" text-anchor="middle" font-size="10" fill="#475569">{tick:+.2f}</text>')

    step_l = (ly1 - ly0) / len(ord_keys)
    for i, (k, lbl) in enumerate(ord_keys):
        r = by_col[k]
        yc = ly0 + (i + 0.5) * step_l
        xc = map_xl(r["diff"])
        xlo = map_xl(max(xmin_l, r["ci_diff_low"]))
        xhi = map_xl(min(xmax_l, r["ci_diff_high"]))
        col = "#1d4ed8" if k == "night_orders" else ("#0f766e" if k == "total_orders" else "#475569")
        fw = "700" if k in ("night_orders", "day_orders", "total_orders") else "400"
        parts.append(f'<text x="{lx0-8}" y="{yc+4:.1f}" text-anchor="end" font-size="10.5" font-weight="{fw}" fill="#1e293b">{lbl}</text>')
        parts.append(f'<line x1="{xlo:.1f}" y1="{yc:.1f}" x2="{xhi:.1f}" y2="{yc:.1f}" stroke="{col}" stroke-width="2"/>')
        parts.append(f'<circle cx="{xc:.1f}" cy="{yc:.1f}" r="4.2" fill="{col}"/>')
        parts.append(f'<text x="{xhi+6:.1f}" y="{yc+3.5:.1f}" font-size="9.5" fill="#334155">{r["diff"]:+.4f}</text>')

    # Right panel: Variable CM / user forest plot
    rx0, rx1, ry0, ry1 = 685, 995, 72, 330
    xmin_r, xmax_r = -25.0, 20.0

    def map_xr(v: float) -> float:
        return rx0 + ((v - xmin_r) / (xmax_r - xmin_r)) * (rx1 - rx0)

    parts.append(f'<text x="{(rx0+rx1)/2:.1f}" y="54" text-anchor="middle" font-size="12.5" font-weight="600" fill="#334155">Variable CM / Assigned User (₹, before store cost)</text>')
    for tick in [-20, -10, 0, 10, 20]:
        x = map_xr(tick)
        stroke = "#0f172a" if tick == 0 else "#e2e8f0"
        dash = ' stroke-dasharray="4,3"' if tick == 0 else ""
        parts.append(f'<line x1="{x:.1f}" y1="{ry0}" x2="{x:.1f}" y2="{ry1}" stroke="{stroke}" stroke-width="1.2"{dash}/>')
        parts.append(f'<text x="{x:.1f}" y="{ry1+16}" text-anchor="middle" font-size="10" fill="#475569">₹{tick:+d}</text>')

    step_r = (ry1 - ry0) / len(cm_keys)
    for i, (k, lbl) in enumerate(cm_keys):
        r = by_col[k]
        yc = ry0 + (i + 0.5) * step_r
        xc = map_xr(r["diff"])
        xlo = map_xr(max(xmin_r, r["ci_diff_low"]))
        xhi = map_xr(min(xmax_r, r["ci_diff_high"]))
        col = "#dc2626" if r["diff"] < 0 else "#475569"
        parts.append(f'<text x="{rx0-8}" y="{yc+4:.1f}" text-anchor="end" font-size="10.5" font-weight="600" fill="#1e293b">{lbl}</text>')
        parts.append(f'<line x1="{xlo:.1f}" y1="{yc:.1f}" x2="{xhi:.1f}" y2="{yc:.1f}" stroke="{col}" stroke-width="2.2"/>')
        parts.append(f'<circle cx="{xc:.1f}" cy="{yc:.1f}" r="4.5" fill="{col}"/>')
        parts.append(f'<text x="{xhi+6:.1f}" y="{yc+3.5:.1f}" font-size="9.5" fill="#334155">{r["diff"]:+.2f}</text>')

    parts.append('<text x="520" y="376" text-anchor="middle" font-size="10.5" fill="#475569">Unadjusted ITT across all 42,000 assigned users; horizontal bars = 95% Welch CIs. Fixed store cost excluded (unchanged across arms).</text>')
    parts.append("</svg>")
    OUT_CANNIB_SVG.write_text("\n".join(parts), encoding="utf-8")


def main() -> None:
    cost_sheet = json.loads((PROCESSED_DIR / "cost_sheet.json").read_text(encoding="utf-8"))
    sql_text = SQL_FILE.read_text(encoding="utf-8")

    con = duckdb.connect()
    con.execute(f"SET file_search_path = '{REPO_ROOT.as_posix()}';")
    con.execute(sql_text)

    df_users = con.execute("SELECT * FROM v_exp_users_master").df()
    df_night_orders = con.execute("SELECT * FROM v_exp_night_orders").df()
    df_panel = con.execute("SELECT * FROM v_exp_user_week_panel").df()
    compliance_cur = con.execute("SELECT * FROM v_exp_compliance")
    comp_cols = [d[0] for d in compliance_cur.description]
    compliance_rows = [to_builtin(dict(zip(comp_cols, r))) for r in compliance_cur.fetchall()]
    con.close()

    assert len(df_users) == 42000, f"Expected 42,000 assigned users, got {len(df_users)}"
    assert len(df_night_orders) == 29343, f"Expected 29,343 night orders, got {len(df_night_orders)}"
    assert len(df_panel) == 42000 * 8, f"Expected 336,000 user-week rows, got {len(df_panel)}"

    core_night = compute_core_night_table(df_users, df_night_orders)
    randomisation = compute_randomisation_checks(df_users, compliance_rows)
    novelty = compute_novelty_analysis(df_users, df_panel, cost_sheet)
    cannib = compute_24h_cannibalisation(df_users)
    subgroups = compute_exploratory_subgroups(df_users)

    # Export CSV tables
    write_csv(OUT_DIR / "exp_core_night_table.csv", to_builtin(core_night["core_rows"]))
    write_csv(OUT_DIR / "exp_randomisation_balance.csv", to_builtin(randomisation["balance_rows"]))
    write_csv(OUT_DIR / "exp_weekly_novelty.csv", to_builtin(novelty["weekly_rows"]))
    write_csv(OUT_DIR / "exp_24h_cannibalisation.csv", to_builtin(cannib["rows"]))
    write_csv(OUT_DIR / "exp_subgroups_exploratory.csv", to_builtin(subgroups["rows"]))

    # Export charts
    build_novelty_charts(novelty)
    build_cannibalisation_charts(cannib)

    payload = to_builtin(
        {
            "meta": {
                "source": "data/processed/ only (zero data/raw dependency)",
                "sql_file": "sql/05_experiment_analysis.sql",
                "assigned_users_total": int(len(df_users)),
                "night_orders_since_launch": int(len(df_night_orders)),
                "panel_rows_user_x_week": int(len(df_panel)),
                "cost_sheet": cost_sheet,
            },
            "core_night": core_night,
            "randomisation": randomisation,
            "novelty": novelty,
            "cannibalisation_24h": cannib,
            "exploratory_subgroups": subgroups,
        }
    )

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote {OUT_JSON} ({OUT_JSON.stat().st_size:,} bytes)")
    print(f"Wrote {OUT_NOVELTY_SVG} ({OUT_NOVELTY_SVG.stat().st_size:,} bytes)")
    print(f"Wrote {OUT_CANNIB_SVG} ({OUT_CANNIB_SVG.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
