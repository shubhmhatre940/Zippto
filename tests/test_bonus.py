"""Phase 8 (Bonus) verification tests:
- Independent DuckDB reconciliation of observational DiD and causal RCT day orders (42,000 users).
- Daily night series conservation against store_nights.parquet (29,343 orders).
- Holdout isolation, exact seasonal-naive weekday repetition, interval validity, and 28-day-average
  simulated-path interval check (not averaging daily bounds).
- Fee-restored scenario (W15-16 main, 8-week sensitivity) & break-even reconciliation with Phase 4/5 JSONs.
- Report Bonus section labels, 6-tab Streamlit AppTest smoke test, and preservation of user memo/AI judgment.

Strictly processed-only: all tests pass from data/processed/ alone (zero data/raw dependency).
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.analyze_bonus import (
    CITY_ORDER,
    HOLDOUT_DAYS,
    HORIZON_DAYS,
    MODEL_ETS,
    MODEL_SNAIVE,
    SEASON,
    compute_mape_pct,
    snaive_fit_simulate,
)
from src.render_final_docs import CFO_PDF, REPORT_MD, REPORT_PDF, count_pdf_pages

REPO_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
OUT_DIR = REPO_ROOT / "outputs"
DOCS_DIR = REPO_ROOT / "docs"
APP_FILE = REPO_ROOT / "app" / "streamlit_app.py"


def _load_bonus() -> dict:
    return json.loads((OUT_DIR / "bonus_summary.json").read_text(encoding="utf-8"))


def test_day_orders_observational_did_and_causal_rct_match_independent_duckdb() -> None:
    """Recompute DiD and RCT day-orders difference directly from data/processed/ via DuckDB."""
    bonus = _load_bonus()
    obs = bonus["day_orders"]["observational"]
    cau = bonus["day_orders"]["causal"]
    exp_json = json.loads((OUT_DIR / "experiment_deep_dive.json").read_text(encoding="utf-8"))

    con = duckdb.connect()
    try:
        df = con.execute(
            f"""
            WITH c AS (
                SELECT c.customer_id, e.experiment_group
                FROM read_parquet('{(PROCESSED_DIR / "customers.parquet").as_posix()}') c
                JOIN read_parquet('{(PROCESSED_DIR / "experiment_assignment.parquet").as_posix()}') e
                  USING (customer_id)
            ),
            o AS (
                SELECT
                    customer_id,
                    COUNT(*) FILTER (WHERE NOT is_night AND NOT is_since_launch) AS d_pre,
                    COUNT(*) FILTER (WHERE NOT is_night AND is_since_launch)     AS d_post,
                    COUNT(*) FILTER (WHERE is_night AND is_since_launch)         AS n_post
                FROM read_parquet('{(PROCESSED_DIR / "orders_delivered.parquet").as_posix()}')
                GROUP BY customer_id
            )
            SELECT
                c.customer_id,
                c.experiment_group,
                COALESCE(o.d_pre, 0)  AS d_pre,
                COALESCE(o.d_post, 0) AS d_post,
                (COALESCE(o.n_post, 0) >= 1) AS is_night_user
            FROM c LEFT JOIN o USING (customer_id)
            """
        ).df()
    finally:
        con.close()

    # All 42,000 assigned users included (including zero-order users)
    assert len(df) == 42_000
    assert cau["n_free_delivery"] + cau["n_control"] == 42_000
    assert obs["groups"][0]["n_users"] + obs["groups"][1]["n_users"] == 42_000
    assert obs["groups"][0]["n_users"] == 8_968

    # Observational DiD (per user per week)
    night_chg = ((df.loc[df["is_night_user"], "d_post"] - df.loc[df["is_night_user"], "d_pre"]) / 8.0).mean()
    non_chg = ((df.loc[~df["is_night_user"], "d_post"] - df.loc[~df["is_night_user"], "d_pre"]) / 8.0).mean()
    assert obs["did_diff_per_week"] == pytest.approx(float(night_chg - non_chg), abs=1e-9)
    assert obs["did_ci_low"] < obs["did_diff_per_week"] < obs["did_ci_high"]

    # Causal RCT day orders per assigned user (W9-16)
    mean_t = float(df.loc[df["experiment_group"] == "free_delivery", "d_post"].mean())
    mean_c = float(df.loc[df["experiment_group"] == "control", "d_post"].mean())
    assert cau["mean_free_delivery"] == pytest.approx(mean_t, abs=1e-9)
    assert cau["mean_control"] == pytest.approx(mean_c, abs=1e-9)
    assert cau["diff"] == pytest.approx(mean_t - mean_c, abs=1e-9)
    assert cau["ci_low"] < cau["diff"] < cau["ci_high"]

    # Cross-check with Phase 5 cannibalisation day_orders row
    p5_day = next(r for r in exp_json["cannibalisation_24h"]["rows"] if r["column"] == "day_orders")
    assert cau["diff"] == pytest.approx(p5_day["diff"], abs=1e-9)
    assert cau["phase5_crosscheck_matches"] is True


def test_daily_night_series_conserves_store_nights_and_holdout_is_clean() -> None:
    """Verify daily series sums to 29,343 store-night orders, seasonal naive is exact, and holdout is untouched."""
    bonus = _load_bonus()
    fc = bonus["forecast"]
    daily = pd.read_csv(OUT_DIR / "bonus_daily_forecast.csv")

    con = duckdb.connect()
    try:
        sn_tot = con.execute(
            f"SELECT SUM(delivered_night_orders) FROM read_parquet('{(PROCESSED_DIR / 'store_nights.parquet').as_posix()}')"
        ).fetchone()[0]
    finally:
        con.close()

    actuals = daily[daily["kind"] == "actual"]
    assert len(actuals) == 56 * len(CITY_ORDER)
    assert float(actuals["night_orders"].sum()) == pytest.approx(float(sn_tot), abs=1e-6)
    assert fc["series"]["total_night_orders"] == pytest.approx(29_343.0, abs=1e-6)
    assert fc["series"]["store_night_orders_total"] == pytest.approx(29_343.0, abs=1e-6)

    # Verify seasonal naive holdout forecast depends ONLY on training data (last 7 days of train repeated)
    for city in CITY_ORDER:
        y_all = actuals[actuals["city"] == city].sort_values("date")["night_orders"].to_numpy(dtype=float)
        y_train = y_all[:-HOLDOUT_DAYS]
        expected_ho = np.array([y_train[-SEASON + (i % SEASON)] for i in range(HOLDOUT_DAYS)], dtype=float)
        got_ho = (
            daily[(daily["city"] == city) & (daily["kind"] == "holdout_forecast") & (daily["model"] == MODEL_SNAIVE)]
            .sort_values("date")["point"]
            .to_numpy(dtype=float)
        )
        np.testing.assert_allclose(got_ho, expected_ho, atol=1e-9)

        # Direct function check: mutating anything after train cannot affect snaive_fit_simulate(y_train)
        pt_check, _, _ = snaive_fit_simulate(y_train, HOLDOUT_DAYS, np.random.default_rng(1))
        np.testing.assert_allclose(pt_check, expected_ho, atol=1e-9)


def test_mape_guarded_against_zero_order_days() -> None:
    """Zero-actual holdout days must never produce nan/inf MAPE."""
    # Partial zeros: ignores zero-actual entries and computes exact MAPE over non-zero days
    actual = np.array([0.0, 100.0, 0.0, 50.0])
    pred = np.array([10.0, 110.0, 5.0, 40.0])
    got = compute_mape_pct(actual, pred)
    # Non-zero days: |100-110|/100 = 10%, |50-40|/50 = 20% -> mean = 15%
    assert got == pytest.approx(15.0, abs=1e-9)

    # All zeros: returns None rather than nan/inf
    assert compute_mape_pct(np.zeros(5), np.ones(5)) is None

    # End-to-end seasonal naive simulation with zero-order days stays finite and non-negative
    y_train = np.array([10.0, 0.0, 12.0, 8.0, 0.0, 20.0, 15.0] * 6)
    pt, sims, _ = snaive_fit_simulate(y_train, HOLDOUT_DAYS, np.random.default_rng(7))
    assert np.isfinite(pt).all() and (pt >= 0).all()
    assert np.isfinite(sims).all() and (sims >= 0).all()


def test_forecast_horizon_intervals_fee_factors_and_breakeven_reconcile() -> None:
    """Verify 28d x 4 cities, valid intervals, simulated-path 28d-avg intervals, fee factors, and break-even."""
    bonus = _load_bonus()
    fc = bonus["forecast"]
    daily = pd.read_csv(OUT_DIR / "bonus_daily_forecast.csv")
    ue = json.loads((OUT_DIR / "unit_economics_summary.json").read_text(encoding="utf-8"))
    exp_json = json.loads((OUT_DIR / "experiment_deep_dive.json").read_text(encoding="utf-8"))

    chosen = fc["holdout"]["chosen_model"]
    assert chosen in (MODEL_SNAIVE, MODEL_ETS)

    # 28 forecast days for each of the 4 cities per model; every daily interval contains its point forecast
    for model in (MODEL_SNAIVE, MODEL_ETS):
        sub = daily[(daily["kind"] == "forecast") & (daily["model"] == model)]
        assert len(sub) == HORIZON_DAYS * len(CITY_ORDER)
        assert (sub["p10"] <= sub["point"] + 1e-9).all()
        assert (sub["point"] <= sub["p90"] + 1e-9).all()
        assert (sub["p2_5"] <= sub["p10"] + 1e-9).all()
        assert (sub["p90"] <= sub["p97_5"] + 1e-9).all()

    # 28-day average interval comes from simulated paths (strictly narrower than averaging daily bounds)
    be_map = {(r["city"], r["fee_regime"]): r for r in ue["breakeven_by_city"]}
    pf_map = {r["city"]: r for r in ue["post_fee_city_density_vs_breakeven"]}

    # Main fee-restored scenario is W15-16; sensitivity is 8-week average; Phase 5 drop rates match
    fee = fc["fee_restored_scenario"]
    s7_p5 = exp_json["novelty"]["s7_w15_16_sensitivity"]
    assert "15-16" in fee["main"]["basis"]
    assert "8-week" in fee["sensitivity"]["basis"]
    assert fee["main"]["phase5_fd_order_drop_pct"] == pytest.approx(s7_p5["s7_w15_16_2w_observed"]["fd_order_drop_pct"], abs=1e-9)
    assert fee["sensitivity"]["phase5_fd_order_drop_pct"] == pytest.approx(s7_p5["s7_8w_avg"]["fd_order_drop_pct"], abs=1e-9)

    for r in fc["city_forecast"]:
        city = r["city"]
        assert r["fc_per_sn_p10"] <= r["fc_per_sn"] <= r["fc_per_sn_p90"]
        assert r["fee_main_w15_16_per_sn_p10"] <= r["fee_main_w15_16_per_sn"] <= r["fee_main_w15_16_per_sn_p90"]
        assert r["fee_sens_8w_per_sn_p10"] <= r["fee_sens_8w_per_sn"] <= r["fee_sens_8w_per_sn_p90"]

        # Confirm 28-day average interval is NOT just the average of daily p10/p90 bounds
        sub_c = daily[(daily["kind"] == "forecast") & (daily["model"] == chosen) & (daily["city"] == city)]
        naive_avg_width = float(sub_c["p90"].mean() - sub_c["p10"].mean())
        path_avg_width = float(r["fc_avg_daily_orders_p90"] - r["fc_avg_daily_orders_p10"])
        assert path_avg_width < naive_avg_width

        # Fee-removal factor applies ONLY to the free_delivery share (control share stays x 1.0)
        p_fd = r["forecast_fd_share"]
        p_ct = r["forecast_ctrl_share"]
        assert p_fd + p_ct == pytest.approx(1.0, abs=1e-9)
        for tag in ("fee_main_w15_16", "fee_sens_8w"):
            expected_eff = p_ct * 1.0 + p_fd * r[f"{tag}_fd_factor"]
            assert r[f"{tag}_effective_total_factor"] == pytest.approx(expected_eff, abs=1e-9)
            assert r[f"{tag}_per_sn"] == pytest.approx(r["fc_per_sn"] * expected_eff, abs=1e-6)

        # Bengaluru W15-16 factor > 1.0 must be explicitly flagged as noise
        if city == "Bengaluru":
            assert r["fee_main_w15_16_fd_factor"] > 1.0
            assert r["fee_main_w15_16_is_noise_above_one"] is True
        else:
            assert r["fee_main_w15_16_fd_factor"] < 1.0
            assert r["fee_main_w15_16_is_noise_above_one"] is False

        # Reference-window expected densities still reconcile with Phase 7 unit_economics_summary.json
        assert fee["main"]["factors"][city]["expected_density"] == pytest.approx(pf_map[city]["expected_density_w15_16"], abs=0.01)
        assert fee["sensitivity"]["factors"][city]["expected_density"] == pytest.approx(pf_map[city]["expected_density_s7_8w"], abs=0.01)

        # Break-even values reconcile with unit_economics_summary.json across Options A, B, C
        for opt in ("a", "b", "c"):
            assert r[f"be_blended_opt_{opt}"] == pytest.approx(be_map[(city, "blended")][f"breakeven_orders_opt_{opt}_num"], abs=1e-6)
            assert r[f"be_control_opt_{opt}"] == pytest.approx(be_map[(city, "control")][f"breakeven_orders_opt_{opt}_num"], abs=1e-6)


def test_report_bonus_section_dashboard_six_tabs_and_personal_docs_preserved() -> None:
    """Verify report Bonus section labels, PDF validity, 6-tab AppTest, and untouched personal docs."""
    rep = REPORT_MD.read_text(encoding="utf-8")
    for phrase in (
        "## 8. Bonus:",
        "Observational (night users chose themselves; not causal)",
        "measures the ₹0 vs ₹25 fee offer, not the effect of launching night delivery",
        "8 weeks is short history",
        "already past",
        "NOT checked against actuals",
        "ASSUMPTION",
        "W15–16 basis (main",
        "8-week basis (sensitivity)",
        "no significant difference detected at baseline",
        "self-selection",
        "only to the `free_delivery` share",
        "8-week control margin",
        "Noise (> 1.0)",
    ):
        assert phrase in rep, f"Missing required Phase 8 phrase in docs/report.md: {phrase}"

    assert "same shape in every city" not in rep
    assert "same shape in every city" not in (OUT_DIR / "bonus_summary.json").read_text(encoding="utf-8")
    assert "already ordered more in the day before launch" not in (OUT_DIR / "bonus_summary.json").read_text(encoding="utf-8")

    assert REPORT_PDF.exists() and REPORT_PDF.read_bytes().startswith(b"%PDF-")
    assert count_pdf_pages(CFO_PDF) == 1

    # Personal memo & AI judgment must exist and contain no Bonus edits
    for fname in ("my_memo.md", "my_ai_judgment.md"):
        p = DOCS_DIR / fname
        assert p.exists()
        txt = p.read_text(encoding="utf-8")
        assert "Bonus" not in txt and "Seasonal naive" not in txt

    # Dashboard renders all 6 tabs cleanly with zero exceptions
    at = AppTest.from_file(str(APP_FILE), default_timeout=45)
    at.run()
    assert not at.exception, f"Dashboard raised exception: {at.exception}"
    tab_labels = [t.label for t in at.tabs]
    assert len(tab_labels) == 6
    assert any("6. Bonus" in lbl for lbl in tab_labels)
