"""Independent verification suite for Phase 3 (all 12 business questions).

- Recomputes Q1-Q9 and Q12 in pandas/Python strictly from data/processed/ alone
  and verifies agreement against DuckDB SQL queries and outputs/answers_12_questions.json
  (counts exact, money within ₹0.01, percentages within 0.01 pp).
- Verifies Q10 and Q11 via audit-trail invariants when data/raw/ is absent, and via
  direct raw CSV SQL + pandas recount when data/raw/ is present (@requires_raw).
- Verifies verbatim question wording matches data/raw/questions.md when present (@requires_raw).
- Verifies Q12 lift and significance tests include all 42,000 assigned users (including zeros).
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest
from scipy import stats

from src.answer_questions import VERBATIM_QUESTIONS, execute_all_questions

REPO_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
SQL_Q_DIR = REPO_ROOT / "sql" / "questions"
ANSWERS_JSON = REPO_ROOT / "outputs" / "answers_12_questions.json"
AUDIT_JSON = REPO_ROOT / "outputs" / "cleaning_audit.json"
RAW_DIR = Path(os.environ.get("ZIPPTO_RAW_DIR", str(REPO_ROOT / "data" / "raw")))

MONEY_TOL = 0.01
PCT_TOL = 0.01


def _raw_available() -> bool:
    return RAW_DIR.exists() and (RAW_DIR / "orders.csv").exists()


requires_raw = pytest.mark.skipif(
    not _raw_available(),
    reason=f"Raw data directory is absent ({RAW_DIR}); skipping raw-source Q10/Q11/questions.md verification.",
)


@pytest.fixture(scope="module")
def answers() -> dict:
    assert ANSWERS_JSON.exists(), f"Missing {ANSWERS_JSON}; run src/answer_questions.py first."
    return json.loads(ANSWERS_JSON.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def processed_dfs() -> dict[str, pd.DataFrame | dict]:
    return {
        "delivered": pd.read_parquet(PROCESSED_DIR / "orders_delivered.parquet"),
        "all_cleaned": pd.read_parquet(PROCESSED_DIR / "orders_all_cleaned.parquet"),
        "store_nights": pd.read_parquet(PROCESSED_DIR / "store_nights.parquet"),
        "exp": pd.read_parquet(PROCESSED_DIR / "experiment_assignment.parquet"),
        "rider_cost": pd.read_parquet(PROCESSED_DIR / "cost_rider_by_hour.parquet"),
        "cost_sheet": json.loads((PROCESSED_DIR / "cost_sheet.json").read_text(encoding="utf-8")),
    }


def _run_sql(rel_path: str) -> list[dict]:
    prev = Path.cwd()
    os.chdir(REPO_ROOT)
    try:
        con = duckdb.connect(":memory:")
        cur = con.execute((REPO_ROOT / rel_path).read_text(encoding="utf-8"))
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        con.close()
        return rows
    finally:
        os.chdir(prev)


# =============================================================================
# PROCESSED-ONLY INDEPENDENT RECOMPUTATION TESTS (PASS WITHOUT data/raw/)
# =============================================================================


def test_q01_to_q05_match_independent_pandas(answers: dict, processed_dfs: dict) -> None:
    df = processed_dfs["delivered"]
    sl = df[df["is_since_launch"]]
    sl_night = sl[sl["is_night"]]
    sl_day = sl[~sl["is_night"]]

    # Q1: delivered orders (all 16 weeks)
    q1 = answers["questions"]["q01"]["rows"][0]
    assert q1["delivered_orders_all_16_weeks"] == len(df) == 316_981

    # Q2: net GMV (GMV - refunds) by city since launch, ranked
    q2_rows = answers["questions"]["q02"]["rows"]
    pd_q2 = (
        sl.groupby("city")
        .agg(gross=("gmv", "sum"), ref=("refund_gmv_abs", "sum"))
        .assign(net=lambda d: d["gross"] - d["ref"])
        .sort_values("net", ascending=False)
    )
    assert [r["city"] for r in q2_rows] == list(pd_q2.index)
    for r in q2_rows:
        c = r["city"]
        assert r["gross_gmv_inr"] == pytest.approx(float(pd_q2.loc[c, "gross"]), abs=MONEY_TOL)
        assert r["refunded_gmv_inr"] == pytest.approx(float(pd_q2.loc[c, "ref"]), abs=MONEY_TOL)
        assert r["net_gmv_inr"] == pytest.approx(float(pd_q2.loc[c, "net"]), abs=MONEY_TOL)

    # Q3: night order share since launch (%)
    q3 = answers["questions"]["q03"]["rows"][0]
    assert q3["night_orders"] == len(sl_night) == 29_343
    assert q3["total_orders_since_launch"] == len(sl) == 173_726
    assert q3["night_order_share_pct"] == pytest.approx(100.0 * len(sl_night) / len(sl), abs=PCT_TOL)

    # Q4: AOV (gross GMV) night vs day since launch
    q4_map = {r["daypart"]: r for r in answers["questions"]["q04"]["rows"]}
    assert q4_map["Night"]["aov_gross_gmv_inr"] == pytest.approx(float(sl_night["gmv"].mean()), abs=MONEY_TOL)
    assert q4_map["Day"]["aov_gross_gmv_inr"] == pytest.approx(float(sl_day["gmv"].mean()), abs=MONEY_TOL)

    # Q5: On-time % (inclusive <=) night vs day since launch
    q5_map = {r["daypart"]: r for r in answers["questions"]["q05"]["rows"]}
    night_ot = 100.0 * float((sl_night["delivered_minutes"] <= sl_night["promised_minutes"]).mean())
    day_ot = 100.0 * float((sl_day["delivered_minutes"] <= sl_day["promised_minutes"]).mean())
    assert q5_map["Night"]["on_time_pct"] == pytest.approx(night_ot, abs=PCT_TOL)
    assert q5_map["Day"]["on_time_pct"] == pytest.approx(day_ot, abs=PCT_TOL)


def test_q06_q07_cm_and_d9_sensitivities_match_pandas_and_cost_sheet(
    answers: dict, processed_dfs: dict
) -> None:
    df = processed_dfs["delivered"]
    sn = processed_dfs["store_nights"]
    rc = processed_dfs["rider_cost"].set_index("hour")["rider_cost_per_order"]
    cs = processed_dfs["cost_sheet"]

    gm_rate = float(cs["gross_margin_on_goods"])
    pkg_rate = float(cs["packaging_cost_per_order"])
    sn_rate = float(cs["night_store_cost_per_store_per_night_inr"])

    sl = df[df["is_since_launch"]].copy()
    sl["rc_check"] = sl["order_hour_ist"].map(rc)
    sl["nr_a"] = gm_rate * (sl["gmv"] - sl["discount"]) + sl["delivery_fee"]
    sl["nr_c"] = gm_rate * (sl["gmv"] - sl["refund_gmv_abs"] - sl["discount"]) + sl["delivery_fee"]

    total_sn_cost = float(len(sn) * sn_rate)
    assert float(sn["fixed_night_store_cost"].sum()) == pytest.approx(total_sn_cost, abs=MONEY_TOL)

    # Q6 verification (Night & Day across Options A, B, C)
    q6_map = {r["daypart"]: r for r in answers["questions"]["q06"]["rows"]}
    for label, sub, sn_cost in [
        ("Night", sl[sl["is_night"]], total_sn_cost),
        ("Day", sl[~sl["is_night"]], 0.0),
    ]:
        n = len(sub)
        tot_a = float(sub["nr_a"].sum() - sub["rc_check"].sum() - n * pkg_rate - sn_cost)
        tot_b = float(tot_a - sub["refund_gmv_abs"].sum())
        tot_c = float(sub["nr_c"].sum() - sub["rc_check"].sum() - n * pkg_rate - sn_cost)

        # Must also agree with pre-computed orders_delivered columns within ₹0.01
        assert tot_a == pytest.approx(float(sub["cm_headline"].sum()), abs=MONEY_TOL)
        assert tot_b == pytest.approx(float(sub["cm_sens_b"].sum()), abs=MONEY_TOL)
        assert tot_c == pytest.approx(float(sub["cm_sens_c"].sum()), abs=MONEY_TOL)

        row = q6_map[label]
        assert row["total_cm_headline_opt_a"] == pytest.approx(tot_a, abs=MONEY_TOL)
        assert row["cm_per_order_headline_opt_a"] == pytest.approx(tot_a / n, abs=MONEY_TOL)
        assert row["total_cm_sens_b"] == pytest.approx(tot_b, abs=MONEY_TOL)
        assert row["cm_per_order_sens_b"] == pytest.approx(tot_b / n, abs=MONEY_TOL)
        assert row["total_cm_sens_c"] == pytest.approx(tot_c, abs=MONEY_TOL)
        assert row["cm_per_order_sens_c"] == pytest.approx(tot_c / n, abs=MONEY_TOL)

    # Q7 verification (all 4 cities across Options A, B, C)
    q7_map = {r["city"]: r for r in answers["questions"]["q07"]["rows"]}
    sl_night = sl[sl["is_night"]]
    city_sn_cost = sn.groupby("city")["fixed_night_store_cost"].sum()
    for city, grp in sl_night.groupby("city"):
        n = len(grp)
        c_sn = float(city_sn_cost[city])
        tot_a = float(grp["nr_a"].sum() - grp["rc_check"].sum() - n * pkg_rate - c_sn)
        tot_b = float(tot_a - grp["refund_gmv_abs"].sum())
        tot_c = float(grp["nr_c"].sum() - grp["rc_check"].sum() - n * pkg_rate - c_sn)

        r = q7_map[city]
        assert r["cm_per_order_headline_opt_a"] == pytest.approx(tot_a / n, abs=MONEY_TOL)
        assert r["total_cm_headline_opt_a"] == pytest.approx(tot_a, abs=MONEY_TOL)
        assert r["cm_per_order_sens_b"] == pytest.approx(tot_b / n, abs=MONEY_TOL)
        assert r["total_cm_sens_b"] == pytest.approx(tot_b, abs=MONEY_TOL)
        assert r["cm_per_order_sens_c"] == pytest.approx(tot_c / n, abs=MONEY_TOL)
        assert r["total_cm_sens_c"] == pytest.approx(tot_c, abs=MONEY_TOL)

    # D9 sensitivity verdict checks
    verdict = answers["d9_sensitivity_verdict"]
    assert verdict["night_losing_money_opt_a"] is True
    assert verdict["night_losing_money_opt_b"] is True
    assert verdict["night_losing_money_opt_c"] is True
    assert verdict["overall_conclusion_changes_across_abc"] is False
    assert verdict["worst_city_opt_a"] == verdict["worst_city_opt_b"] == verdict["worst_city_opt_c"] == "Hyderabad"
    assert verdict["worst_city_changes_across_abc"] is False


def test_q08_q09_match_independent_pandas(answers: dict, processed_dfs: dict) -> None:
    df = processed_dfs["delivered"]
    sl = df[df["is_since_launch"]]
    sl_night = sl[sl["is_night"]]
    sl_day = sl[~sl["is_night"]]

    # Q8: Night repeat rate
    q8 = answers["questions"]["q08"]["rows"][0]
    counts = sl_night.groupby("customer_id").size()
    assert q8["customers_with_ge1_night_order"] == len(counts) == 8_968
    assert q8["customers_with_ge2_night_orders"] == int((counts >= 2).sum()) == 7_687
    assert q8["night_repeat_rate_pct"] == pytest.approx(100.0 * float((counts >= 2).mean()), abs=PCT_TOL)

    # Q9: Refund rate (refunded GMV as % of GMV)
    q9_map = {r["daypart"]: r for r in answers["questions"]["q09"]["rows"]}
    night_rr = 100.0 * float(sl_night["refund_gmv_abs"].sum() / sl_night["gmv"].sum())
    day_rr = 100.0 * float(sl_day["refund_gmv_abs"].sum() / sl_day["gmv"].sum())
    assert q9_map["Night"]["refund_rate_gmv_pct"] == pytest.approx(night_rr, abs=PCT_TOL)
    assert q9_map["Day"]["refund_rate_gmv_pct"] == pytest.approx(day_rr, abs=PCT_TOL)


def test_q12_includes_all_zero_order_assigned_users_in_lift_and_significance(
    answers: dict, processed_dfs: dict
) -> None:
    df = processed_dfs["delivered"]
    exp = processed_dfs["exp"]
    sl_night = df[df["is_since_launch"] & df["is_night"]]

    # Build full 42,000-user vector including zeros
    night_counts = sl_night.groupby("customer_id").size().rename("night_orders")
    merged = exp.merge(night_counts, on="customer_id", how="left")
    merged["night_orders"] = merged["night_orders"].fillna(0).astype(float)
    assert len(merged) == 42_000

    fd = merged.loc[merged["experiment_group"] == "free_delivery", "night_orders"].to_numpy()
    ct = merged.loc[merged["experiment_group"] == "control", "night_orders"].to_numpy()

    assert len(fd) == 21_098
    assert len(ct) == 20_902
    assert int((fd == 0).sum()) == 16_556
    assert int((ct == 0).sum()) == 16_476

    # SQL output checks
    q12_map = {r["experiment_group"]: r for r in answers["questions"]["q12"]["rows"]}
    assert q12_map["free_delivery"]["assigned_users"] == 21_098
    assert q12_map["control"]["assigned_users"] == 20_902
    assert q12_map["free_delivery"]["users_with_0_night_orders"] == 16_556
    assert q12_map["control"]["users_with_0_night_orders"] == 16_476
    assert q12_map["free_delivery"]["night_orders_per_assigned_user"] == pytest.approx(float(fd.mean()), abs=1e-4)
    assert q12_map["control"]["night_orders_per_assigned_user"] == pytest.approx(float(ct.mean()), abs=1e-4)
    expected_lift = 100.0 * (float(fd.mean()) / float(ct.mean()) - 1.0)
    assert q12_map["free_delivery"]["pct_lift"] == pytest.approx(expected_lift, abs=PCT_TOL)

    # Significance checks on all 42,000 users (including zeros)
    sig = answers["q12_significance"]
    t_res = stats.ttest_ind(fd, ct, equal_var=False)
    mw_res = stats.mannwhitneyu(fd, ct, alternative="two-sided")
    assert sig["n_free_delivery_assigned"] == 21_098
    assert sig["n_control_assigned"] == 20_902
    assert sig["zero_order_free_delivery"] == 16_556
    assert sig["zero_order_control"] == 16_476
    assert sig["welch_t_stat"] == pytest.approx(float(t_res.statistic), abs=1e-3)
    assert sig["welch_p_value"] == pytest.approx(float(t_res.pvalue), rel=1e-4)
    assert sig["mann_whitney_p_value"] == pytest.approx(float(mw_res.pvalue), rel=1e-4)

    # Incremental ITT night margin per assigned user (all 42,000 users, after & before store cost)
    sl_night_var = sl_night.assign(cm_var=sl_night["net_revenue"] - sl_night["rider_cost"] - sl_night["packaging_cost"])
    user_cm = sl_night_var.groupby("customer_id").agg(
        cm_after=("cm_headline", "sum"),
        cm_before=("cm_var", "sum"),
    )
    m_cm = exp.merge(user_cm, on="customer_id", how="left").fillna({"cm_after": 0.0, "cm_before": 0.0})
    econ = sig["experiment_economics_headline_opt_a"]
    for col, key in [
        ("cm_after", "incremental_cm_per_assigned_user_after_store"),
        ("cm_before", "incremental_cm_per_assigned_user_before_store"),
    ]:
        a = m_cm.loc[m_cm["experiment_group"] == "free_delivery", col].to_numpy(dtype=float)
        b = m_cm.loc[m_cm["experiment_group"] == "control", col].to_numpy(dtype=float)
        diff = float(a.mean() - b.mean())
        t_cm = stats.ttest_ind(a, b, equal_var=False)
        got = econ[key]
        assert got["diff"] == pytest.approx(diff, abs=MONEY_TOL)
        assert got["ci95"][0] < got["diff"] < got["ci95"][1]
        assert got["welch_p_value"] == pytest.approx(float(t_cm.pvalue), rel=1e-4)


def test_q10_q11_audit_fallback_and_arithmetic_invariants_without_raw(
    answers: dict, processed_dfs: dict
) -> None:
    """Verifies Q10 and Q11 work and reconcile arithmetically even when data/raw/ is absent."""
    assert AUDIT_JSON.exists(), "Missing outputs/cleaning_audit.json for Q10/Q11 audit verification."
    audit = json.loads(AUDIT_JSON.read_text(encoding="utf-8"))
    ia = audit["issues_audit"]

    # Audit trail arithmetic conservation against data/processed/orders_all_cleaned.parquet
    clean_count = len(processed_dfs["all_cleaned"])
    assert ia["raw_total_rows"] - ia["duplicates_removed_total"] - ia["unique_test_orders_removed"] == clean_count
    assert sum(int(r["removed_rows"]) for r in ia["duplicates_removed_breakdown"]) == ia["duplicates_removed_total"]
    assert ia["raw_utc_rows"] + ia["raw_ist_rows"] == ia["raw_total_rows"]
    assert ia["raw_utc_legacy_pos_mismatches"] == 0

    # Fallback SQL queries run cleanly without data/raw/ and match saved answers
    q10_fb = _run_sql("sql/questions/q10_duplicates_audit.sql")[0]
    q11_fb = _run_sql("sql/questions/q11_utc_rows_audit.sql")[0]
    assert q10_fb["duplicate_rows_removed_headline"] == 3_702
    assert q10_fb["alt_drop_test_first_non_test_dups"] == 3_685
    assert q10_fb["alt_delivered_non_test_only_dups"] == 3_461
    assert q11_fb["raw_utc_rows_by_z_suffix"] == q11_fb["raw_utc_rows_by_legacy_pos"] == 102_224
    assert q11_fb["signal_mismatches"] == 0

    assert answers["questions"]["q10"]["rows"][0]["duplicate_rows_removed_headline"] == q10_fb["duplicate_rows_removed_headline"]
    assert answers["questions"]["q11"]["rows"][0]["raw_utc_rows_by_z_suffix"] == q11_fb["raw_utc_rows_by_z_suffix"]


def test_all_processed_sql_files_execute_without_raw() -> None:
    """Re-execute Q1-Q9, Q12, and Q10/Q11 fallback queries directly against data/processed/."""
    sql_files = [
        "sql/questions/q01_delivered_orders.sql",
        "sql/questions/q02_net_gmv_by_city.sql",
        "sql/questions/q03_night_order_share.sql",
        "sql/questions/q04_aov_night_vs_day.sql",
        "sql/questions/q05_ontime_night_vs_day.sql",
        "sql/questions/q06_cm_per_order.sql",
        "sql/questions/q07_worst_city_night_cm.sql",
        "sql/questions/q08_night_repeat_rate.sql",
        "sql/questions/q09_refund_rate.sql",
        "sql/questions/q10_duplicates_audit.sql",
        "sql/questions/q11_utc_rows_audit.sql",
        "sql/questions/q12_experiment_lift.sql",
    ]
    for rel in sql_files:
        rows = _run_sql(rel)
        assert len(rows) >= 1, f"{rel} returned 0 rows"


# =============================================================================
# RAW-DEPENDENT TESTS (SKIP CLEANLY WHEN data/raw/ IS ABSENT)
# =============================================================================


@requires_raw
def test_verbatim_questions_match_raw_questions_md() -> None:
    qmd = (RAW_DIR / "questions.md").read_text(encoding="utf-8")
    found: dict[int, str] = {}
    for line in qmd.splitlines():
        m = re.match(r"^(\d+)\.\s+(.*)$", line.strip())
        if m:
            found[int(m.group(1))] = m.group(2).strip()
    assert set(found.keys()) == set(range(1, 13))
    for qnum in range(1, 13):
        assert VERBATIM_QUESTIONS[qnum] == found[qnum], (
            f"Q{qnum} wording mismatch:\n  code: {VERBATIM_QUESTIONS[qnum]}\n  file: {found[qnum]}"
        )


@requires_raw
def test_q10_q11_raw_sql_matches_audit_and_pandas(answers: dict) -> None:
    q10_raw = _run_sql("sql/questions/q10_duplicates_raw.sql")[0]
    q11_raw = _run_sql("sql/questions/q11_utc_rows_raw.sql")[0]
    q10_fb = _run_sql("sql/questions/q10_duplicates_audit.sql")[0]
    q11_fb = _run_sql("sql/questions/q11_utc_rows_audit.sql")[0]

    assert q10_raw == q10_fb
    assert q11_raw == q11_fb

    # Independent pandas recount on data/raw/orders.csv
    raw_df = pd.read_csv(RAW_DIR / "orders.csv", dtype=str, keep_default_na=False)
    is_test = raw_df["is_test"].str.strip().str.lower() == "true"
    assert int(raw_df["order_id"].duplicated().sum()) == q10_raw["duplicate_rows_removed_headline"] == 3_702
    assert int(raw_df.loc[~is_test, "order_id"].duplicated().sum()) == q10_raw["alt_drop_test_first_non_test_dups"] == 3_685
    assert (
        int(raw_df.loc[(~is_test) & (raw_df["status"] == "DELIVERED"), "order_id"].duplicated().sum())
        == q10_raw["alt_delivered_non_test_only_dups"]
        == 3_461
    )
    assert int(raw_df["created_at"].str.endswith("Z").sum()) == q11_raw["raw_utc_rows_by_z_suffix"] == 102_224
    assert int((raw_df["source_system"] == "legacy_pos").sum()) == q11_raw["raw_utc_rows_by_legacy_pos"] == 102_224
    assert answers["questions"]["q10"]["rows"][0] == q10_raw
    assert answers["questions"]["q11"]["rows"][0] == q11_raw
