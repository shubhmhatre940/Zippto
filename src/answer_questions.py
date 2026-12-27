"""Phase 3: Execute all 12 SQL business questions and produce code-backed answer tables.

- Q1-Q9 and Q12 run strictly from data/processed/ (zero dependency on data/raw/).
- Q10 and Q11 run their main raw-data SQL queries on data/raw/orders.csv when present,
  and fall back to outputs/cleaning_audit.json only when data/raw/orders.csv is absent.
- Q12 significance tests include ALL 42,000 assigned users (including users with 0 night orders).
- Writes outputs/answers_12_questions.json, outputs/answers_table.csv, and
  docs/answers_12_questions.md.
"""

from __future__ import annotations

import csv
import json
import math
import os
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
from scipy import stats

REPO_ROOT = Path(__file__).resolve().parent.parent
SQL_Q_DIR = REPO_ROOT / "sql" / "questions"
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
OUT_JSON = REPO_ROOT / "outputs" / "answers_12_questions.json"
OUT_CSV = REPO_ROOT / "outputs" / "answers_table.csv"
OUT_MD = REPO_ROOT / "docs" / "answers_12_questions.md"

# Verbatim questions quoted directly from data/raw/questions.md
VERBATIM_QUESTIONS: dict[int, str] = {
    1: "How many **delivered orders** are there after cleaning (all 16 weeks)?",
    2: "What is the **net GMV** (GMV minus refunds) by city since launch? Rank the cities.",
    3: "What **share of orders** since launch are night orders (%)?",
    4: "What is the **average order value** (GMV) of night orders and of day orders since launch?",
    5: "What is the **on-time %** (delivered within the promised minutes) for night and for day orders since launch?",
    6: "What is the **contribution margin per order** for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)?",
    7: "Which **city** has the most negative contribution margin per night order?",
    8: "What is the **night repeat rate**: of customers with at least one night order since launch, what % placed 2 or more?",
    9: "What is the **refund rate** (refunded GMV as % of GMV) for night and for day orders since launch?",
    10: "How many **duplicate order rows** did you remove?",
    11: "How many **raw rows** have timestamps stamped in UTC?",
    12: "Experiment: how many **night orders per assigned user** did the free-delivery group and the control group place since launch, and what is the % lift?",
}


def get_raw_dir() -> Path:
    return Path(os.environ.get("ZIPPTO_RAW_DIR", str(REPO_ROOT / "data" / "raw")))


def to_builtin(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): to_builtin(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_builtin(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return None if np.isnan(obj) else float(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if hasattr(obj, "isoformat"):
        return obj.isoformat(sep=" ") if hasattr(obj, "hour") else obj.isoformat()
    return obj


def run_sql_file(con: duckdb.DuckDBPyConnection, path: Path) -> list[dict[str, Any]]:
    sql = path.read_text(encoding="utf-8")
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    return [to_builtin(dict(zip(cols, row))) for row in cur.fetchall()]


def _welch_diff_ci(a: np.ndarray, b: np.ndarray) -> dict[str, Any]:
    """Two-sample Welch difference (a - b), 95% CI, t-stat, df, and p-value."""
    n_a, n_b = len(a), len(b)
    mean_a, mean_b = float(a.mean()), float(b.mean())
    var_a, var_b = float(a.var(ddof=1)), float(b.var(ddof=1))
    diff = mean_a - mean_b
    se = math.sqrt(var_a / n_a + var_b / n_b)
    num = (var_a / n_a + var_b / n_b) ** 2
    den = (var_a / n_a) ** 2 / (n_a - 1) + (var_b / n_b) ** 2 / (n_b - 1)
    df_w = num / den
    t_crit = float(stats.t.ppf(0.975, df_w))
    t_res = stats.ttest_ind(a, b, equal_var=False)
    return {
        "mean_free_delivery": round(mean_a, 4),
        "mean_control": round(mean_b, 4),
        "diff": round(diff, 4),
        "se": round(se, 4),
        "ci95": [round(diff - t_crit * se, 4), round(diff + t_crit * se, 4)],
        "welch_t_stat": round(float(t_res.statistic), 4),
        "welch_df": round(float(df_w), 2),
        "welch_p_value": float(t_res.pvalue),
    }


def compute_q12_significance(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Run significance tests on ALL 42,000 assigned users (including 0-order users)."""
    df = con.execute(
        """
        SELECT
            e.customer_id,
            e.experiment_group,
            COALESCE(o.night_orders, 0) AS night_orders,
            COALESCE(o.cm_headline_sum, 0.0) AS night_cm_headline,
            COALESCE(o.cm_before_store_sum, 0.0) AS night_cm_before_store,
            COALESCE(o.delivery_fee_sum, 0.0) AS night_delivery_fee
        FROM read_parquet('data/processed/experiment_assignment.parquet') e
        LEFT JOIN (
            SELECT
                customer_id,
                COUNT(*) AS night_orders,
                SUM(cm_headline) AS cm_headline_sum,
                SUM(net_revenue - rider_cost - packaging_cost) AS cm_before_store_sum,
                SUM(delivery_fee) AS delivery_fee_sum
            FROM read_parquet('data/processed/orders_delivered.parquet')
            WHERE is_since_launch AND is_night
            GROUP BY customer_id
        ) o
            ON e.customer_id = o.customer_id
        """
    ).fetchdf()

    fd_mask = df["experiment_group"] == "free_delivery"
    ct_mask = df["experiment_group"] == "control"

    fd = df.loc[fd_mask, "night_orders"].to_numpy(dtype=float)
    ct = df.loc[ct_mask, "night_orders"].to_numpy(dtype=float)

    n_fd, n_ct = len(fd), len(ct)
    mean_fd, mean_ct = float(fd.mean()), float(ct.mean())
    var_fd, var_ct = float(fd.var(ddof=1)), float(ct.var(ddof=1))

    # Welch's two-sample t-test (includes all zero-order assigned users)
    t_res = stats.ttest_ind(fd, ct, equal_var=False)
    diff = mean_fd - mean_ct
    se_diff = math.sqrt(var_fd / n_fd + var_ct / n_ct)
    num = (var_fd / n_fd + var_ct / n_ct) ** 2
    den = (var_fd / n_fd) ** 2 / (n_fd - 1) + (var_ct / n_ct) ** 2 / (n_ct - 1)
    df_w = num / den
    t_crit = float(stats.t.ppf(0.975, df_w))
    ci_abs = [diff - t_crit * se_diff, diff + t_crit * se_diff]

    # Delta-method 95% CI on relative lift (mean_fd / mean_ct - 1)
    rel_lift = (mean_fd / mean_ct) - 1.0
    se_rel = math.sqrt((var_fd / n_fd) / (mean_ct ** 2) + (mean_fd ** 2) * (var_ct / n_ct) / (mean_ct ** 4))
    ci_rel_pct = [100.0 * (rel_lift - 1.959963984540054 * se_rel), 100.0 * (rel_lift + 1.959963984540054 * se_rel)]

    # Non-parametric Mann-Whitney U test (all 42,000 assigned users)
    mw_res = stats.mannwhitneyu(fd, ct, alternative="two-sided")

    # Conversion (any night order) two-proportion z-test (all 42,000 assigned users)
    k_fd, k_ct = int((fd > 0).sum()), int((ct > 0).sum())
    p_fd, p_ct = k_fd / n_fd, k_ct / n_ct
    p_pool = (k_fd + k_ct) / (n_fd + n_ct)
    se_pool = math.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n_fd + 1.0 / n_ct))
    z_conv = (p_fd - p_ct) / se_pool
    p_conv = float(2.0 * (1.0 - stats.norm.cdf(abs(z_conv))))

    # Active-buyer frequency Welch t-test (decomposition only)
    fd_act = fd[fd > 0]
    ct_act = ct[ct > 0]
    t_act = stats.ttest_ind(fd_act, ct_act, equal_var=False)

    # Incremental ITT night contribution margin per assigned user (all 42,000 users, incl. zeros)
    fd_cm_arr = df.loc[fd_mask, "night_cm_headline"].to_numpy(dtype=float)
    ct_cm_arr = df.loc[ct_mask, "night_cm_headline"].to_numpy(dtype=float)
    cm_after_store_itt = _welch_diff_ci(fd_cm_arr, ct_cm_arr)

    fd_var_cm_arr = df.loc[fd_mask, "night_cm_before_store"].to_numpy(dtype=float)
    ct_var_cm_arr = df.loc[ct_mask, "night_cm_before_store"].to_numpy(dtype=float)
    cm_before_store_itt = _welch_diff_ci(fd_var_cm_arr, ct_var_cm_arr)

    fd_orders = int(fd.sum())
    ct_orders = int(ct.sum())

    return {
        "n_free_delivery_assigned": n_fd,
        "n_control_assigned": n_ct,
        "zero_order_free_delivery": int((fd == 0).sum()),
        "zero_order_control": int((ct == 0).sum()),
        "mean_free_delivery": round(mean_fd, 6),
        "mean_control": round(mean_ct, 6),
        "sd_free_delivery": round(math.sqrt(var_fd), 6),
        "sd_control": round(math.sqrt(var_ct), 6),
        "abs_lift": round(diff, 6),
        "abs_lift_ci95": [round(ci_abs[0], 6), round(ci_abs[1], 6)],
        "pct_lift": round(100.0 * rel_lift, 4),
        "pct_lift_ci95": [round(ci_rel_pct[0], 4), round(ci_rel_pct[1], 4)],
        "welch_t_stat": round(float(t_res.statistic), 4),
        "welch_df": round(float(df_w), 2),
        "welch_p_value": float(t_res.pvalue),
        "mann_whitney_u": float(mw_res.statistic),
        "mann_whitney_p_value": float(mw_res.pvalue),
        "conversion_free_delivery_pct": round(100.0 * p_fd, 4),
        "conversion_control_pct": round(100.0 * p_ct, 4),
        "conversion_diff_pp": round(100.0 * (p_fd - p_ct), 4),
        "conversion_z_stat": round(float(z_conv), 4),
        "conversion_p_value": p_conv,
        "active_buyer_mean_free_delivery": round(float(fd_act.mean()), 4),
        "active_buyer_mean_control": round(float(ct_act.mean()), 4),
        "active_buyer_pct_lift": round(100.0 * (float(fd_act.mean()) / float(ct_act.mean()) - 1.0), 2),
        "active_buyer_welch_p_value": float(t_act.pvalue),
        "experiment_economics_headline_opt_a": {
            "free_delivery_total_cm_inr": round(float(fd_cm_arr.sum()), 2),
            "control_total_cm_inr": round(float(ct_cm_arr.sum()), 2),
            "free_delivery_cm_per_night_order_inr": round(float(fd_cm_arr.sum()) / fd_orders, 2),
            "control_cm_per_night_order_inr": round(float(ct_cm_arr.sum()) / ct_orders, 2),
            "free_delivery_cm_per_assigned_user_inr": round(cm_after_store_itt["mean_free_delivery"], 2),
            "control_cm_per_assigned_user_inr": round(cm_after_store_itt["mean_control"], 2),
            "incremental_cm_per_assigned_user_after_store": cm_after_store_itt,
            "incremental_cm_per_assigned_user_before_store": cm_before_store_itt,
        },
    }


def compute_diagnostics(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Extra diagnostic checks to flag surprises or dual readings honestly."""
    # Check Q8 night repeat rate split by experiment group
    q8_by_exp = [
        to_builtin(dict(zip(["experiment_group", "night_customers", "repeat_customers", "repeat_rate_pct", "avg_night_orders"], r)))
        for r in con.execute(
            """
            WITH c AS (
                SELECT customer_id, experiment_group, COUNT(*) AS n
                FROM read_parquet('data/processed/orders_delivered.parquet')
                WHERE is_since_launch AND is_night
                GROUP BY customer_id, experiment_group
            )
            SELECT
                experiment_group,
                COUNT(*) AS night_customers,
                COUNT(*) FILTER (WHERE n >= 2) AS repeat_customers,
                ROUND(100.0 * COUNT(*) FILTER (WHERE n >= 2) / COUNT(*), 2) AS repeat_rate_pct,
                ROUND(AVG(n), 2) AS avg_night_orders
            FROM c
            GROUP BY experiment_group
            ORDER BY experiment_group
            """
        ).fetchall()
    ]

    # Check Q5 on-time if night had used day's 10-min SLA (to explain why night on-time % > day on-time %)
    q5_sla_check = [
        to_builtin(dict(zip(["daypart", "promised_min", "avg_deliv_min", "pct_within_10m", "pct_within_15m"], r)))
        for r in con.execute(
            """
            SELECT
                CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
                MIN(promised_minutes) AS promised_min,
                ROUND(AVG(delivered_minutes), 2) AS avg_deliv_min,
                ROUND(100.0 * COUNT(*) FILTER (WHERE delivered_minutes <= 10) / COUNT(*), 2) AS pct_within_10m,
                ROUND(100.0 * COUNT(*) FILTER (WHERE delivered_minutes <= 15) / COUNT(*), 2) AS pct_within_15m
            FROM read_parquet('data/processed/orders_delivered.parquet')
            WHERE is_since_launch
            GROUP BY is_night
            ORDER BY is_night DESC
            """
        ).fetchall()
    ]

    # Check Q2 net GMV if discounts were also deducted vs gross GMV - refunds
    q2_disc_check = [
        to_builtin(dict(zip(["city", "net_gmv_minus_refunds", "gmv_minus_refunds_and_discounts"], r)))
        for r in con.execute(
            """
            SELECT
                city,
                ROUND(SUM(gmv) - SUM(refund_gmv_abs), 2),
                ROUND(SUM(gmv) - SUM(refund_gmv_abs) - SUM(discount), 2)
            FROM read_parquet('data/processed/orders_delivered.parquet')
            WHERE is_since_launch
            GROUP BY city
            ORDER BY 2 DESC
            """
        ).fetchall()
    ]

    # Check Q9 refund rate under erroneous refund-timestamp attribution vs parent-order attribution
    q9_wrong_attr = [
        to_builtin(dict(zip(["daypart", "refund_gmv_if_by_refund_ts", "gross_gmv", "wrong_refund_rate_pct"], r)))
        for r in con.execute(
            """
            WITH g AS (
                SELECT is_night, SUM(gmv) AS gross_gmv
                FROM read_parquet('data/processed/orders_delivered.parquet')
                WHERE is_since_launch
                GROUP BY is_night
            ),
            r_wrong AS (
                SELECT is_night, -SUM(gmv) AS ref_gmv
                FROM read_parquet('data/processed/orders_all_cleaned.parquet')
                WHERE status = 'REFUNDED' AND is_since_launch
                GROUP BY is_night
            )
            SELECT
                CASE WHEN g.is_night THEN 'Night' ELSE 'Day' END,
                ROUND(r.ref_gmv, 2),
                ROUND(g.gross_gmv, 2),
                ROUND(100.0 * r.ref_gmv / g.gross_gmv, 4)
            FROM g JOIN r_wrong r ON g.is_night = r.is_night
            ORDER BY g.is_night DESC
            """
        ).fetchall()
    ]

    return {
        "q8_repeat_by_experiment_group": q8_by_exp,
        "q5_sla_10m_vs_15m_comparison": q5_sla_check,
        "q2_net_gmv_vs_minus_discounts": q2_disc_check,
        "q9_erroneous_refund_ts_attribution": q9_wrong_attr,
    }


def execute_all_questions() -> dict[str, Any]:
    raw_dir = get_raw_dir()
    raw_present = (raw_dir / "orders.csv").exists()

    prev_cwd = Path.cwd()
    os.chdir(REPO_ROOT)
    try:
        con = duckdb.connect(":memory:")

        # Map Q1-Q12 to their SQL files
        q_sql_files: dict[int, Path] = {
            1: SQL_Q_DIR / "q01_delivered_orders.sql",
            2: SQL_Q_DIR / "q02_net_gmv_by_city.sql",
            3: SQL_Q_DIR / "q03_night_order_share.sql",
            4: SQL_Q_DIR / "q04_aov_night_vs_day.sql",
            5: SQL_Q_DIR / "q05_ontime_night_vs_day.sql",
            6: SQL_Q_DIR / "q06_cm_per_order.sql",
            7: SQL_Q_DIR / "q07_worst_city_night_cm.sql",
            8: SQL_Q_DIR / "q08_night_repeat_rate.sql",
            9: SQL_Q_DIR / "q09_refund_rate.sql",
            10: SQL_Q_DIR / ("q10_duplicates_raw.sql" if raw_present else "q10_duplicates_audit.sql"),
            11: SQL_Q_DIR / ("q11_utc_rows_raw.sql" if raw_present else "q11_utc_rows_audit.sql"),
            12: SQL_Q_DIR / "q12_experiment_lift.sql",
        }

        results: dict[str, Any] = {}
        for qnum in range(1, 13):
            path = q_sql_files[qnum]
            rows = run_sql_file(con, path)
            entry: dict[str, Any] = {
                "question_number": qnum,
                "question_verbatim": VERBATIM_QUESTIONS[qnum],
                "sql_file_executed": path.relative_to(REPO_ROOT).as_posix(),
                "main_sql_file": (
                    (SQL_Q_DIR / "q10_duplicates_raw.sql").relative_to(REPO_ROOT).as_posix()
                    if qnum == 10
                    else (
                        (SQL_Q_DIR / "q11_utc_rows_raw.sql").relative_to(REPO_ROOT).as_posix()
                        if qnum == 11
                        else path.relative_to(REPO_ROOT).as_posix()
                    )
                ),
                "rows": rows,
            }
            if qnum == 10:
                entry["fallback_sql_file"] = (SQL_Q_DIR / "q10_duplicates_audit.sql").relative_to(REPO_ROOT).as_posix()
                entry["executed_mode"] = "raw" if raw_present else "audit_fallback"
            elif qnum == 11:
                entry["fallback_sql_file"] = (SQL_Q_DIR / "q11_utc_rows_audit.sql").relative_to(REPO_ROOT).as_posix()
                entry["executed_mode"] = "raw" if raw_present else "audit_fallback"
            else:
                entry["executed_mode"] = "processed"
            results[f"q{qnum:02d}"] = entry

        q12_sig = compute_q12_significance(con)
        diagnostics = compute_diagnostics(con)
        con.close()
    finally:
        os.chdir(prev_cwd)

    # D9 Sensitivity stability check (does overall Night Owl profitability conclusion or worst city change?)
    q6_night = next(r for r in results["q06"]["rows"] if r["daypart"] == "Night")
    q7_rows = results["q07"]["rows"]
    worst_a = min(q7_rows, key=lambda r: r["cm_per_order_headline_opt_a"])["city"]
    worst_b = min(q7_rows, key=lambda r: r["cm_per_order_sens_b"])["city"]
    worst_c = min(q7_rows, key=lambda r: r["cm_per_order_sens_c"])["city"]
    order_a = [r["city"] for r in sorted(q7_rows, key=lambda r: r["cm_per_order_headline_opt_a"])]
    order_b = [r["city"] for r in sorted(q7_rows, key=lambda r: r["cm_per_order_sens_b"])]
    order_c = [r["city"] for r in sorted(q7_rows, key=lambda r: r["cm_per_order_sens_c"])]

    d9_sensitivity_verdict = {
        "night_losing_money_opt_a": q6_night["cm_per_order_headline_opt_a"] < 0,
        "night_losing_money_opt_b": q6_night["cm_per_order_sens_b"] < 0,
        "night_losing_money_opt_c": q6_night["cm_per_order_sens_c"] < 0,
        "overall_conclusion_changes_across_abc": not (
            (q6_night["cm_per_order_headline_opt_a"] < 0)
            == (q6_night["cm_per_order_sens_b"] < 0)
            == (q6_night["cm_per_order_sens_c"] < 0)
        ),
        "worst_city_opt_a": worst_a,
        "worst_city_opt_b": worst_b,
        "worst_city_opt_c": worst_c,
        "worst_city_changes_across_abc": not (worst_a == worst_b == worst_c),
        "city_ranking_worst_to_best_opt_a": order_a,
        "city_ranking_worst_to_best_opt_b": order_b,
        "city_ranking_worst_to_best_opt_c": order_c,
        "cities_profitable_at_night_opt_a": [r["city"] for r in q7_rows if r["cm_per_order_headline_opt_a"] > 0],
        "cities_profitable_at_night_opt_b": [r["city"] for r in q7_rows if r["cm_per_order_sens_b"] > 0],
        "cities_profitable_at_night_opt_c": [r["city"] for r in q7_rows if r["cm_per_order_sens_c"] > 0],
    }

    payload = {
        "raw_data_present": raw_present,
        "questions": results,
        "q12_significance": q12_sig,
        "d9_sensitivity_verdict": d9_sensitivity_verdict,
        "diagnostics": diagnostics,
    }

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote {OUT_JSON} ({OUT_JSON.stat().st_size:,} bytes)")
    return payload


if __name__ == "__main__":
    execute_all_questions()
