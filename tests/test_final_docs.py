"""Phase 7 verification tests: CFO 1-page memo, full technical report,
PDF page counts, README dashboard link, and reconciliation of <₹300 by arm
and post-fee city density against data/processed/.

Strictly processed-only: all tests pass without data/raw/.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from src.render_final_docs import (
    CFO_MD,
    CFO_PDF,
    DASHBOARD_URL,
    REPORT_MD,
    REPORT_PDF,
    count_pdf_pages,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
OUT_DIR = REPO_ROOT / "outputs"
README_MD = REPO_ROOT / "README.md"
UE_JSON = OUT_DIR / "unit_economics_summary.json"
MONEY_TOL = 0.01


def test_pdf_files_exist_valid_and_cfo_memo_is_strictly_one_page() -> None:
    for p in (CFO_MD, CFO_PDF, REPORT_MD, REPORT_PDF):
        assert p.exists() and p.stat().st_size > 0, f"Missing or empty deliverable: {p}"

    for pdf in (CFO_PDF, REPORT_PDF):
        raw = pdf.read_bytes()
        assert raw.startswith(b"%PDF-"), f"Invalid PDF header in {pdf}"
        assert b"%%EOF" in raw[-1024:], f"Missing EOF marker in {pdf}"

    assert count_pdf_pages(CFO_PDF) == 1, f"CFO memo must be strictly 1 page, got {count_pdf_pages(CFO_PDF)}"
    assert count_pdf_pages(REPORT_PDF) >= 8, f"Full report unexpectedly short: {count_pdf_pages(REPORT_PDF)} pages"


def test_lt300_by_arm_and_mumbai_post_fee_density_reconcile_with_processed() -> None:
    """Independently verify <₹300 by arm and Mumbai/Bengaluru post-fee expected density."""
    ue = json.loads(UE_JSON.read_text(encoding="utf-8"))
    cs = json.loads((PROCESSED_DIR / "cost_sheet.json").read_text(encoding="utf-8"))
    sn_rate = float(cs["night_store_cost_per_store_per_night_inr"])

    orders = pd.read_parquet(PROCESSED_DIR / "orders_delivered.parquet")
    exp = pd.read_parquet(PROCESSED_DIR / "experiment_assignment.parquet")
    cust = pd.read_parquet(PROCESSED_DIR / "customers.parquet")
    sn = pd.read_parquet(PROCESSED_DIR / "store_nights.parquet")

    night = orders[(orders["is_since_launch"]) & (orders["is_night"])].copy()
    night["pre_a"] = night["cm_headline"] + night["night_store_cost_allocated"]
    night["pre_b"] = night["cm_sens_b"] + night["night_store_cost_allocated"]
    night["pre_c"] = night["cm_sens_c"] + night["night_store_cost_allocated"]

    # 1. <₹300 by arm: control (₹25 fee) is positive before store cost across A, B, C; free_delivery is negative
    lt300_map = {r["experiment_group"]: r for r in ue["lt300_by_arm"]}
    for arm in ("control", "free_delivery"):
        sub = night[(night["gmv"] < 300.0) & (night["experiment_group"] == arm)]
        assert lt300_map[arm]["night_orders"] == len(sub)
        assert lt300_map[arm]["cm_before_store_a"] == pytest.approx(float(sub["pre_a"].mean()), abs=MONEY_TOL)
        assert lt300_map[arm]["cm_before_store_b"] == pytest.approx(float(sub["pre_b"].mean()), abs=MONEY_TOL)
        assert lt300_map[arm]["cm_before_store_c"] == pytest.approx(float(sub["pre_c"].mean()), abs=MONEY_TOL)

    assert lt300_map["control"]["cm_before_store_a"] > 0
    assert lt300_map["control"]["cm_before_store_b"] > 0
    assert lt300_map["control"]["cm_before_store_c"] > 0
    assert lt300_map["free_delivery"]["cm_before_store_a"] < 0

    # 2. Post-fee city density vs own control break-even (specifically check Mumbai & Bengaluru)
    pf_map = {r["city"]: r for r in ue["post_fee_city_density_vs_breakeven"]}
    u_city = exp.merge(cust[["customer_id", "city"]], on="customer_id", how="inner")
    for city in ("Bengaluru", "Mumbai", "Hyderabad", "Gurugram"):
        tot_u = len(u_city[u_city["city"] == city])
        ct_u = len(u_city[(u_city["city"] == city) & (u_city["experiment_group"] == "control")])
        sn_c = len(sn[sn["city"] == city])
        sub_ct = night[(night["city"] == city) & (night["experiment_group"] == "control")]
        exp_dens = (len(sub_ct) * (tot_u / ct_u)) / sn_c
        be_a = sn_rate / float(sub_ct["pre_a"].mean())
        assert pf_map[city]["expected_density_s7_8w"] == pytest.approx(exp_dens, abs=0.02)
        assert pf_map[city]["breakeven_ctrl_opt_a"] == pytest.approx(be_a, abs=0.02)

    # Mumbai expected 8w post-fee density is slightly below its own Option A break-even; Bengaluru is above
    assert pf_map["Mumbai"]["expected_density_s7_8w"] < pf_map["Mumbai"]["breakeven_ctrl_opt_a"]
    assert pf_map["Bengaluru"]["expected_density_s7_8w"] > pf_map["Bengaluru"]["breakeven_ctrl_opt_a"]


def test_required_links_caveats_and_ai_judgment_disclosures() -> None:
    readme = README_MD.read_text(encoding="utf-8")
    cfo = CFO_MD.read_text(encoding="utf-8")
    rep = REPORT_MD.read_text(encoding="utf-8")

    # Dashboard link in README, report, and memo
    assert DASHBOARD_URL in readme
    assert DASHBOARD_URL in rep
    assert DASHBOARD_URL in cfo

    # CFO memo required elements
    cfo_l = cfo.lower()
    assert "ending free delivery alone still loses money" in cfo_l
    assert "sensitive to assumptions" in cfo_l
    assert "thin under option c" in cfo_l
    assert "negative under option b" in cfo_l
    assert "two separate untested assumptions" in cfo_l
    assert "0%` demand recapture" in cfo and "0%` daytime spillover" in cfo
    assert "non-randomised comparison against bengaluru and mumbai" in cfo_l
    assert "operational judgment, not a statistical power calculation" in cfo_l
    assert "do **not** add a `<₹300` basket floor" in cfo_l
    assert "36.70" in cfo and "37.14" in cfo  # Mumbai post-fee density vs own break-even

    # Full report required sections, SQL coverage, and honest AI Judgment
    rep_l = rep.lower()
    for heading in (
        "## 1. Executive Summary",
        "## 2. Data Quality Audit",
        "## 3. Unit Economics, Break-Even & Precomputed Scenarios",
        "## 4. All 12 Business Questions",
        "## 5. Free-Delivery Experiment Readout",
        "## 6. Limitations & Ways This Result Could Be Wrong",
        "## 7. AI Judgment",
    ):
        assert heading in rep, f"Missing report section: {heading}"

    # Verify all 12 SQL files are embedded
    for q_num in range(1, 13):
        assert f"#### Q{q_num}." in rep
        assert f"sql/questions/q{q_num:02d}_" in rep

    # Verify AI judgment includes -₹19.17 error, <₹300 catch, and strictly the user's 5 personal checks
    assert "-₹19.17" in rep and "-₹12.48" in rep
    assert "q8 night repeat rate" in rep_l
    assert "q12 night orders per assigned user" in rep_l
    assert "margin per user by experiment group" in rep_l
    assert "weekly lift" in rep_l
    assert "store-night fixed cost total" in rep_l
    assert "not distinguishable from zero" in rep_l
    assert "no conversion effect was detected" in rep_l
    assert "applies to the cuped-adjusted estimate only" in rep_l
