"""Verification suite for Phase 4 unit economics, break-even, and closure scenarios.

Runs 100% strictly from data/processed/ and Phase 4 outputs (zero data/raw/ dependency).
Verifies:
- Reuse of Phase 2 margin columns (cm_before_store == cm_headline + night_store_cost_allocated) within ₹0.01.
- Exact reconciliation of Night/Day waterfall, Hour Band x City, City, Store, Night Hour,
  and Weekly totals against Phase 2 Parquet & Phase 3 Q6/Q7 within ₹0.01.
- Break-even math verified independently in pandas, AND explicit unit tests that
  margin before store cost <= 0 returns "not achievable" (both synthetic & <₹300 basket).
- Counterfactual scenario P&L arithmetic conservation under Options A, B, and C.
- Required charts, CSVs, conclusion-first doc structure, and explicit ASSUMPTION /
  "ignores lost demand" labels present.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from src.analyze_unit_economics import compute_breakeven_orders

REPO_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
OUT_DIR = REPO_ROOT / "outputs"
UE_JSON = OUT_DIR / "unit_economics_summary.json"
Q_JSON = OUT_DIR / "answers_12_questions.json"
UE_MD = REPO_ROOT / "docs" / "unit_economics.md"

MONEY_TOL = 0.01


@pytest.fixture(scope="module")
def ue() -> dict:
    assert UE_JSON.exists(), f"Missing {UE_JSON}; run src/analyze_unit_economics.py first."
    return json.loads(UE_JSON.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def sl_df() -> pd.DataFrame:
    df = pd.read_parquet(PROCESSED_DIR / "orders_delivered.parquet")
    return df[df["is_since_launch"]].copy()


@pytest.fixture(scope="module")
def cost_sheet() -> dict:
    return json.loads((PROCESSED_DIR / "cost_sheet.json").read_text(encoding="utf-8"))


def test_phase2_margin_column_reuse_identity(sl_df: pd.DataFrame) -> None:
    """Verify margin before store cost derived from Phase 2 columns equals net_revenue - rider - packaging."""
    cm_before_a_from_p2 = sl_df["cm_headline"] + sl_df["night_store_cost_allocated"]
    cm_before_a_direct = sl_df["net_revenue"] - sl_df["rider_cost"] - sl_df["packaging_cost"]
    assert float((cm_before_a_from_p2 - cm_before_a_direct).abs().max()) <= 1e-6
    assert float(cm_before_a_from_p2.sum()) == pytest.approx(float(cm_before_a_direct.sum()), abs=MONEY_TOL)

    cm_before_b_from_p2 = sl_df["cm_sens_b"] + sl_df["night_store_cost_allocated"]
    assert float(cm_before_b_from_p2.sum()) == pytest.approx(
        float(cm_before_a_direct.sum() - sl_df["refund_gmv_abs"].sum()), abs=MONEY_TOL
    )


def test_reconciliation_with_phase3_q6_q7_and_across_all_cuts(ue: dict, sl_df: pd.DataFrame) -> None:
    q_data = json.loads(Q_JSON.read_text(encoding="utf-8"))
    q6_night = next(r for r in q_data["questions"]["q06"]["rows"] if r["daypart"] == "Night")
    q6_day = next(r for r in q_data["questions"]["q06"]["rows"] if r["daypart"] == "Day")

    wf_night = next(r for r in ue["waterfall_night_day"] if r["daypart"] == "Night")
    wf_day = next(r for r in ue["waterfall_night_day"] if r["daypart"] == "Day")

    # Waterfall matches Phase 3 Q6 within ₹0.01
    assert wf_night["total_cm_after_store_a"] == pytest.approx(q6_night["total_cm_headline_opt_a"], abs=MONEY_TOL)
    assert wf_night["total_cm_after_store_b"] == pytest.approx(q6_night["total_cm_sens_b"], abs=MONEY_TOL)
    assert wf_night["total_cm_after_store_c"] == pytest.approx(q6_night["total_cm_sens_c"], abs=MONEY_TOL)
    assert wf_day["total_cm_after_store_a"] == pytest.approx(q6_day["total_cm_headline_opt_a"], abs=MONEY_TOL)

    # Waterfall arithmetic: pre-store - store_cost == after-store
    assert wf_night["total_cm_before_store_a"] - wf_night["total_night_store_cost"] == pytest.approx(
        wf_night["total_cm_after_store_a"], abs=MONEY_TOL
    )

    # Sum across Cities, Stores (16), Night Hours (4), Weeks (8), DoW (7), CityxExp (8), GMV buckets (5), Promo (2)
    night_tot_a = wf_night["total_cm_after_store_a"]
    night_ord = wf_night["orders"]
    for label, rows, ord_col, cm_col in [
        ("by_city_night", ue["by_city_night"], "night_orders", "total_cm_after_store_a"),
        ("by_store_night", ue["by_store_night"], "night_orders", "total_cm_after_store_a"),
        ("by_night_hour", ue["by_night_hour"], "night_orders", "total_cm_after_store_a"),
        ("by_week_night", ue["by_week_night"], "night_orders", "total_cm_after_store_a"),
        ("by_dow_night", ue["by_dow_night"], "night_orders", "total_cm_after_store_a"),
        ("by_city_experiment", ue["by_city_experiment"], "night_orders", "total_cm_after_store_a"),
        ("by_gmv_bucket_night", ue["by_gmv_bucket_night"], "night_orders", "total_cm_after_store_a"),
        ("by_promo_night", ue["by_promo_night"], "night_orders", "total_cm_after_store_a"),
    ]:
        assert sum(r[ord_col] for r in rows) == night_ord, f"Order sum mismatch in {label}"
        assert sum(r[cm_col] for r in rows) == pytest.approx(night_tot_a, abs=0.10), f"CM sum mismatch in {label}"

    # Verify Q7 city CM per order matches Phase 4 by_city_night within ₹0.01
    q7_map = {r["city"]: r for r in q_data["questions"]["q07"]["rows"]}
    for r in ue["by_city_night"]:
        c = r["city"]
        assert r["cm_after_store_a"] == pytest.approx(q7_map[c]["cm_per_order_headline_opt_a"], abs=MONEY_TOL)
        assert r["cm_after_store_b"] == pytest.approx(q7_map[c]["cm_per_order_sens_b"], abs=MONEY_TOL)
        assert r["cm_after_store_c"] == pytest.approx(q7_map[c]["cm_per_order_sens_c"], abs=MONEY_TOL)


def test_hour_band_by_city_completeness_and_yes_no_verdict(ue: dict, sl_df: pd.DataFrame) -> None:
    hb = ue["hour_band_by_city"]
    bands = {r["hour_band"] for r in hb}
    assert bands == {"00-04", "04-08", "08-12", "12-16", "16-20", "20-24"}
    assert len(hb) == 6 * 5  # 6 bands x (4 cities + ALL)

    # All-city rows sum to exact since-launch delivered orders & total CM
    all_rows = [r for r in hb if r["city"] == "ALL"]
    assert sum(r["orders"] for r in all_rows) == len(sl_df) == 173_726
    assert sum(r["total_cm_after_store_a"] for r in all_rows) == pytest.approx(
        float(sl_df["cm_headline"].sum()), abs=0.10
    )

    # Clear Yes/No check: 00-04 is "No" everywhere; all daytime bands are "Yes" everywhere
    for r in hb:
        if r["hour_band"] == "00-04":
            assert r["is_margin_positive_opt_a"] == "No"
            assert r["is_margin_positive_opt_b"] == "No"
            assert r["is_margin_positive_opt_c"] == "No"
        else:
            assert r["is_margin_positive_opt_a"] == "Yes"
            assert r["is_margin_positive_opt_b"] == "Yes"
            assert r["is_margin_positive_opt_c"] == "Yes"

    assert ue["night_margin_verdict"]["night_margin_positive_after_store_opt_a"] == "No"
    assert ue["night_margin_verdict"]["night_margin_positive_before_store_opt_a"] == "Yes"


def test_breakeven_math_and_not_achievable_rule(ue: dict, sl_df: pd.DataFrame, cost_sheet: dict) -> None:
    sn_rate = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    # Unit tests for zero and negative margin before store cost -> "not achievable"
    for bad_cm in (0.0, -0.01, -2.60, -50.0):
        res = compute_breakeven_orders(sn_rate, bad_cm)
        assert res["achievable"] is False
        assert res["breakeven_orders"] is None
        assert res["display"] == "not achievable"

    # Real data check: <₹300 night basket bucket has negative pre-store CM and reports "not achievable"
    lt300 = next(r for r in ue["by_gmv_bucket_night"] if r["gmv_bucket"] == "<300")
    assert lt300["cm_before_store_a"] < 0
    assert lt300["breakeven_orders_opt_a"] == "not achievable"
    assert lt300["breakeven_orders_opt_b"] == "not achievable"

    # Independent pandas recomputation of blended city break-even orders/store-night
    sl_night = sl_df[sl_df["is_night"]].copy()
    sl_night["cm_before_a"] = sl_night["cm_headline"] + sl_night["night_store_cost_allocated"]
    sl_night["cm_before_b"] = sl_night["cm_sens_b"] + sl_night["night_store_cost_allocated"]
    sl_night["cm_before_c"] = sl_night["cm_sens_c"] + sl_night["night_store_cost_allocated"]

    for r in ue["breakeven_by_city"]:
        if r["fee_regime"] != "blended":
            continue
        sub = sl_night if r["city"] == "ALL" else sl_night[sl_night["city"] == r["city"]]
        exp_a = sn_rate / float(sub["cm_before_a"].mean())
        exp_b = sn_rate / float(sub["cm_before_b"].mean())
        exp_c = sn_rate / float(sub["cm_before_c"].mean())
        assert r["breakeven_orders_opt_a_num"] == pytest.approx(exp_a, abs=0.02)
        assert r["breakeven_orders_opt_b_num"] == pytest.approx(exp_b, abs=0.02)
        assert r["breakeven_orders_opt_c_num"] == pytest.approx(exp_c, abs=0.02)


def test_scenario_conservation_and_fixed_vs_prorata_hours(ue: dict) -> None:
    sc = {s["scenario_code"]: s for s in ue["scenarios"]}
    by_city = {r["city"]: r for r in ue["by_city_night"]}
    hr3 = next(r for r in ue["by_night_hour"] if r["hour_ist"] == 3)

    # S3 (Close HYD + GGN) must equal Bengaluru + Mumbai exactly
    bm_orders = by_city["Bengaluru"]["night_orders"] + by_city["Mumbai"]["night_orders"]
    bm_cm_a = by_city["Bengaluru"]["total_cm_after_store_a"] + by_city["Mumbai"]["total_cm_after_store_a"]
    assert sc["S3"]["retained_orders"] == bm_orders
    assert sc["S3"]["cm_after_store_a_total"] == pytest.approx(bm_cm_a, abs=MONEY_TOL)

    # S5a (Close hour 03 with fixed ₹2,300 shift cost) MUST worsen P&L by exactly -total_cm_before_store_a of hour 3
    assert sc["S5a"]["cm_after_store_a_delta"] == pytest.approx(-hr3["total_cm_before_store_a"], abs=MONEY_TOL)
    assert sc["S5a"]["cm_after_store_a_delta"] < 0

    # S5b (Pro-rata hourly assumption) differs from S5a by exactly 25% of total store cost (₹515,200)
    assert sc["S5b"]["cm_after_store_a_total"] - sc["S5a"]["cm_after_store_a_total"] == pytest.approx(
        0.25 * sc["S0"]["store_cost_inr"], abs=MONEY_TOL
    )

    # S8 (Combined RCT ₹25 fee + Close HYD/GGN) is positive ONLY under Option A and Option C, negative under Option B
    assert sc["S8"]["cm_after_store_a_total"] > 0
    assert sc["S8"]["cm_after_store_c_total"] > 0
    assert sc["S8"]["cm_after_store_b_total"] < 0
    # 0% demand recapture in S3 and S8 must be explicitly labeled as an ASSUMPTION, not observed
    assert "ASSUMPTION" in sc["S3"]["evidence_type"]
    assert "ASSUMPTION" in sc["S8"]["evidence_type"]
    assert "Observed" not in sc["S3"]["evidence_type"]
    assert "Observed" not in sc["S8"]["evidence_type"]


def test_required_outputs_and_assumption_disclosures_exist() -> None:
    required_files = [
        UE_JSON,
        UE_MD,
        OUT_DIR / "waterfall_night_vs_day.html",
        OUT_DIR / "waterfall_night_vs_day.svg",
        OUT_DIR / "ue_waterfall_night_day.csv",
        OUT_DIR / "ue_by_hour_band_city.csv",
        OUT_DIR / "ue_by_city.csv",
        OUT_DIR / "ue_by_store.csv",
        OUT_DIR / "ue_by_hour.csv",
        OUT_DIR / "ue_breakeven_by_city.csv",
        OUT_DIR / "ue_scenarios.csv",
    ]
    for p in required_files:
        assert p.exists() and p.stat().st_size > 0, f"Missing or empty Phase 4 output: {p}"

    md_text = UE_MD.read_text(encoding="utf-8")
    # Conclusion & 3 Key Findings must appear before Detailed Counterfactual Scenarios
    assert md_text.index("## 1. Executive Conclusion & 3 Key Findings") < md_text.index("## 6. Detailed Counterfactual Scenarios")
    # Explicit assumption, ignores-lost-demand, -₹12.48 headline policy effect, allocation-dependent -₹19.17, & post-hoc S8 disclosures
    low = md_text.lower()
    assert "ignores lost demand" in low
    assert "assumption" in low
    assert "not achievable" in low
    assert "-₹12.48" in md_text
    assert "allocation-dependent" in low
    assert "post-hoc" in low

    # Also verify Phase 3 doc leads with -₹12.48 policy effect and marks -₹19.17 as allocation-dependent
    p3_md = (REPO_ROOT / "docs" / "answers_12_questions.md").read_text(encoding="utf-8")
    assert "-₹12.48" in p3_md
    assert "allocation-dependent" in p3_md.lower()
