"""Data loading and parameterized DuckDB query layer for the Zippto Night Owl dashboard.

- Reads exclusively from data/processed/ and outputs/ (ZERO dependency on data/raw/).
- Reuses Phase 2 margin columns (cm_headline, cm_sens_b, cm_sens_c, night_store_cost_allocated)
  and reads cost parameters dynamically from data/processed/cost_sheet.json.
- Handles empty filter selections and 0-row filter intersections cleanly without raising errors.
- Pure functions (without Streamlit coupling) allow headless pytest reconciliation against
  independent DuckDB queries across arbitrary filter combinations.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

import duckdb
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
OUT_DIR = REPO_ROOT / "outputs"
SQL_QUESTIONS_DIR = REPO_ROOT / "sql" / "questions"

ORDERS_PARQUET = PROCESSED_DIR / "orders_delivered.parquet"
STORE_NIGHTS_PARQUET = PROCESSED_DIR / "store_nights.parquet"
STORES_PARQUET = PROCESSED_DIR / "stores.parquet"
COST_SHEET_JSON = PROCESSED_DIR / "cost_sheet.json"

ALL_CITIES: tuple[str, ...] = ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad")
ALL_HOUR_BANDS: tuple[str, ...] = ("00-04", "04-08", "08-12", "12-16", "16-20", "20-24")
ALL_WEEKS: tuple[int, ...] = tuple(range(1, 17))
ALL_EXPERIMENT_GROUPS: tuple[str, ...] = ("free_delivery", "control")

REFUND_OPTION_MAP: dict[str, dict[str, str]] = {
    "A": {
        "cm_col": "cm_headline",
        "label": "Option A — Headline (cost_sheet.json literal)",
        "short_label": "Opt A (Headline)",
        "ue_suffix": "a",
    },
    "B": {
        "cm_col": "cm_sens_b",
        "label": "Option B — Sensitivity (-100% Refunded GMV)",
        "short_label": "Opt B (-100% Refund)",
        "ue_suffix": "b",
    },
    "C": {
        "cm_col": "cm_sens_c",
        "label": "Option C — Sensitivity (22% Margin on Net GMV)",
        "short_label": "Opt C (22% Net GMV)",
        "ue_suffix": "c",
    },
}

HOUR_BAND_CASE_SQL = """
CASE
    WHEN order_hour_ist BETWEEN 0 AND 3 THEN '00-04'
    WHEN order_hour_ist BETWEEN 4 AND 7 THEN '04-08'
    WHEN order_hour_ist BETWEEN 8 AND 11 THEN '08-12'
    WHEN order_hour_ist BETWEEN 12 AND 15 THEN '12-16'
    WHEN order_hour_ist BETWEEN 16 AND 19 THEN '16-20'
    ELSE '20-24'
END
""".strip()

MAX_ORDER_LIST_LIMIT = 500


def _cm_col(refund_option: str) -> str:
    if refund_option not in REFUND_OPTION_MAP:
        raise ValueError(f"Unknown refund_option: {refund_option!r}")
    return REFUND_OPTION_MAP[refund_option]["cm_col"]


def _validate_filters(
    cities: Sequence[str],
    hour_bands: Sequence[str],
    weeks: Sequence[int],
    experiment_groups: Sequence[str],
) -> tuple[list[str], list[str], list[int], list[str], str | None]:
    """Validate against canonical allow-lists and report if any filter selection is empty."""
    c_clean = [c for c in cities if c in ALL_CITIES]
    hb_clean = [h for h in hour_bands if h in ALL_HOUR_BANDS]
    w_clean = sorted({int(w) for w in weeks if int(w) in ALL_WEEKS})
    eg_clean = [g for g in experiment_groups if g in ALL_EXPERIMENT_GROUPS]

    missing: list[str] = []
    if not c_clean:
        missing.append("City")
    if not hb_clean:
        missing.append("Hour Band")
    if not w_clean:
        missing.append("Week")
    if not eg_clean:
        missing.append("Experiment Group")

    if missing:
        return c_clean, hb_clean, w_clean, eg_clean, f"No {', '.join(missing)} selected. Choose at least one option in the sidebar."
    return c_clean, hb_clean, w_clean, eg_clean, None


def _build_where_clause(
    cities: list[str],
    hour_bands: list[str],
    weeks: list[int],
    experiment_groups: list[str],
    extra_clauses: list[str] | None = None,
) -> tuple[str, list[Any]]:
    """Build parameterized SQL WHERE clause safely."""
    clauses: list[str] = []
    params: list[Any] = []

    c_ph = ", ".join(["?"] * len(cities))
    clauses.append(f"city IN ({c_ph})")
    params.extend(cities)

    hb_ph = ", ".join(["?"] * len(hour_bands))
    clauses.append(f"({HOUR_BAND_CASE_SQL}) IN ({hb_ph})")
    params.extend(hour_bands)

    w_ph = ", ".join(["?"] * len(weeks))
    clauses.append(f"week_num IN ({w_ph})")
    params.extend(weeks)

    eg_ph = ", ".join(["?"] * len(experiment_groups))
    clauses.append(f"experiment_group IN ({eg_ph})")
    params.extend(experiment_groups)

    if extra_clauses:
        clauses.extend(extra_clauses)

    return " AND ".join(clauses), params


def _connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(database=":memory:")
    return con


def load_static_artifacts() -> dict[str, Any]:
    """Load verified precomputed JSON/CSV artifacts and SQL files (zero data/raw dependency)."""
    cost_sheet = json.loads(COST_SHEET_JSON.read_text(encoding="utf-8"))
    answers_12 = json.loads((OUT_DIR / "answers_12_questions.json").read_text(encoding="utf-8"))
    answers_table = pd.read_csv(OUT_DIR / "answers_table.csv")
    unit_economics = json.loads((OUT_DIR / "unit_economics_summary.json").read_text(encoding="utf-8"))
    experiment_deep_dive = json.loads((OUT_DIR / "experiment_deep_dive.json").read_text(encoding="utf-8"))
    cleaning_audit = json.loads((OUT_DIR / "cleaning_audit.json").read_text(encoding="utf-8"))
    # Phase 8 (Bonus): precomputed by src/analyze_bonus.py from data/processed/ only
    bonus_summary = json.loads((OUT_DIR / "bonus_summary.json").read_text(encoding="utf-8"))
    bonus_daily = pd.read_csv(OUT_DIR / "bonus_daily_forecast.csv")

    sql_texts: dict[str, str] = {}
    if SQL_QUESTIONS_DIR.exists():
        for p in sorted(SQL_QUESTIONS_DIR.glob("*.sql")):
            sql_texts[f"sql/questions/{p.name}"] = p.read_text(encoding="utf-8")

    return {
        "cost_sheet": cost_sheet,
        "answers_12": answers_12,
        "answers_table": answers_table,
        "unit_economics": unit_economics,
        "experiment_deep_dive": experiment_deep_dive,
        "cleaning_audit": cleaning_audit,
        "bonus_summary": bonus_summary,
        "bonus_daily": bonus_daily,
        "sql_texts": sql_texts,
    }


def query_overview_kpis(
    cities: Sequence[str],
    hour_bands: Sequence[str],
    weeks: Sequence[int],
    experiment_groups: Sequence[str],
    refund_option: str = "A",
) -> dict[str, Any]:
    """Compute all 6 Overview KPI cards + supporting metrics dynamically from orders_delivered.parquet."""
    cm_col = _cm_col(refund_option)
    c_clean, hb_clean, w_clean, eg_clean, empty_reason = _validate_filters(
        cities, hour_bands, weeks, experiment_groups
    )

    empty_payload = {
        "is_empty": True,
        "empty_reason": empty_reason,
        "orders": 0,
        "night_orders": 0,
        "day_orders": 0,
        "night_share_pct": 0.0,
        "gross_gmv": 0.0,
        "net_gmv": 0.0,
        "refunded_gmv": 0.0,
        "refund_rate_gmv_pct": 0.0,
        "aov": None,
        "cm_per_order": None,
        "cm_before_store_per_order": None,
        "night_store_cost_total": 0.0,
        "night_store_cost_per_order": None,
        "total_cm": 0.0,
        "total_cm_before_store": 0.0,
        "unique_customers": 0,
        "repeat_customers": 0,
        "repeat_rate_pct": None,
        "on_time_orders": 0,
        "on_time_pct": None,
        "avg_delivered_minutes": None,
        "single_arm_filtered": len(eg_clean) == 1,
        "refund_option": refund_option,
    }
    if empty_reason is not None:
        return empty_payload

    where_sql, params = _build_where_clause(c_clean, hb_clean, w_clean, eg_clean)
    parquet_path = ORDERS_PARQUET.as_posix()

    sql = f"""
    WITH filtered AS (
        SELECT
            order_id,
            customer_id,
            is_night,
            gmv,
            net_gmv,
            refund_gmv_abs,
            is_on_time,
            delivered_minutes,
            night_store_cost_allocated,
            {cm_col} AS cm_after_store,
            ({cm_col} + night_store_cost_allocated) AS cm_before_store
        FROM read_parquet('{parquet_path}')
        WHERE {where_sql}
    ),
    cust AS (
        SELECT customer_id, COUNT(*) AS cust_orders
        FROM filtered
        GROUP BY customer_id
    )
    SELECT
        COUNT(*)::BIGINT AS orders,
        COALESCE(COUNT(*) FILTER (WHERE is_night), 0)::BIGINT AS night_orders,
        COALESCE(COUNT(*) FILTER (WHERE NOT is_night), 0)::BIGINT AS day_orders,
        COALESCE(SUM(gmv), 0.0) AS gross_gmv,
        COALESCE(SUM(net_gmv), 0.0) AS net_gmv,
        COALESCE(SUM(refund_gmv_abs), 0.0) AS refunded_gmv,
        AVG(gmv) AS aov,
        AVG(cm_after_store) AS cm_per_order,
        AVG(cm_before_store) AS cm_before_store_per_order,
        COALESCE(SUM(night_store_cost_allocated), 0.0) AS night_store_cost_total,
        AVG(night_store_cost_allocated) AS night_store_cost_per_order,
        COALESCE(SUM(cm_after_store), 0.0) AS total_cm,
        COALESCE(SUM(cm_before_store), 0.0) AS total_cm_before_store,
        COALESCE(COUNT(*) FILTER (WHERE is_on_time), 0)::BIGINT AS on_time_orders,
        100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
        AVG(delivered_minutes) AS avg_delivered_minutes,
        (SELECT COUNT(*)::BIGINT FROM cust) AS unique_customers,
        (SELECT COALESCE(COUNT(*) FILTER (WHERE cust_orders >= 2), 0)::BIGINT FROM cust) AS repeat_customers
    FROM filtered
    """

    con = _connect()
    try:
        row = con.execute(sql, params).fetchone()
    finally:
        con.close()

    orders = int(row[0]) if row and row[0] is not None else 0
    if orders == 0:
        empty_payload["empty_reason"] = (
            "No delivered orders match this filter combination "
            "(note: Night Owl 00-04 IST launched in Week 9, so Weeks 1–8 have 0 night orders)."
        )
        return empty_payload

    night_orders = int(row[1])
    day_orders = int(row[2])
    gross_gmv = float(row[3])
    net_gmv = float(row[4])
    refunded_gmv = float(row[5])
    unique_customers = int(row[16])
    repeat_customers = int(row[17])

    return {
        "is_empty": False,
        "empty_reason": None,
        "orders": orders,
        "night_orders": night_orders,
        "day_orders": day_orders,
        "night_share_pct": 100.0 * night_orders / orders,
        "gross_gmv": gross_gmv,
        "net_gmv": net_gmv,
        "refunded_gmv": refunded_gmv,
        "refund_rate_gmv_pct": (100.0 * refunded_gmv / gross_gmv) if gross_gmv > 0 else 0.0,
        "aov": float(row[6]),
        "cm_per_order": float(row[7]),
        "cm_before_store_per_order": float(row[8]),
        "night_store_cost_total": float(row[9]),
        "night_store_cost_per_order": float(row[10]),
        "total_cm": float(row[11]),
        "total_cm_before_store": float(row[12]),
        "on_time_orders": int(row[13]),
        "on_time_pct": float(row[14]),
        "avg_delivered_minutes": float(row[15]),
        "unique_customers": unique_customers,
        "repeat_customers": repeat_customers,
        "repeat_rate_pct": (100.0 * repeat_customers / unique_customers) if unique_customers > 0 else 0.0,
        "single_arm_filtered": len(eg_clean) == 1,
        "refund_option": refund_option,
    }


def query_weekly_trends(
    cities: Sequence[str],
    hour_bands: Sequence[str],
    weeks: Sequence[int],
    experiment_groups: Sequence[str],
    refund_option: str = "A",
) -> pd.DataFrame:
    """Weekly trends across selected weeks (1..16) responding to all global filters."""
    cols = [
        "week_num",
        "week_start_date",
        "orders",
        "night_orders",
        "day_orders",
        "gross_gmv",
        "net_gmv",
        "aov",
        "cm_per_order",
        "cm_before_store_per_order",
        "night_store_cost_total",
        "total_cm",
        "on_time_pct",
        "unique_customers",
        "repeat_customers",
        "repeat_rate_pct",
    ]
    cm_col = _cm_col(refund_option)
    c_clean, hb_clean, w_clean, eg_clean, empty_reason = _validate_filters(
        cities, hour_bands, weeks, experiment_groups
    )
    if empty_reason is not None:
        return pd.DataFrame(columns=cols)

    where_sql, params = _build_where_clause(c_clean, hb_clean, w_clean, eg_clean)
    parquet_path = ORDERS_PARQUET.as_posix()

    sql = f"""
    WITH filtered AS (
        SELECT
            week_num,
            order_date_ist,
            customer_id,
            is_night,
            gmv,
            net_gmv,
            is_on_time,
            night_store_cost_allocated,
            {cm_col} AS cm_after_store,
            ({cm_col} + night_store_cost_allocated) AS cm_before_store
        FROM read_parquet('{parquet_path}')
        WHERE {where_sql}
    ),
    wk_cust AS (
        SELECT week_num, customer_id, COUNT(*) AS cust_orders
        FROM filtered
        GROUP BY week_num, customer_id
    ),
    wk_repeat AS (
        SELECT
            week_num,
            COUNT(*)::BIGINT AS unique_customers,
            COALESCE(COUNT(*) FILTER (WHERE cust_orders >= 2), 0)::BIGINT AS repeat_customers,
            100.0 * COALESCE(COUNT(*) FILTER (WHERE cust_orders >= 2), 0) / COUNT(*) AS repeat_rate_pct
        FROM wk_cust
        GROUP BY week_num
    )
    SELECT
        f.week_num,
        MIN(f.order_date_ist) AS week_start_date,
        COUNT(*)::BIGINT AS orders,
        COALESCE(COUNT(*) FILTER (WHERE f.is_night), 0)::BIGINT AS night_orders,
        COALESCE(COUNT(*) FILTER (WHERE NOT f.is_night), 0)::BIGINT AS day_orders,
        SUM(f.gmv) AS gross_gmv,
        SUM(f.net_gmv) AS net_gmv,
        AVG(f.gmv) AS aov,
        AVG(f.cm_after_store) AS cm_per_order,
        AVG(f.cm_before_store) AS cm_before_store_per_order,
        SUM(f.night_store_cost_allocated) AS night_store_cost_total,
        SUM(f.cm_after_store) AS total_cm,
        100.0 * AVG(CASE WHEN f.is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
        r.unique_customers,
        r.repeat_customers,
        r.repeat_rate_pct
    FROM filtered f
    JOIN wk_repeat r ON f.week_num = r.week_num
    GROUP BY f.week_num, r.unique_customers, r.repeat_customers, r.repeat_rate_pct
    ORDER BY f.week_num
    """
    con = _connect()
    try:
        df = con.execute(sql, params).df()
    finally:
        con.close()
    return df if not df.empty else pd.DataFrame(columns=cols)


def query_drilldown_cities(
    cities: Sequence[str],
    hour_bands: Sequence[str],
    weeks: Sequence[int],
    experiment_groups: Sequence[str],
    refund_option: str = "A",
) -> pd.DataFrame:
    """Level 1 drill-down: City summary under global filters."""
    cols = [
        "city",
        "orders",
        "night_orders",
        "gross_gmv",
        "aov",
        "cm_before_store_per_order",
        "night_store_cost_per_order",
        "cm_per_order",
        "total_cm",
        "on_time_pct",
        "repeat_rate_pct",
    ]
    cm_col = _cm_col(refund_option)
    c_clean, hb_clean, w_clean, eg_clean, empty_reason = _validate_filters(
        cities, hour_bands, weeks, experiment_groups
    )
    if empty_reason is not None:
        return pd.DataFrame(columns=cols)

    where_sql, params = _build_where_clause(c_clean, hb_clean, w_clean, eg_clean)
    parquet_path = ORDERS_PARQUET.as_posix()

    sql = f"""
    WITH filtered AS (
        SELECT
            city,
            customer_id,
            is_night,
            gmv,
            is_on_time,
            night_store_cost_allocated,
            {cm_col} AS cm_after_store,
            ({cm_col} + night_store_cost_allocated) AS cm_before_store
        FROM read_parquet('{parquet_path}')
        WHERE {where_sql}
    ),
    c_cust AS (
        SELECT city, customer_id, COUNT(*) AS cust_orders
        FROM filtered
        GROUP BY city, customer_id
    ),
    c_rep AS (
        SELECT
            city,
            100.0 * COALESCE(COUNT(*) FILTER (WHERE cust_orders >= 2), 0) / COUNT(*) AS repeat_rate_pct
        FROM c_cust
        GROUP BY city
    )
    SELECT
        f.city,
        COUNT(*)::BIGINT AS orders,
        COALESCE(COUNT(*) FILTER (WHERE f.is_night), 0)::BIGINT AS night_orders,
        SUM(f.gmv) AS gross_gmv,
        AVG(f.gmv) AS aov,
        AVG(f.cm_before_store) AS cm_before_store_per_order,
        AVG(f.night_store_cost_allocated) AS night_store_cost_per_order,
        AVG(f.cm_after_store) AS cm_per_order,
        SUM(f.cm_after_store) AS total_cm,
        100.0 * AVG(CASE WHEN f.is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
        r.repeat_rate_pct
    FROM filtered f
    JOIN c_rep r ON f.city = r.city
    GROUP BY f.city, r.repeat_rate_pct
    ORDER BY cm_per_order ASC, f.city ASC
    """
    con = _connect()
    try:
        df = con.execute(sql, params).df()
    finally:
        con.close()
    return df if not df.empty else pd.DataFrame(columns=cols)


def query_drilldown_stores(
    cities: Sequence[str],
    hour_bands: Sequence[str],
    weeks: Sequence[int],
    experiment_groups: Sequence[str],
    selected_city: str | None = None,
    refund_option: str = "A",
) -> pd.DataFrame:
    """Level 2 drill-down: Store summary within selected city (or all filtered cities)."""
    cols = [
        "store_id",
        "city",
        "store_night_enabled",
        "orders",
        "night_orders",
        "gross_gmv",
        "aov",
        "cm_before_store_per_order",
        "night_store_cost_per_order",
        "cm_per_order",
        "total_cm",
        "on_time_pct",
    ]
    cm_col = _cm_col(refund_option)
    c_clean, hb_clean, w_clean, eg_clean, empty_reason = _validate_filters(
        cities, hour_bands, weeks, experiment_groups
    )
    if empty_reason is not None:
        return pd.DataFrame(columns=cols)

    extra_clauses: list[str] = []
    extra_params: list[Any] = []
    if selected_city and selected_city != "All":
        extra_clauses.append("city = ?")
        extra_params.append(selected_city)

    where_sql, params = _build_where_clause(c_clean, hb_clean, w_clean, eg_clean, extra_clauses)
    params.extend(extra_params)
    parquet_path = ORDERS_PARQUET.as_posix()

    sql = f"""
    SELECT
        store_id,
        city,
        BOOL_OR(store_night_enabled) AS store_night_enabled,
        COUNT(*)::BIGINT AS orders,
        COALESCE(COUNT(*) FILTER (WHERE is_night), 0)::BIGINT AS night_orders,
        SUM(gmv) AS gross_gmv,
        AVG(gmv) AS aov,
        AVG({cm_col} + night_store_cost_allocated) AS cm_before_store_per_order,
        AVG(night_store_cost_allocated) AS night_store_cost_per_order,
        AVG({cm_col}) AS cm_per_order,
        SUM({cm_col}) AS total_cm,
        100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct
    FROM read_parquet('{parquet_path}')
    WHERE {where_sql}
    GROUP BY store_id, city
    ORDER BY cm_per_order ASC, store_id ASC
    """
    con = _connect()
    try:
        df = con.execute(sql, params).df()
    finally:
        con.close()
    return df if not df.empty else pd.DataFrame(columns=cols)


def query_drilldown_hours(
    cities: Sequence[str],
    hour_bands: Sequence[str],
    weeks: Sequence[int],
    experiment_groups: Sequence[str],
    selected_city: str | None = None,
    selected_store: str | None = None,
    refund_option: str = "A",
) -> pd.DataFrame:
    """Level 3 drill-down: Hour-of-day (00..23 IST) summary for selected city & store."""
    cols = [
        "order_hour_ist",
        "hour_label",
        "hour_band",
        "orders",
        "gross_gmv",
        "aov",
        "cm_before_store_per_order",
        "night_store_cost_per_order",
        "cm_per_order",
        "total_cm",
        "on_time_pct",
    ]
    cm_col = _cm_col(refund_option)
    c_clean, hb_clean, w_clean, eg_clean, empty_reason = _validate_filters(
        cities, hour_bands, weeks, experiment_groups
    )
    if empty_reason is not None:
        return pd.DataFrame(columns=cols)

    extra_clauses: list[str] = []
    extra_params: list[Any] = []
    if selected_city and selected_city != "All":
        extra_clauses.append("city = ?")
        extra_params.append(selected_city)
    if selected_store and selected_store != "All":
        extra_clauses.append("store_id = ?")
        extra_params.append(selected_store)

    where_sql, params = _build_where_clause(c_clean, hb_clean, w_clean, eg_clean, extra_clauses)
    params.extend(extra_params)
    parquet_path = ORDERS_PARQUET.as_posix()

    sql = f"""
    SELECT
        order_hour_ist,
        LPAD(CAST(order_hour_ist AS VARCHAR), 2, '0') || ':00' AS hour_label,
        ({HOUR_BAND_CASE_SQL}) AS hour_band,
        COUNT(*)::BIGINT AS orders,
        SUM(gmv) AS gross_gmv,
        AVG(gmv) AS aov,
        AVG({cm_col} + night_store_cost_allocated) AS cm_before_store_per_order,
        AVG(night_store_cost_allocated) AS night_store_cost_per_order,
        AVG({cm_col}) AS cm_per_order,
        SUM({cm_col}) AS total_cm,
        100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct
    FROM read_parquet('{parquet_path}')
    WHERE {where_sql}
    GROUP BY order_hour_ist, hour_label, hour_band
    ORDER BY order_hour_ist ASC
    """
    con = _connect()
    try:
        df = con.execute(sql, params).df()
    finally:
        con.close()
    return df if not df.empty else pd.DataFrame(columns=cols)


def query_drilldown_orders(
    cities: Sequence[str],
    hour_bands: Sequence[str],
    weeks: Sequence[int],
    experiment_groups: Sequence[str],
    selected_city: str | None = None,
    selected_store: str | None = None,
    selected_hour: int | None = None,
    refund_option: str = "A",
    limit: int = 250,
) -> tuple[pd.DataFrame, int]:
    """Level 4 drill-down: Order-level list capped at <= MAX_ORDER_LIST_LIMIT rows."""
    cols = [
        "order_id",
        "created_at_ist",
        "week_num",
        "city",
        "store_id",
        "order_hour_ist",
        "experiment_group",
        "gmv",
        "discount",
        "delivery_fee",
        "promo_code",
        "delivered_minutes",
        "promised_minutes",
        "is_on_time",
        "is_refunded",
        "refund_gmv_abs",
        "cm_before_store",
        "night_store_cost_allocated",
        "cm_after_store",
    ]
    cm_col = _cm_col(refund_option)
    safe_limit = max(1, min(int(limit), MAX_ORDER_LIST_LIMIT))
    c_clean, hb_clean, w_clean, eg_clean, empty_reason = _validate_filters(
        cities, hour_bands, weeks, experiment_groups
    )
    if empty_reason is not None:
        return pd.DataFrame(columns=cols), 0

    extra_clauses: list[str] = []
    extra_params: list[Any] = []
    if selected_city and selected_city != "All":
        extra_clauses.append("city = ?")
        extra_params.append(selected_city)
    if selected_store and selected_store != "All":
        extra_clauses.append("store_id = ?")
        extra_params.append(selected_store)
    if selected_hour is not None:
        extra_clauses.append("order_hour_ist = ?")
        extra_params.append(int(selected_hour))

    where_sql, params = _build_where_clause(c_clean, hb_clean, w_clean, eg_clean, extra_clauses)
    params.extend(extra_params)
    parquet_path = ORDERS_PARQUET.as_posix()

    count_sql = f"SELECT COUNT(*)::BIGINT FROM read_parquet('{parquet_path}') WHERE {where_sql}"
    list_sql = f"""
    SELECT
        order_id,
        created_at_ist,
        week_num,
        city,
        store_id,
        order_hour_ist,
        experiment_group,
        ROUND(gmv, 2) AS gmv,
        ROUND(discount, 2) AS discount,
        ROUND(delivery_fee, 2) AS delivery_fee,
        COALESCE(promo_code, 'NONE') AS promo_code,
        delivered_minutes,
        promised_minutes,
        is_on_time,
        is_refunded,
        ROUND(refund_gmv_abs, 2) AS refund_gmv_abs,
        ROUND({cm_col} + night_store_cost_allocated, 2) AS cm_before_store,
        ROUND(night_store_cost_allocated, 2) AS night_store_cost_allocated,
        ROUND({cm_col}, 2) AS cm_after_store
    FROM read_parquet('{parquet_path}')
    WHERE {where_sql}
    ORDER BY created_at_ist DESC, order_id DESC
    LIMIT {safe_limit}
    """

    con = _connect()
    try:
        total_count = int(con.execute(count_sql, params).fetchone()[0])
        df = con.execute(list_sql, params).df() if total_count > 0 else pd.DataFrame(columns=cols)
    finally:
        con.close()
    return df, total_count
