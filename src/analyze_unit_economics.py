"""Phase 4: Unit Economics Deep-Dive, Break-Even & Closure Scenario Analyzer.

- Runs strictly on data/processed/ (zero dependency on data/raw/).
- Reuses Phase 2 margin columns (cm_headline, cm_sens_b, cm_sens_c, net_revenue,
  rider_cost, packaging_cost, night_store_cost_allocated) and spreads night store
  cost strictly by store-night from data/processed/store_nights.parquet & cost_sheet.json.
- Reports break-even orders per store-night as "not achievable" whenever margin
  before store cost <= 0.
- Explicitly labels demand recapture, pro-rata hourly store-cost savings, and
  break-even delivery fee (noting it ignores lost demand) as assumptions, not findings.
- Generates outputs/unit_economics_summary.json, CSV tables, and both Plotly HTML
  and crisp SVG waterfall charts for Night and Day.
"""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

REPO_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
SQL_FILE = REPO_ROOT / "sql" / "04_unit_economics.sql"
OUT_DIR = REPO_ROOT / "outputs"
OUT_JSON = OUT_DIR / "unit_economics_summary.json"
OUT_HTML_CHART = OUT_DIR / "waterfall_night_vs_day.html"
OUT_SVG_CHART = OUT_DIR / "waterfall_night_vs_day.svg"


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
        return obj.isoformat()
    return obj


def q_rows(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict[str, Any]]:
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    return [to_builtin(dict(zip(cols, row))) for row in cur.fetchall()]


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def compute_breakeven_orders(fixed_cost_per_store_night: float, cm_before_store_per_order: float) -> dict[str, Any]:
    """Return break-even orders/store-night or 'not achievable' when margin before store cost <= 0."""
    if cm_before_store_per_order is None or cm_before_store_per_order <= 0.0:
        return {
            "achievable": False,
            "breakeven_orders": None,
            "display": "not achievable",
        }
    be = fixed_cost_per_store_night / cm_before_store_per_order
    return {
        "achievable": True,
        "breakeven_orders": round(be, 2),
        "display": f"{be:.2f}",
    }


def compute_breakeven_table(con: duckdb.DuckDBPyConnection, cost_sheet: dict[str, Any]) -> list[dict[str, Any]]:
    """Compute break-even orders/store-night by city & overall across blended, control, and free_delivery."""
    fixed_sn_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    gm_rate = float(cost_sheet["gross_margin_on_goods"])

    raw = q_rows(
        con,
        """
        WITH sn AS (
            SELECT city, COUNT(*) AS store_nights FROM read_parquet('data/processed/store_nights.parquet') GROUP BY city
            UNION ALL
            SELECT 'ALL' AS city, COUNT(*) AS store_nights FROM read_parquet('data/processed/store_nights.parquet')
        ),
        blended_density AS (
            SELECT u.city, COUNT(*) * 1.0 / sn.store_nights AS actual_blended_orders_per_store_night
            FROM ue_base u
            JOIN sn ON u.city = sn.city
            WHERE u.is_night
            GROUP BY u.city, sn.store_nights
            UNION ALL
            SELECT 'ALL' AS city, COUNT(*) * 1.0 / (SELECT store_nights FROM sn WHERE city = 'ALL') AS actual_blended_orders_per_store_night
            FROM ue_base
            WHERE is_night
        ),
        slices AS (
            SELECT city, 'blended' AS fee_regime, * FROM ue_base WHERE is_night
            UNION ALL
            SELECT 'ALL' AS city, 'blended' AS fee_regime, * FROM ue_base WHERE is_night
            UNION ALL
            SELECT city, experiment_group AS fee_regime, * FROM ue_base WHERE is_night
            UNION ALL
            SELECT 'ALL' AS city, experiment_group AS fee_regime, * FROM ue_base WHERE is_night
        )
        SELECT
            s.city,
            s.fee_regime,
            sn.store_nights,
            COUNT(*) AS orders,
            bd.actual_blended_orders_per_store_night,
            AVG(s.gmv) AS aov_inr,
            AVG(s.discount) AS avg_discount,
            AVG(s.delivery_fee) AS avg_delivery_fee,
            AVG(s.rider_cost) AS avg_rider_cost,
            AVG(s.packaging_cost) AS avg_packaging_cost,
            AVG(s.refund_gmv_abs) AS avg_refund_gmv,
            AVG(s.cm_before_store_a) AS cm_before_a,
            AVG(s.cm_before_store_b) AS cm_before_b,
            AVG(s.cm_before_store_c) AS cm_before_c,
            AVG(s.cm_headline) AS cm_after_a
        FROM slices s
        JOIN sn ON s.city = sn.city
        JOIN blended_density bd ON s.city = bd.city
        GROUP BY s.city, s.fee_regime, sn.store_nights, bd.actual_blended_orders_per_store_night
        ORDER BY
            CASE WHEN s.city = 'ALL' THEN 'ZZZZ' ELSE s.city END,
            CASE s.fee_regime WHEN 'blended' THEN 1 WHEN 'control' THEN 2 ELSE 3 END
        """,
    )

    out: list[dict[str, Any]] = []
    for r in raw:
        actual = float(r["actual_blended_orders_per_store_night"])
        be_a = compute_breakeven_orders(fixed_sn_cost, float(r["cm_before_a"]))
        be_b = compute_breakeven_orders(fixed_sn_cost, float(r["cm_before_b"]))
        be_c = compute_breakeven_orders(fixed_sn_cost, float(r["cm_before_c"]))

        # Mechanical break-even delivery fee at current blended store-night volume [ASSUMPTION: ignores lost demand]
        # Needed net_rev_per_order = rider_cost + packaging_cost + fixed_sn_cost / actual
        # Since net_rev = gm_rate*(gmv - discount) + fee, required fee = current_fee - cm_after_a_at_blended_vol
        store_cost_at_blended = fixed_sn_cost / actual
        cm_after_a_at_blended = float(r["cm_before_a"]) - store_cost_at_blended
        be_fee_opt_a = max(0.0, float(r["avg_delivery_fee"]) - cm_after_a_at_blended)
        # Mechanical break-even AOV at current blended volume & fee (holding discount share constant: ~0.0228*GMV)
        disc_ratio = float(r["avg_discount"]) / float(r["aov_inr"])
        # Need gm_rate * aov * (1 - disc_ratio) + fee = rider + pkg + store_cost_at_blended
        be_aov_opt_a = (
            float(r["avg_rider_cost"]) + float(r["avg_packaging_cost"]) + store_cost_at_blended - float(r["avg_delivery_fee"])
        ) / (gm_rate * (1.0 - disc_ratio))

        out.append(
            {
                "city": r["city"],
                "fee_regime": r["fee_regime"],
                "orders_in_slice": int(r["orders"]),
                "store_nights": int(r["store_nights"]),
                "actual_orders_per_store_night": round(actual, 2),
                "avg_delivery_fee_inr": round(float(r["avg_delivery_fee"]), 2),
                "cm_before_store_a": round(float(r["cm_before_a"]), 2),
                "cm_before_store_b": round(float(r["cm_before_b"]), 2),
                "cm_before_store_c": round(float(r["cm_before_c"]), 2),
                "breakeven_orders_opt_a": be_a["display"],
                "breakeven_orders_opt_a_num": be_a["breakeven_orders"],
                "order_gap_opt_a": (
                    round(be_a["breakeven_orders"] - actual, 2) if be_a["achievable"] else "not achievable"
                ),
                "pct_growth_needed_opt_a": (
                    round(100.0 * (be_a["breakeven_orders"] / actual - 1.0), 1)
                    if be_a["achievable"]
                    else "not achievable"
                ),
                "breakeven_orders_opt_b": be_b["display"],
                "breakeven_orders_opt_b_num": be_b["breakeven_orders"],
                "breakeven_orders_opt_c": be_c["display"],
                "breakeven_orders_opt_c_num": be_c["breakeven_orders"],
                "assumption_breakeven_fee_opt_a_ignores_lost_demand": round(be_fee_opt_a, 2),
                "assumption_breakeven_aov_opt_a": round(be_aov_opt_a, 2),
            }
        )
    return out


def compute_scenarios(con: duckdb.DuckDBPyConnection, cost_sheet: dict[str, Any]) -> list[dict[str, Any]]:
    """Compute counterfactual closure & pricing scenarios under Options A, B, and C."""
    fixed_sn_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    hourly_prorata_cost = fixed_sn_cost / 4.0  # ASSUMPTION: flat shift split evenly across 4 night hours

    # Pull baseline night totals
    base = q_rows(
        con,
        """
        SELECT
            COUNT(*) AS orders,
            SUM(cm_before_store_a) AS var_a,
            SUM(cm_before_store_b) AS var_b,
            SUM(cm_before_store_c) AS var_c,
            SUM(night_store_cost_allocated) AS store_cost,
            SUM(cm_headline) AS cm_a,
            SUM(cm_sens_b) AS cm_b,
            SUM(cm_sens_c) AS cm_c
        FROM ue_base WHERE is_night
        """,
    )[0]
    base_orders = int(base["orders"])
    base_sn = int(con.execute("SELECT COUNT(*) FROM read_parquet('data/processed/store_nights.parquet')").fetchone()[0])

    # Pull city-level & hour-level & store-level stats for exact counterfactual math
    city_map = {
        r["city"]: r
        for r in q_rows(
            con,
            """
            SELECT
                city,
                COUNT(*) AS orders,
                SUM(cm_before_store_a) AS var_a,
                SUM(cm_before_store_b) AS var_b,
                SUM(cm_before_store_c) AS var_c,
                SUM(night_store_cost_allocated) AS store_cost,
                SUM(cm_headline) AS cm_a,
                SUM(cm_sens_b) AS cm_b,
                SUM(cm_sens_c) AS cm_c
            FROM ue_base WHERE is_night
            GROUP BY city
            """,
        )
    }
    hour_map = {
        int(r["order_hour_ist"]): r
        for r in q_rows(
            con,
            """
            SELECT
                order_hour_ist,
                COUNT(*) AS orders,
                SUM(cm_before_store_a) AS var_a,
                SUM(cm_before_store_b) AS var_b,
                SUM(cm_before_store_c) AS var_c
            FROM ue_base WHERE is_night
            GROUP BY order_hour_ist
            """,
        )
    }

    # Pull experiment arm stats by city (for causal "end free delivery" counterfactual)
    exp_city = q_rows(
        con,
        """
        WITH assigned AS (
            SELECT c.city, e.experiment_group, COUNT(*) AS users
            FROM read_parquet('data/processed/experiment_assignment.parquet') e
            JOIN read_parquet('data/processed/customers.parquet') c ON e.customer_id = c.customer_id
            GROUP BY c.city, e.experiment_group
        ),
        ord AS (
            SELECT
                city,
                experiment_group,
                COUNT(*) AS orders,
                SUM(cm_before_store_a) AS var_a,
                SUM(cm_before_store_b) AS var_b,
                SUM(cm_before_store_c) AS var_c
            FROM ue_base
            WHERE is_night
            GROUP BY city, experiment_group
        )
        SELECT
            a.city,
            a.experiment_group,
            a.users,
            o.orders,
            o.var_a,
            o.var_b,
            o.var_c
        FROM assigned a
        JOIN ord o ON a.city = o.city AND a.experiment_group = o.experiment_group
        """,
    )
    exp_lookup = {(r["city"], r["experiment_group"]): r for r in exp_city}

    # Pull store-level stats for 2-of-4 hub consolidation in Hyderabad & Gurugram (closing bottom 2 stores per city)
    store_rows = q_rows(
        con,
        """
        SELECT
            store_id,
            city,
            COUNT(*) AS orders,
            SUM(cm_before_store_a) AS var_a,
            SUM(cm_before_store_b) AS var_b,
            SUM(cm_before_store_c) AS var_c,
            SUM(night_store_cost_allocated) AS store_cost,
            SUM(cm_headline) AS cm_a
        FROM ue_base WHERE is_night
        GROUP BY store_id, city
        ORDER BY city, cm_a ASC
        """,
    )

    scenarios: list[dict[str, Any]] = []

    def add_scenario(
        code: str,
        name: str,
        category: str,
        evidence_type: str,
        assumptions_note: str,
        retained_orders: float,
        new_var_a: float,
        new_var_b: float,
        new_var_c: float,
        new_store_cost: float,
    ) -> None:
        new_cm_a = new_var_a - new_store_cost
        new_cm_b = new_var_b - new_store_cost
        new_cm_c = new_var_c - new_store_cost
        scenarios.append(
            {
                "scenario_code": code,
                "scenario_name": name,
                "category": category,
                "evidence_type": evidence_type,
                "assumptions_note": assumptions_note,
                "retained_orders": round(retained_orders, 1),
                "orders_delta": round(retained_orders - base_orders, 1),
                "store_cost_inr": round(new_store_cost, 2),
                "store_cost_saved_inr": round(base["store_cost"] - new_store_cost, 2),
                "cm_before_store_a_total": round(new_var_a, 2),
                "cm_after_store_a_total": round(new_cm_a, 2),
                "cm_after_store_a_delta": round(new_cm_a - base["cm_a"], 2),
                "cm_after_store_a_per_order": round(new_cm_a / retained_orders, 2) if retained_orders > 0 else 0.0,
                "cm_after_store_b_total": round(new_cm_b, 2),
                "cm_after_store_b_delta": round(new_cm_b - base["cm_b"], 2),
                "cm_after_store_b_per_order": round(new_cm_b / retained_orders, 2) if retained_orders > 0 else 0.0,
                "cm_after_store_c_total": round(new_cm_c, 2),
                "cm_after_store_c_delta": round(new_cm_c - base["cm_c"], 2),
                "cm_after_store_c_per_order": round(new_cm_c / retained_orders, 2) if retained_orders > 0 else 0.0,
            }
        )

    # S0: Baseline
    add_scenario(
        "S0",
        "Baseline (Status Quo: 16 stores, 00:00-03:59, 50/50 experiment)",
        "Baseline",
        "Observed",
        "Actual 8-week since-launch performance (896 store-nights).",
        base_orders,
        base["var_a"],
        base["var_b"],
        base["var_c"],
        base["store_cost"],
    )

    # S1-S3: City night closures (0% demand recapture is an ASSUMPTION, not observed)
    for code, name, closed_cities in [
        ("S1", "Close Hyderabad night ops (4 stores; 0% recapture [ASSUMPTION])", ["Hyderabad"]),
        ("S2", "Close Gurugram night ops (4 stores; 0% recapture [ASSUMPTION])", ["Gurugram"]),
        ("S3", "Close Hyderabad + Gurugram night ops (8 stores; keep Bengaluru + Mumbai; 0% recapture [ASSUMPTION])", ["Hyderabad", "Gurugram"]),
    ]:
        rem_orders = base_orders - sum(city_map[c]["orders"] for c in closed_cities)
        rem_va = base["var_a"] - sum(city_map[c]["var_a"] for c in closed_cities)
        rem_vb = base["var_b"] - sum(city_map[c]["var_b"] for c in closed_cities)
        rem_vc = base["var_c"] - sum(city_map[c]["var_c"] for c in closed_cities)
        rem_sc = base["store_cost"] - sum(city_map[c]["store_cost"] for c in closed_cities)
        add_scenario(
            code,
            name,
            "Store/City Closure",
            "ASSUMPTION (0% demand recapture)",
            "[ASSUMPTION — NOT OBSERVED] Assumes 0% demand recapture / 0% daytime shift when closing night operations in those cities; removes their observed night orders, variable margin, and fixed store-night cost.",
            rem_orders,
            rem_va,
            rem_vb,
            rem_vc,
            rem_sc,
        )

    # S4a/b/c: Hub consolidation in Hyderabad + Gurugram (close bottom 2 of 4 stores per city = 4 stores closed)
    # under ASSUMPTION demand recapture rates: 0%, 50%, 75%
    closed_hubs = []
    for c in ("Hyderabad", "Gurugram"):
        c_stores = [r for r in store_rows if r["city"] == c]
        closed_hubs.extend(c_stores[:2])  # 2 worst stores per city
    ch_orders = sum(r["orders"] for r in closed_hubs)
    ch_va = sum(r["var_a"] for r in closed_hubs)
    ch_vb = sum(r["var_b"] for r in closed_hubs)
    ch_vc = sum(r["var_c"] for r in closed_hubs)
    ch_sc = sum(r["store_cost"] for r in closed_hubs)

    for suffix, recapture in [("a", 0.0), ("b", 0.50), ("c", 0.75)]:
        lost_frac = 1.0 - recapture
        add_scenario(
            f"S4{suffix}",
            f"Consolidate HYD & GGN 4->2 night hubs (close 4 stores; {int(recapture*100)}% recapture)",
            "Store Consolidation",
            "ASSUMPTION (demand recapture)",
            f"[ASSUMPTION — NOT A FINDING] Assumes {int(recapture*100)}% of closed stores' demand transfers to remaining 2 hubs/city at same variable CM/order, saving 4 x 56 = 224 store-nights.",
            base_orders - lost_frac * ch_orders,
            base["var_a"] - lost_frac * ch_va,
            base["var_b"] - lost_frac * ch_vb,
            base["var_c"] - lost_frac * ch_vc,
            base["store_cost"] - ch_sc,
        )

    # S5a/b & S6a/b: Closing weak night hours (03:00-03:59 and 02:00-03:59)
    # Explicitly compare Fixed Shift Cost (₹0 store savings) vs ASSUMPTION Pro-Rata Hourly Savings (₹575/store-hour)
    for code_prefix, label, closed_hrs in [
        ("S5", "Close hour 03:00-03:59 IST (operate 00:00-02:59)", [3]),
        ("S6", "Close hours 02:00-03:59 IST (operate 00:00-01:59)", [2, 3]),
    ]:
        lost_ord = sum(hour_map[h]["orders"] for h in closed_hrs)
        lost_va = sum(hour_map[h]["var_a"] for h in closed_hrs)
        lost_vb = sum(hour_map[h]["var_b"] for h in closed_hrs)
        lost_vc = sum(hour_map[h]["var_c"] for h in closed_hrs)
        # Case a: Fixed shift cost (cost_sheet.json literal: ₹0 saved)
        add_scenario(
            f"{code_prefix}a",
            f"{label} — fixed ₹2,300 shift cost (₹0 store cost saved)",
            "Hour Closure",
            "Observed (fixed shift cost)",
            "Follows cost_sheet.json flat nightly shift cost (₹2,300/store-night unchanged); assumes 0% demand shift to earlier hours.",
            base_orders - lost_ord,
            base["var_a"] - lost_va,
            base["var_b"] - lost_vb,
            base["var_c"] - lost_vc,
            base["store_cost"],
        )
        # Case b: ASSUMPTION pro-rata hourly store cost savings (₹575/store-hour saved)
        saved_prorata = base_sn * len(closed_hrs) * hourly_prorata_cost
        add_scenario(
            f"{code_prefix}b",
            f"{label} — pro-rata hourly store cost savings (₹{hourly_prorata_cost:.0f}/store-hr)",
            "Hour Closure",
            "ASSUMPTION (hourly cost savings)",
            f"[ASSUMPTION — NOT A FINDING] Assumes night store cost scales linearly by hour (saving {len(closed_hrs)}/4 = {int(25*len(closed_hrs))}% of ₹2,300/store-night = ₹{saved_prorata:,.0f}); assumes 0% demand shift to earlier hours.",
            base_orders - lost_ord,
            base["var_a"] - lost_va,
            base["var_b"] - lost_vb,
            base["var_c"] - lost_vc,
            base["store_cost"] - saved_prorata,
        )

    # S7: End free_delivery (charge ₹25 to ALL night users) — Causal Experiment Counterfactual
    # For each city, scale control arm (observed ₹25 fee behavior) to ALL assigned users in that city
    s7_orders = 0.0
    s7_va = 0.0
    s7_vb = 0.0
    s7_vc = 0.0
    city_ctrl_scaled: dict[str, dict[str, float]] = {}
    for c in city_map:
        ct = exp_lookup[(c, "control")]
        fd = exp_lookup[(c, "free_delivery")]
        total_users_c = ct["users"] + fd["users"]
        scale = total_users_c / ct["users"]
        c_ord = ct["orders"] * scale
        c_va = ct["var_a"] * scale
        c_vb = ct["var_b"] * scale
        c_vc = ct["var_c"] * scale
        city_ctrl_scaled[c] = {"orders": c_ord, "var_a": c_va, "var_b": c_vb, "var_c": c_vc, "store_cost": city_map[c]["store_cost"]}
        s7_orders += c_ord
        s7_va += c_va
        s7_vb += c_vb
        s7_vc += c_vc

    add_scenario(
        "S7",
        "End free_delivery experiment (₹25 night fee for all users, all 4 cities — 8-week average)",
        "Pricing Lever",
        "Causal (RCT counterfactual — 8-week avg)",
        "Uses 8-week (Weeks 9-16) randomized control arm rates per assigned user by city applied to 100% of assigned users (uses 8-week average -12.93% volume drop on free_delivery arm; fixed store cost unchanged). Note: Phase 5 shows the lift faded by Week 16 (not distinguishable from zero); see S7_w15_16.",
        s7_orders,
        s7_va,
        s7_vb,
        s7_vc,
        base["store_cost"],
    )

    # S7_w15_16: Sensitivity using Weeks 15-16 control rates scaled x4 to an 8-week future run rate
    # Explicitly labeled as an ASSUMPTION ABOUT THE FUTURE (steady-state extrapolation of Weeks 15-16)
    exp_city_w1516 = q_rows(
        con,
        """
        WITH assigned AS (
            SELECT c.city, e.experiment_group, COUNT(*) AS users
            FROM read_parquet('data/processed/experiment_assignment.parquet') e
            JOIN read_parquet('data/processed/customers.parquet') c ON e.customer_id = c.customer_id
            GROUP BY c.city, e.experiment_group
        ),
        ord AS (
            SELECT
                city,
                experiment_group,
                COUNT(*) AS orders,
                SUM(cm_before_store_a) AS var_a,
                SUM(cm_before_store_b) AS var_b,
                SUM(cm_before_store_c) AS var_c
            FROM ue_base
            WHERE is_night AND week_num IN (15, 16)
            GROUP BY city, experiment_group
        )
        SELECT a.city, a.experiment_group, a.users, o.orders, o.var_a, o.var_b, o.var_c
        FROM assigned a
        JOIN ord o ON a.city = o.city AND a.experiment_group = o.experiment_group
        """,
    )
    w1516_lookup = {(r["city"], r["experiment_group"]): r for r in exp_city_w1516}
    s7w_orders = s7w_va = s7w_vb = s7w_vc = 0.0
    w1516_base_ord = sum(r["orders"] for r in exp_city_w1516) * 4.0
    w1516_base_va = sum(r["var_a"] for r in exp_city_w1516) * 4.0
    for c in city_map:
        ct = w1516_lookup[(c, "control")]
        fd = w1516_lookup[(c, "free_delivery")]
        scale = (ct["users"] + fd["users"]) / ct["users"]
        s7w_orders += ct["orders"] * scale * 4.0
        s7w_va += ct["var_a"] * scale * 4.0
        s7w_vb += ct["var_b"] * scale * 4.0
        s7w_vc += ct["var_c"] * scale * 4.0

    w1516_incr_a = s7w_va - w1516_base_va
    w1516_ord_drop = s7w_orders - w1516_base_ord
    add_scenario(
        "S7_w15_16",
        "S7 sensitivity (Weeks 15-16 x4 run rate): End free_delivery [ASSUMPTION ABOUT THE FUTURE]",
        "Pricing Lever (Sensitivity)",
        "ASSUMPTION about the future (Weeks 15-16 run rate)",
        f"[ASSUMPTION ABOUT THE FUTURE — NOT OBSERVED FUTURE PERFORMANCE] Extrapolates Weeks 15-16 control-arm rates x4 to an 8-week future horizon (where observed lift had faded to +3.67%, p=0.229, implying {w1516_ord_drop:+.1f} orders / {w1516_incr_a:+,.2f} INR Opt A vs the W15-16 8-week status-quo run rate of {w1516_base_ord:,.0f} orders; delta column is shown vs S0 actual 8-week baseline).",
        s7w_orders,
        s7w_va,
        s7w_vb,
        s7w_vc,
        base["store_cost"],
    )

    # S8: Combined — End free_delivery (₹25 fee) + Close Hyderabad & Gurugram night ops (Bengaluru + Mumbai only)
    s8_cities = ("Bengaluru", "Mumbai")
    add_scenario(
        "S8",
        "Combined: End free_delivery (₹25 fee) + Close HYD & GGN (BLR & MUM only; 0% recapture [ASSUMPTION], post-hoc city selection)",
        "Combined Lever",
        "Causal RCT + ASSUMPTION (0% recapture; post-hoc city selection)",
        "[ASSUMPTION — NOT OBSERVED] Combines RCT control-arm ₹25 fee economics in Bengaluru & Mumbai with closing Hyderabad & Gurugram assuming 0% demand recapture/spillover. Positive ONLY under Options A & C (negative under Option B), and cities were chosen post-hoc after inspecting city-level results.",
        sum(city_ctrl_scaled[c]["orders"] for c in s8_cities),
        sum(city_ctrl_scaled[c]["var_a"] for c in s8_cities),
        sum(city_ctrl_scaled[c]["var_b"] for c in s8_cities),
        sum(city_ctrl_scaled[c]["var_c"] for c in s8_cities),
        sum(city_ctrl_scaled[c]["store_cost"] for c in s8_cities),
    )

    return scenarios


def build_waterfall_charts(wf_rows: list[dict[str, Any]], cost_sheet: dict[str, Any]) -> None:
    """Create both interactive Plotly HTML and crisp pure-SVG Night vs Day waterfall charts.

    Explicitly plots every waterfall stage: GMV, discount, COGS (78%), 22% gross margin,
    delivery fee, net revenue, rider cost, packaging, night store cost, contribution margin.
    """
    night = next(r for r in wf_rows if r["daypart"] == "Night")
    day = next(r for r in wf_rows if r["daypart"] == "Day")
    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    gm_pct = int(round(100 * gm_rate))
    cogs_pct = 100 - gm_pct

    # 1. Interactive Plotly Waterfall Chart (HTML)
    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=(
            f"Night (00:00–03:59 IST) — CM: ₹{night['cm_after_store_a_per_order']:+.2f}/order",
            f"Day (06:00–23:59 IST) — CM: ₹{day['cm_after_store_a_per_order']:+.2f}/order",
        ),
        horizontal_spacing=0.08,
    )

    labels = [
        "GMV",
        "− Discount",
        f"− COGS<br>({cogs_pct}%)",
        f"{gm_pct}% Gross<br>Margin",
        "+ Delivery<br>Fee",
        "Net<br>Revenue",
        "− Rider<br>Cost",
        "− Packaging",
        "− Night Store<br>Cost",
        "Contribution<br>Margin",
    ]
    measures = [
        "absolute",
        "relative",
        "relative",
        "total",
        "relative",
        "total",
        "relative",
        "relative",
        "relative",
        "total",
    ]

    for col_idx, row in [(1, night), (2, day)]:
        cogs = round((row["gmv_per_order"] - row["discount_per_order"]) - row["gross_margin_22pct_per_order"], 2)
        y_vals = [
            row["gmv_per_order"],
            -row["discount_per_order"],
            -cogs,
            row["gross_margin_22pct_per_order"],
            row["delivery_fee_per_order"],
            row["net_revenue_per_order"],
            -row["rider_cost_per_order"],
            -row["packaging_cost_per_order"],
            -row["night_store_cost_per_order"],
            row["cm_after_store_a_per_order"],
        ]
        text_vals = [f"₹{v:+.1f}" if m == "relative" else f"₹{v:.1f}" for v, m in zip(y_vals, measures)]
        fig.add_trace(
            go.Waterfall(
                orientation="v",
                measure=measures,
                x=labels,
                y=y_vals,
                text=text_vals,
                textposition="outside",
                connector={"line": {"color": "#94a3b8", "width": 1, "dash": "dot"}},
                increasing={"marker": {"color": "#16a34a"}},
                decreasing={"marker": {"color": "#dc2626"}},
                totals={"marker": {"color": "#2563eb"}},
                showlegend=False,
            ),
            row=1,
            col=col_idx,
        )

    fig.update_layout(
        title_text=(
            "Zippto Night Owl — Full Per-Order Unit Economics Waterfall: Night vs Day (Since Launch, Headline Option A)<br>"
            f"<sup>Margin before store cost: Night +₹{night['cm_before_store_a_per_order']:.2f} vs Day +₹{day['cm_before_store_a_per_order']:.2f}  |  "
            f"Sensitivities — Night: Opt B ₹{night['cm_after_store_b_per_order']:+.2f}, Opt C ₹{night['cm_after_store_c_per_order']:+.2f}</sup>"
        ),
        height=560,
        width=1280,
        template="plotly_white",
        margin=dict(t=95, b=85, l=55, r=25),
    )
    fig.update_yaxes(title_text="₹ per Delivered Order", range=[-65, 650], zeroline=True, zerolinecolor="#334155")
    fig.write_html(OUT_HTML_CHART, include_plotlyjs="cdn")

    # 2. Crisp standalone SVG Waterfall Chart (renders directly in GitHub/Markdown)
    svg_w, svg_h = 1240, 520
    y_min, y_max = -65.0, 645.0
    plot_top, plot_bot = 95.0, 425.0

    def y_px(val: float) -> float:
        return plot_bot - (val - y_min) / (y_max - y_min) * (plot_bot - plot_top)

    short_labels = [
        "GMV",
        "-Disc",
        f"-COGS",
        f"{gm_pct}% GM",
        "+Fee",
        "Net Rev",
        "-Rider",
        "-Pack",
        "-Store",
        "CM (A)",
    ]

    svg_parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" viewBox="0 0 {svg_w} {svg_h}" font-family="Segoe UI, Arial, sans-serif">',
        f'<rect width="{svg_w}" height="{svg_h}" fill="#ffffff"/>',
        f'<text x="{svg_w/2:.0f}" y="28" text-anchor="middle" font-size="16" font-weight="700" fill="#0f172a">Zippto Night Owl — Per-Order Unit Economics Waterfall: Night vs Day (Since Launch, Headline Option A)</text>',
        f'<text x="{svg_w/2:.0f}" y="48" text-anchor="middle" font-size="11.5" fill="#475569">'
        f'Margin Before Store Cost: Night +₹{night["cm_before_store_a_per_order"]:.2f} vs Day +₹{day["cm_before_store_a_per_order"]:.2f}  |  '
        f'Sensitivities: Night Opt B ₹{night["cm_after_store_b_per_order"]:+.2f}, Opt C ₹{night["cm_after_store_c_per_order"]:+.2f}; '
        f'Day Opt B +₹{day["cm_after_store_b_per_order"]:.2f}, Opt C +₹{day["cm_after_store_c_per_order"]:.2f}</text>',
    ]

    panels = [
        (55, 595, f"Night (00:00–03:59 IST, n={night['orders']:,}) — CM: ₹{night['cm_after_store_a_per_order']:+.2f}/order", night),
        (655, 1195, f"Day (06:00–23:59 IST, n={day['orders']:,}) — CM: ₹{day['cm_after_store_a_per_order']:+.2f}/order", day),
    ]

    for x0, x1, title, row in panels:
        pw = x1 - x0
        svg_parts.append(
            f'<text x="{(x0+x1)/2:.1f}" y="76" text-anchor="middle" font-size="13" font-weight="600" fill="#1e293b">{title}</text>'
        )
        for tick in (0, 100, 200, 300, 400, 500, 600):
            ty = y_px(tick)
            stroke = "#334155" if tick == 0 else "#e2e8f0"
            sw = "1.2" if tick == 0 else "0.8"
            svg_parts.append(f'<line x1="{x0}" y1="{ty:.1f}" x2="{x1}" y2="{ty:.1f}" stroke="{stroke}" stroke-width="{sw}"/>')
            svg_parts.append(f'<text x="{x0-6}" y="{ty+3.5:.1f}" text-anchor="end" font-size="9.5" fill="#64748b">₹{tick}</text>')

        gmv = row["gmv_per_order"]
        disc = row["discount_per_order"]
        gm = row["gross_margin_22pct_per_order"]
        cogs = round((gmv - disc) - gm, 2)
        fee = row["delivery_fee_per_order"]
        nr = row["net_revenue_per_order"]
        rid = row["rider_cost_per_order"]
        pkg = row["packaging_cost_per_order"]
        pre = row["cm_before_store_a_per_order"]
        st = row["night_store_cost_per_order"]
        cm = row["cm_after_store_a_per_order"]

        bars = [
            (0.0, gmv, "#334155", f"₹{gmv:.0f}"),
            (gmv, gmv - disc, "#dc2626", f"-₹{disc:.1f}"),
            (gmv - disc, gm, "#f97316", f"-₹{cogs:.0f}"),
            (0.0, gm, "#2563eb", f"₹{gm:.1f}"),
            (gm, nr, "#16a34a", f"+₹{fee:.1f}"),
            (0.0, nr, "#1d4ed8", f"₹{nr:.1f}"),
            (nr, nr - rid, "#dc2626", f"-₹{rid:.1f}"),
            (nr - rid, pre, "#dc2626", f"-₹{pkg:.1f}"),
            (pre, cm, "#dc2626" if st > 0 else "#94a3b8", f"-₹{st:.1f}" if st > 0 else "₹0"),
            (0.0, cm, "#dc2626" if cm < 0 else "#15803d", f"₹{cm:+.2f}"),
        ]

        step_w = pw / len(bars)
        bar_w = step_w * 0.64
        prev_end_x = None
        prev_end_y = None
        for idx, (s_val, e_val, color, txt) in enumerate(bars):
            cx = x0 + (idx + 0.5) * step_w
            bx = cx - bar_w / 2.0
            y_top = y_px(max(s_val, e_val))
            y_bot = y_px(min(s_val, e_val))
            bh = max(2.0, y_bot - y_top)
            svg_parts.append(f'<rect x="{bx:.1f}" y="{y_top:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="2" fill="{color}"/>')

            if prev_end_x is not None and prev_end_y is not None:
                svg_parts.append(
                    f'<line x1="{prev_end_x:.1f}" y1="{prev_end_y:.1f}" x2="{bx:.1f}" y2="{prev_end_y:.1f}" stroke="#94a3b8" stroke-dasharray="2,2" stroke-width="0.9"/>'
                )
            prev_end_x = bx + bar_w
            prev_end_y = y_px(e_val)

            # Place label clearly above or below bar to prevent overlap
            if idx == 1:  # small discount at top of GMV
                ly = y_top - 6.0
            elif e_val < 0:
                ly = y_bot + 13.0
            elif idx == 7:  # small packaging step right below rider drop
                ly = y_bot + 11.0
            else:
                ly = y_top - 5.0
            svg_parts.append(
                f'<text x="{cx:.1f}" y="{ly:.1f}" text-anchor="middle" font-size="9" font-weight="600" fill="#0f172a">{txt}</text>'
            )
            svg_parts.append(
                f'<text x="{cx:.1f}" y="{plot_bot + 18:.1f}" text-anchor="middle" font-size="9.5" fill="#334155">{short_labels[idx]}</text>'
            )

    svg_parts.append(
        '<text x="620" y="495" text-anchor="middle" font-size="10.5" fill="#475569">'
        'Slate = GMV  |  Orange = 78% COGS  |  Blue = 22% Gross Margin &amp; Net Revenue  |  Green = Delivery Fee / Positive CM  |  Red = Discount, Variable/Fixed Costs &amp; Negative CM</text>'
    )
    svg_parts.append("</svg>")
    OUT_SVG_CHART.write_text("\n".join(svg_parts), encoding="utf-8")


def run_unit_economics() -> dict[str, Any]:
    cost_sheet = json.loads((PROCESSED_DIR / "cost_sheet.json").read_text(encoding="utf-8"))

    prev_cwd = Path.cwd()
    os.chdir(REPO_ROOT)
    try:
        con = duckdb.connect(":memory:")
        con.execute(SQL_FILE.read_text(encoding="utf-8"))

        waterfall = q_rows(con, "SELECT * FROM ue_waterfall_daypart")
        hour_band_city = q_rows(con, "SELECT * FROM ue_hour_band_city")
        by_city = q_rows(con, "SELECT * FROM ue_by_city_night")
        by_store = q_rows(con, "SELECT * FROM ue_by_store_night")
        by_hour = q_rows(con, "SELECT * FROM ue_by_night_hour")
        by_week = q_rows(con, "SELECT * FROM ue_by_week_night")
        by_dow = q_rows(con, "SELECT * FROM ue_by_dow_night")
        by_city_exp = q_rows(con, "SELECT * FROM ue_by_city_experiment")
        by_gmv_bucket = q_rows(con, "SELECT * FROM ue_by_gmv_bucket_night")
        by_promo = q_rows(con, "SELECT * FROM ue_by_promo_night")
        lt300_by_arm = q_rows(
            con,
            """
            SELECT
                experiment_group,
                COUNT(*)::BIGINT AS night_orders,
                ROUND(AVG(gmv), 2) AS avg_gmv,
                ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
                ROUND(AVG(cm_before_store_a), 2) AS cm_before_store_a,
                ROUND(AVG(cm_before_store_b), 2) AS cm_before_store_b,
                ROUND(AVG(cm_before_store_c), 2) AS cm_before_store_c,
                ROUND(AVG(cm_headline), 2) AS cm_after_store_a,
                ROUND(SUM(cm_before_store_a), 2) AS total_cm_before_store_a,
                ROUND(SUM(cm_before_store_b), 2) AS total_cm_before_store_b,
                ROUND(SUM(cm_before_store_c), 2) AS total_cm_before_store_c
            FROM ue_base
            WHERE is_night AND gmv < 300.0
            GROUP BY experiment_group
            ORDER BY experiment_group
            """,
        )
        sn_rate = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
        post_fee_city_density = q_rows(
            con,
            f"""
            WITH assigned AS (
                SELECT c.city, e.experiment_group, COUNT(*) AS users
                FROM read_parquet('data/processed/experiment_assignment.parquet') e
                JOIN read_parquet('data/processed/customers.parquet') c ON e.customer_id = c.customer_id
                GROUP BY 1, 2
            ),
            sn AS (
                SELECT city, COUNT(*) AS store_nights
                FROM read_parquet('data/processed/store_nights.parquet')
                GROUP BY city
            ),
            ctrl_8w AS (
                SELECT city,
                       COUNT(*) AS ct_ord,
                       AVG(cm_before_store_a) AS ct_pre_a,
                       AVG(cm_before_store_b) AS ct_pre_b,
                       AVG(cm_before_store_c) AS ct_pre_c,
                       SUM(cm_before_store_a) AS ct_sum_a,
                       SUM(cm_before_store_b) AS ct_sum_b,
                       SUM(cm_before_store_c) AS ct_sum_c
                FROM ue_base WHERE is_night AND experiment_group = 'control'
                GROUP BY city
            ),
            ctrl_w1516 AS (
                SELECT city,
                       COUNT(*) AS ct_ord_2w,
                       AVG(cm_before_store_a) AS ct_pre_a_2w,
                       SUM(cm_before_store_a) AS ct_sum_a_2w
                FROM ue_base WHERE is_night AND experiment_group = 'control' AND week_num IN (15, 16)
                GROUP BY city
            ),
            tot_u AS (
                SELECT city, SUM(users) AS total_users,
                       SUM(users) FILTER (WHERE experiment_group='control') AS ctrl_users
                FROM assigned GROUP BY city
            )
            SELECT
                t.city,
                sn.store_nights,
                ROUND(c8.ct_ord * (t.total_users * 1.0 / t.ctrl_users) / sn.store_nights, 2) AS expected_density_s7_8w,
                ROUND({sn_rate} / c8.ct_pre_a, 2) AS breakeven_ctrl_opt_a,
                ROUND({sn_rate} / c8.ct_pre_b, 2) AS breakeven_ctrl_opt_b,
                ROUND({sn_rate} / c8.ct_pre_c, 2) AS breakeven_ctrl_opt_c,
                ROUND(c8.ct_ord * (t.total_users * 1.0 / t.ctrl_users) / sn.store_nights - ({sn_rate} / c8.ct_pre_a), 2) AS density_vs_be_opt_a,
                ROUND(c8.ct_sum_a * (t.total_users * 1.0 / t.ctrl_users) - sn.store_nights * {sn_rate}, 2) AS s7_city_cm_opt_a,
                ROUND(c8.ct_sum_b * (t.total_users * 1.0 / t.ctrl_users) - sn.store_nights * {sn_rate}, 2) AS s7_city_cm_opt_b,
                ROUND(c8.ct_sum_c * (t.total_users * 1.0 / t.ctrl_users) - sn.store_nights * {sn_rate}, 2) AS s7_city_cm_opt_c,
                ROUND((c2.ct_ord_2w * 4.0) * (t.total_users * 1.0 / t.ctrl_users) / sn.store_nights, 2) AS expected_density_w15_16,
                ROUND({sn_rate} / c2.ct_pre_a_2w, 2) AS breakeven_ctrl_w15_16_opt_a,
                ROUND((c2.ct_sum_a_2w * 4.0) * (t.total_users * 1.0 / t.ctrl_users) - sn.store_nights * {sn_rate}, 2) AS w15_16_city_cm_opt_a
            FROM tot_u t
            JOIN sn USING (city)
            JOIN ctrl_8w c8 USING (city)
            JOIN ctrl_w1516 c2 USING (city)
            ORDER BY expected_density_s7_8w DESC
            """,
        )
        breakeven = compute_breakeven_table(con, cost_sheet)
        scenarios = compute_scenarios(con, cost_sheet)

        con.close()
    finally:
        os.chdir(prev_cwd)

    # Add break-even orders/store-night to GMV buckets (naturally surfaces "not achievable" on blended <₹300)
    fixed_sn_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    for b in by_gmv_bucket:
        b["breakeven_orders_opt_a"] = compute_breakeven_orders(fixed_sn_cost, float(b["cm_before_store_a"]))["display"]
        b["breakeven_orders_opt_b"] = compute_breakeven_orders(fixed_sn_cost, float(b["cm_before_store_b"]))["display"]
    for b in lt300_by_arm:
        b["breakeven_orders_opt_a"] = compute_breakeven_orders(fixed_sn_cost, float(b["cm_before_store_a"]))["display"]
        b["breakeven_orders_opt_b"] = compute_breakeven_orders(fixed_sn_cost, float(b["cm_before_store_b"]))["display"]

    # Clear Yes/No verdict on whether night orders are margin-positive
    night_wf = next(r for r in waterfall if r["daypart"] == "Night")
    night_margin_verdict = {
        "night_margin_positive_after_store_opt_a": "Yes" if night_wf["cm_after_store_a_per_order"] > 0 else "No",
        "night_margin_positive_after_store_opt_b": "Yes" if night_wf["cm_after_store_b_per_order"] > 0 else "No",
        "night_margin_positive_after_store_opt_c": "Yes" if night_wf["cm_after_store_c_per_order"] > 0 else "No",
        "night_margin_positive_before_store_opt_a": "Yes" if night_wf["cm_before_store_a_per_order"] > 0 else "No",
        "night_margin_positive_before_store_opt_b": "Yes" if night_wf["cm_before_store_b_per_order"] > 0 else "No",
        "night_margin_positive_before_store_opt_c": "Yes" if night_wf["cm_before_store_c_per_order"] > 0 else "No",
        "cities_margin_positive_at_night_opt_a": [r["city"] for r in by_city if r["cm_after_store_a"] > 0],
        "stores_margin_positive_at_night_opt_a": [r["store_id"] for r in by_store if r["cm_after_store_a"] > 0],
    }

    payload = {
        "cost_sheet": cost_sheet,
        "night_margin_verdict": night_margin_verdict,
        "waterfall_night_day": waterfall,
        "hour_band_by_city": hour_band_city,
        "by_city_night": by_city,
        "by_store_night": by_store,
        "by_night_hour": by_hour,
        "by_week_night": by_week,
        "by_dow_night": by_dow,
        "by_city_experiment": by_city_exp,
        "by_gmv_bucket_night": by_gmv_bucket,
        "lt300_by_arm": lt300_by_arm,
        "post_fee_city_density_vs_breakeven": post_fee_city_density,
        "by_promo_night": by_promo,
        "breakeven_by_city": breakeven,
        "scenarios": scenarios,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_csv(OUT_DIR / "ue_waterfall_night_day.csv", waterfall)
    write_csv(OUT_DIR / "ue_by_hour_band_city.csv", hour_band_city)
    write_csv(OUT_DIR / "ue_by_city.csv", by_city)
    write_csv(OUT_DIR / "ue_by_store.csv", by_store)
    write_csv(OUT_DIR / "ue_by_hour.csv", by_hour)
    write_csv(OUT_DIR / "ue_breakeven_by_city.csv", breakeven)
    write_csv(OUT_DIR / "ue_scenarios.csv", scenarios)
    build_waterfall_charts(waterfall, cost_sheet)

    print(f"Wrote {OUT_JSON} ({OUT_JSON.stat().st_size:,} bytes)")
    print(f"Wrote {OUT_HTML_CHART} ({OUT_HTML_CHART.stat().st_size:,} bytes)")
    print(f"Wrote {OUT_SVG_CHART} ({OUT_SVG_CHART.stat().st_size:,} bytes)")
    return payload


if __name__ == "__main__":
    run_unit_economics()
