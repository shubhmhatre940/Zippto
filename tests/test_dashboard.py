"""Phase 6 verification tests: Streamlit dashboard data layer, filtered KPI
reconciliation against independent DuckDB queries, drill-down conservation,
empty-selection handling, and headless Streamlit AppTest smoke checks.

Strictly processed-only: all tests pass from data/processed/ alone (zero data/raw dependency).
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest
from streamlit.testing.v1 import AppTest

from app.data_loader import (
    ALL_CITIES,
    ALL_EXPERIMENT_GROUPS,
    ALL_HOUR_BANDS,
    ALL_WEEKS,
    HOUR_BAND_CASE_SQL,
    MAX_ORDER_LIST_LIMIT,
    ORDERS_PARQUET,
    REFUND_OPTION_MAP,
    query_drilldown_cities,
    query_drilldown_hours,
    query_drilldown_orders,
    query_drilldown_stores,
    query_overview_kpis,
    query_weekly_trends,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
APP_FILE = REPO_ROOT / "app" / "streamlit_app.py"
MONEY_TOL = 0.01


def _independent_duckdb_kpis(
    cities: list[str],
    hour_bands: list[str],
    weeks: list[int],
    exp_groups: list[str],
    refund_option: str,
) -> dict:
    """Completely independent DuckDB verification query on data/processed/orders_delivered.parquet."""
    cm_col = REFUND_OPTION_MAP[refund_option]["cm_col"]
    con = duckdb.connect()
    try:
        c_list = ", ".join(f"'{c}'" for c in cities)
        hb_list = ", ".join(f"'{h}'" for h in hour_bands)
        w_list = ", ".join(str(int(w)) for w in weeks)
        eg_list = ", ".join(f"'{g}'" for g in exp_groups)
        pq = ORDERS_PARQUET.as_posix()

        q = f"""
        WITH base AS (
            SELECT *, ({HOUR_BAND_CASE_SQL}) AS hb
            FROM read_parquet('{pq}')
        ),
        flt AS (
            SELECT *
            FROM base
            WHERE city IN ({c_list})
              AND hb IN ({hb_list})
              AND week_num IN ({w_list})
              AND experiment_group IN ({eg_list})
        ),
        cust AS (
            SELECT customer_id, COUNT(*) AS cnt
            FROM flt
            GROUP BY customer_id
        )
        SELECT
            COUNT(*)::BIGINT AS orders,
            SUM(gmv) AS gross_gmv,
            SUM(net_gmv) AS net_gmv,
            AVG(gmv) AS aov,
            AVG({cm_col}) AS cm_per_order,
            AVG({cm_col} + night_store_cost_allocated) AS cm_before_store_per_order,
            SUM(night_store_cost_allocated) AS night_store_cost_total,
            SUM({cm_col}) AS total_cm,
            100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
            (SELECT 100.0 * COUNT(*) FILTER (WHERE cnt >= 2) / NULLIF(COUNT(*), 0) FROM cust) AS repeat_rate_pct
        FROM flt
        """
        r = con.execute(q).fetchone()
    finally:
        con.close()

    return {
        "orders": int(r[0]),
        "gross_gmv": float(r[1]),
        "net_gmv": float(r[2]),
        "aov": float(r[3]),
        "cm_per_order": float(r[4]),
        "cm_before_store_per_order": float(r[5]),
        "night_store_cost_total": float(r[6]),
        "total_cm": float(r[7]),
        "on_time_pct": float(r[8]),
        "repeat_rate_pct": float(r[9]),
    }


@pytest.mark.parametrize(
    "name,cities,hour_bands,weeks,exp_groups,refund_opt",
    [
        ("all_data_default_opt_a", list(ALL_CITIES), list(ALL_HOUR_BANDS), list(ALL_WEEKS), list(ALL_EXPERIMENT_GROUPS), "A"),
        ("since_launch_night_opt_a", list(ALL_CITIES), ["00-04"], list(range(9, 17)), list(ALL_EXPERIMENT_GROUPS), "A"),
        ("since_launch_day_opt_a", list(ALL_CITIES), ["04-08", "08-12", "12-16", "16-20", "20-24"], list(range(9, 17)), list(ALL_EXPERIMENT_GROUPS), "A"),
        ("hyderabad_night_opt_b", ["Hyderabad"], ["00-04"], list(range(9, 17)), list(ALL_EXPERIMENT_GROUPS), "B"),
        ("blr_mum_night_control_opt_c", ["Bengaluru", "Mumbai"], ["00-04"], list(range(9, 17)), ["control"], "C"),
        ("pre_launch_midday_opt_a", ["Bengaluru", "Gurugram"], ["08-12", "12-16"], list(range(1, 9)), list(ALL_EXPERIMENT_GROUPS), "A"),
        ("w15_16_late_and_night_fd_opt_b", list(ALL_CITIES), ["20-24", "00-04"], [15, 16], ["free_delivery"], "B"),
        ("single_week_city_band_opt_c", ["Mumbai"], ["16-20"], [9], list(ALL_EXPERIMENT_GROUPS), "C"),
    ],
)
def test_filtered_kpis_match_independent_duckdb_across_combinations(
    name: str,
    cities: list[str],
    hour_bands: list[str],
    weeks: list[int],
    exp_groups: list[str],
    refund_opt: str,
) -> None:
    """Verify all 6 Overview KPIs + store cost match independent DuckDB SQL across 8 filter combinations."""
    got = query_overview_kpis(cities, hour_bands, weeks, exp_groups, refund_opt)
    exp = _independent_duckdb_kpis(cities, hour_bands, weeks, exp_groups, refund_opt)

    assert got["is_empty"] is False
    assert got["orders"] == exp["orders"]
    assert got["gross_gmv"] == pytest.approx(exp["gross_gmv"], abs=MONEY_TOL)
    assert got["net_gmv"] == pytest.approx(exp["net_gmv"], abs=MONEY_TOL)
    assert got["aov"] == pytest.approx(exp["aov"], abs=MONEY_TOL)
    assert got["cm_per_order"] == pytest.approx(exp["cm_per_order"], abs=MONEY_TOL)
    assert got["cm_before_store_per_order"] == pytest.approx(exp["cm_before_store_per_order"], abs=MONEY_TOL)
    assert got["night_store_cost_total"] == pytest.approx(exp["night_store_cost_total"], abs=MONEY_TOL)
    assert got["total_cm"] == pytest.approx(exp["total_cm"], abs=MONEY_TOL)
    assert got["on_time_pct"] == pytest.approx(exp["on_time_pct"], abs=1e-4)
    assert got["repeat_rate_pct"] == pytest.approx(exp["repeat_rate_pct"], abs=1e-4)

    # Specific canonical anchor assertions
    if name == "all_data_default_opt_a":
        assert got["orders"] == 316_981
        assert got["night_store_cost_total"] == pytest.approx(2_060_800.0, abs=MONEY_TOL)
    elif name == "since_launch_night_opt_a":
        assert got["orders"] == 29_343
        assert got["aov"] == pytest.approx(475.08, abs=MONEY_TOL)
        assert got["cm_per_order"] == pytest.approx(-21.52, abs=MONEY_TOL)
        assert got["repeat_rate_pct"] == pytest.approx(85.72, abs=0.01)
        assert got["on_time_pct"] == pytest.approx(80.31, abs=0.01)
    elif name == "hyderabad_night_opt_b":
        assert got["cm_per_order"] == pytest.approx(-63.64, abs=MONEY_TOL)
    elif name == "pre_launch_midday_opt_a":
        assert got["night_store_cost_total"] == 0.0
    elif name == "blr_mum_night_control_opt_c":
        assert got["single_arm_filtered"] is True


def test_empty_selections_and_zero_row_intersections_handled_gracefully() -> None:
    """Empty filter lists AND 0-row filter intersections (W1-8 + 00-04) must never raise errors."""
    cases = [
        ([], list(ALL_HOUR_BANDS), list(ALL_WEEKS), list(ALL_EXPERIMENT_GROUPS)),
        (list(ALL_CITIES), [], list(ALL_WEEKS), list(ALL_EXPERIMENT_GROUPS)),
        (list(ALL_CITIES), list(ALL_HOUR_BANDS), [], list(ALL_EXPERIMENT_GROUPS)),
        (list(ALL_CITIES), list(ALL_HOUR_BANDS), list(ALL_WEEKS), []),
        # Pre-launch Weeks 1-8 + Night 00-04 -> 0 delivered orders
        (list(ALL_CITIES), ["00-04"], list(range(1, 9)), list(ALL_EXPERIMENT_GROUPS)),
    ]
    for cities, hb, weeks, eg in cases:
        kpis = query_overview_kpis(cities, hb, weeks, eg, "A")
        assert kpis["is_empty"] is True
        assert kpis["orders"] == 0
        assert isinstance(kpis["empty_reason"], str) and len(kpis["empty_reason"]) > 10

        assert query_weekly_trends(cities, hb, weeks, eg, "A").empty
        assert query_drilldown_cities(cities, hb, weeks, eg, "A").empty
        assert query_drilldown_stores(cities, hb, weeks, eg, "All", "A").empty
        assert query_drilldown_hours(cities, hb, weeks, eg, "All", "All", "A").empty
        df_ord, total = query_drilldown_orders(cities, hb, weeks, eg, "All", "All", None, "A", limit=250)
        assert df_ord.empty and total == 0


def test_weekly_trends_and_drilldown_conservation_and_order_cap() -> None:
    """Verify weekly trends & City > Store > Hour > Order List drill-down conservation + row cap."""
    # Weekly conservation on All Data (16 weeks)
    kpis_all = query_overview_kpis(ALL_CITIES, ALL_HOUR_BANDS, ALL_WEEKS, ALL_EXPERIMENT_GROUPS, "A")
    wk_all = query_weekly_trends(ALL_CITIES, ALL_HOUR_BANDS, ALL_WEEKS, ALL_EXPERIMENT_GROUPS, "A")
    assert len(wk_all) == 16
    assert int(wk_all["orders"].sum()) == kpis_all["orders"]
    assert float(wk_all["gross_gmv"].sum()) == pytest.approx(kpis_all["gross_gmv"], abs=MONEY_TOL)
    assert float(wk_all["total_cm"].sum()) == pytest.approx(kpis_all["total_cm"], abs=MONEY_TOL)

    # Cascading drill-down on Night since launch
    w_sl = list(range(9, 17))
    dd_c = query_drilldown_cities(ALL_CITIES, ["00-04"], w_sl, ALL_EXPERIMENT_GROUPS, "A")
    assert int(dd_c["orders"].sum()) == 29_343
    hyd_orders = int(dd_c.loc[dd_c["city"] == "Hyderabad", "orders"].iloc[0])

    dd_s = query_drilldown_stores(ALL_CITIES, ["00-04"], w_sl, ALL_EXPERIMENT_GROUPS, "Hyderabad", "A")
    assert len(dd_s) == 4
    assert int(dd_s["orders"].sum()) == hyd_orders
    shyd02_orders = int(dd_s.loc[dd_s["store_id"] == "SHYD02", "orders"].iloc[0])

    dd_h = query_drilldown_hours(ALL_CITIES, ["00-04"], w_sl, ALL_EXPERIMENT_GROUPS, "Hyderabad", "SHYD02", "A")
    assert len(dd_h) == 4
    assert int(dd_h["orders"].sum()) == shyd02_orders

    # Order list cap: requesting 250 returns 250; requesting 99,999 is clamped to MAX_ORDER_LIST_LIMIT (500)
    df_250, tot_1 = query_drilldown_orders(ALL_CITIES, ["00-04"], w_sl, ALL_EXPERIMENT_GROUPS, "Hyderabad", "SHYD02", None, "A", limit=250)
    assert len(df_250) == 250
    assert tot_1 == shyd02_orders

    df_cap, tot_2 = query_drilldown_orders(ALL_CITIES, ["00-04"], w_sl, ALL_EXPERIMENT_GROUPS, "All", "All", None, "A", limit=99999)
    assert len(df_cap) == MAX_ORDER_LIST_LIMIT
    assert tot_2 == 29_343


def test_streamlit_apptest_smoke_default_filters_and_empty_selection() -> None:
    """Headless Streamlit AppTest verifying render, filter interaction, D9 switch, and empty selection."""
    assert APP_FILE.exists()
    at = AppTest.from_file(str(APP_FILE), default_timeout=30)
    at.run()
    assert not at.exception, f"Initial dashboard run raised: {at.exception}"

    # Verify default Overview has all 6 KPI cards (plus 4 novelty cards in Tab 4 = 10 metrics total)
    metric_labels = [m.label for m in at.metric]
    assert any("Orders" in lbl for lbl in metric_labels)
    assert any("GMV" in lbl for lbl in metric_labels)
    assert any("AOV" in lbl for lbl in metric_labels)
    assert any("Margin / Order" in lbl for lbl in metric_labels)
    assert any("Repeat Rate" in lbl for lbl in metric_labels)
    assert any("On-Time" in lbl for lbl in metric_labels)

    # Verify statistical tabs explicitly state they are unaffected by filters
    all_info_text = " ".join(i.value for i in at.info)
    assert "unaffected by sidebar filters" in all_info_text.lower()
    assert "repeat rate under filters" in all_info_text.lower()
    assert "night store cost under filters" in all_info_text.lower()

    # Switch D9 refund option to B and filter to Night W9-16 -> zero exceptions
    at.sidebar.radio(key="flt_refund_opt").set_value("B")
    at.sidebar.multiselect(key="flt_hour_bands").set_value(["00-04"])
    at.sidebar.multiselect(key="flt_weeks").set_value(list(range(9, 17)))
    at.run()
    assert not at.exception, f"Filtered dashboard run raised: {at.exception}"

    # Empty City selection -> zero exceptions and displays clean warning
    at.sidebar.multiselect(key="flt_cities").set_value([])
    at.run()
    assert not at.exception, f"Empty selection raised: {at.exception}"
    assert any("No City selected" in w.value for w in at.warning)
