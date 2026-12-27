"""Zippto Night Owl — Executive Decision Dashboard (Streamlit + Plotly + DuckDB).

Deployable on Streamlit Community Cloud with ZERO dependency on data/raw/.
- Tab 1 (Overview): 6 KPI cards + weekly trends responding to all 4 global filters + D9 option.
- Tab 2 (Drill-Down): Cascading City > Store > Hour > Order List (capped at <=500 rows).
- Tab 3 (Unit Economics & Scenarios): Full since-launch waterfall, hour-band heatmap, break-even,
  and precomputed scenarios table only (no interactive simulator; unaffected by sidebar filters).
- Tab 4 (Experiment & Novelty): Full 42,000-user RCT core table, novelty decay, 24-hour
  cannibalisation, SMDs as found, exploratory subgroups, verdict & limitations (unaffected by filters).
- Tab 5 (12 Questions & Data Quality): Verbatim Q1-Q12 answers + exact SQL + cleaning audit funnel.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

# Ensure repository root is importable regardless of working directory (local or Streamlit Cloud)
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from app.data_loader import (
    ALL_CITIES,
    ALL_EXPERIMENT_GROUPS,
    ALL_HOUR_BANDS,
    ALL_WEEKS,
    REFUND_OPTION_MAP,
    load_static_artifacts,
    query_drilldown_cities,
    query_drilldown_hours,
    query_drilldown_orders,
    query_drilldown_stores,
    query_overview_kpis,
    query_weekly_trends,
)


# ---------------------------------------------------------------------------
# Cached wrappers (fast on Streamlit Cloud; zero data/raw dependency)
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def get_static_artifacts() -> dict[str, Any]:
    return load_static_artifacts()


@st.cache_data(show_spinner=False)
def get_overview_kpis(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    weeks: tuple[int, ...],
    experiment_groups: tuple[str, ...],
    refund_option: str,
) -> dict[str, Any]:
    return query_overview_kpis(cities, hour_bands, weeks, experiment_groups, refund_option)


@st.cache_data(show_spinner=False)
def get_weekly_trends(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    weeks: tuple[int, ...],
    experiment_groups: tuple[str, ...],
    refund_option: str,
) -> pd.DataFrame:
    return query_weekly_trends(cities, hour_bands, weeks, experiment_groups, refund_option)


@st.cache_data(show_spinner=False)
def get_dd_cities(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    weeks: tuple[int, ...],
    experiment_groups: tuple[str, ...],
    refund_option: str,
) -> pd.DataFrame:
    return query_drilldown_cities(cities, hour_bands, weeks, experiment_groups, refund_option)


@st.cache_data(show_spinner=False)
def get_dd_stores(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    weeks: tuple[int, ...],
    experiment_groups: tuple[str, ...],
    selected_city: str,
    refund_option: str,
) -> pd.DataFrame:
    return query_drilldown_stores(
        cities, hour_bands, weeks, experiment_groups, selected_city, refund_option
    )


@st.cache_data(show_spinner=False)
def get_dd_hours(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    weeks: tuple[int, ...],
    experiment_groups: tuple[str, ...],
    selected_city: str,
    selected_store: str,
    refund_option: str,
) -> pd.DataFrame:
    return query_drilldown_hours(
        cities, hour_bands, weeks, experiment_groups, selected_city, selected_store, refund_option
    )


@st.cache_data(show_spinner=False)
def get_dd_orders(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    weeks: tuple[int, ...],
    experiment_groups: tuple[str, ...],
    selected_city: str,
    selected_store: str,
    selected_hour: int | None,
    refund_option: str,
    limit: int,
) -> tuple[pd.DataFrame, int]:
    return query_drilldown_orders(
        cities,
        hour_bands,
        weeks,
        experiment_groups,
        selected_city,
        selected_store,
        selected_hour,
        refund_option,
        limit,
    )


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------
def fmt_inr(v: float | None, signed: bool = False, decimals: int = 2) -> str:
    if v is None:
        return "—"
    if signed:
        sign = "+" if v >= 0 else "-"
        return f"{sign}₹{abs(v):,.{decimals}f}"
    return f"-₹{abs(v):,.{decimals}f}" if v < 0 else f"₹{v:,.{decimals}f}"


def fmt_inr_compact(v: float | None, signed: bool = False) -> str:
    if v is None:
        return "—"
    av = abs(v)
    sign = ("+" if v >= 0 else "-") if signed else ("-" if v < 0 else "")
    if av >= 1e7:
        return f"{sign}₹{av / 1e7:.2f} Cr"
    if av >= 1e5:
        return f"{sign}₹{av / 1e5:.2f} L"
    return f"{sign}₹{av:,.0f}"


def fmt_p(p: float | None) -> str:
    if p is None:
        return "—"
    if p == 0.0 or p < 1e-300:
        return "< 1e-300"
    if p < 0.0001:
        return f"{p:.2e}"
    return f"{p:.4f}"


# ---------------------------------------------------------------------------
# Sidebar initialization & global filters
# ---------------------------------------------------------------------------
def init_filter_state() -> None:
    defaults = {
        "flt_cities": list(ALL_CITIES),
        "flt_hour_bands": list(ALL_HOUR_BANDS),
        "flt_weeks": list(ALL_WEEKS),
        "flt_exp_groups": list(ALL_EXPERIMENT_GROUPS),
        "flt_refund_opt": "A",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def render_sidebar(cost_sheet: dict[str, Any]) -> tuple[tuple[str, ...], tuple[str, ...], tuple[int, ...], tuple[str, ...], str]:
    init_filter_state()

    st.sidebar.title("Zippto Night Owl")
    st.sidebar.caption("Global Filters (Overview & Drill-Down)")

    # Quick presets for fast navigation
    pcol1, pcol2 = st.sidebar.columns(2)
    if pcol1.button("All Data", width="stretch"):
        st.session_state["flt_cities"] = list(ALL_CITIES)
        st.session_state["flt_hour_bands"] = list(ALL_HOUR_BANDS)
        st.session_state["flt_weeks"] = list(ALL_WEEKS)
        st.session_state["flt_exp_groups"] = list(ALL_EXPERIMENT_GROUPS)
    if pcol2.button("Night (W9–16)", width="stretch"):
        st.session_state["flt_cities"] = list(ALL_CITIES)
        st.session_state["flt_hour_bands"] = ["00-04"]
        st.session_state["flt_weeks"] = list(range(9, 17))
        st.session_state["flt_exp_groups"] = list(ALL_EXPERIMENT_GROUPS)

    cities = st.sidebar.multiselect(
        "City",
        options=list(ALL_CITIES),
        key="flt_cities",
    )
    hour_bands = st.sidebar.multiselect(
        "Hour Band (IST — 00-04 is Night)",
        options=list(ALL_HOUR_BANDS),
        key="flt_hour_bands",
    )
    weeks = st.sidebar.multiselect(
        "Week (W1–8 Pre-Launch | W9–16 Since Launch)",
        options=list(ALL_WEEKS),
        key="flt_weeks",
    )
    exp_groups = st.sidebar.multiselect(
        "Experiment Group",
        options=list(ALL_EXPERIMENT_GROUPS),
        key="flt_exp_groups",
    )

    st.sidebar.divider()
    refund_opt = st.sidebar.radio(
        "Refund-in-Margin Rule (D9)",
        options=["A", "B", "C"],
        format_func=lambda k: REFUND_OPTION_MAP[k]["label"],
        key="flt_refund_opt",
    )

    st.sidebar.divider()
    sn_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    gm_pct = int(round(100 * float(cost_sheet["gross_margin_on_goods"])))
    pkg = float(cost_sheet["packaging_cost_per_order"])
    st.sidebar.info(
        "**Filter Scope Notice:**\n"
        "- **Overview** & **Drill-Down** tabs respond dynamically to all 4 global filters.\n"
        "- **Unit Economics**, **Experiment**, and **12 Questions** tabs stay on the **full sample** "
        "(unaffected by sidebar filters) to preserve statistical & RCT validity.\n\n"
        f"**Cost Sheet:** {gm_pct}% goods margin | ₹{pkg:.0f} packaging | ₹{sn_cost:,.0f}/store-night."
    )

    return tuple(cities), tuple(hour_bands), tuple(weeks), tuple(exp_groups), refund_opt


# ---------------------------------------------------------------------------
# Tab 1: Overview (KPI Cards + Weekly Trends)
# ---------------------------------------------------------------------------
def render_tab_overview(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    weeks: tuple[int, ...],
    exp_groups: tuple[str, ...],
    refund_opt: str,
    cost_sheet: dict[str, Any],
) -> None:
    st.subheader("Overview — Cleaned Delivered Orders & Weekly Trends")
    kpis = get_overview_kpis(cities, hour_bands, weeks, exp_groups, refund_opt)
    opt_short = REFUND_OPTION_MAP[refund_opt]["short_label"]
    sn_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    if kpis["is_empty"]:
        st.warning(kpis["empty_reason"] or "No data matches the current filter selection.")
    else:
        if kpis["single_arm_filtered"] and kpis["night_orders"] > 0:
            itt_policy_diff = (
                get_static_artifacts()["experiment_deep_dive"]["core_night"]["core_rows"][4]["diff"]
            )
            st.warning(
                f"**Single-Arm Allocation Caution:** You are filtering to one experiment arm (`{exp_groups[0]}`) "
                "with night orders included. Displayed night store cost reflects each order's pro-rata share of "
                f"the fixed `₹{sn_cost:,.0f}/store-night` shift cost (`night_store_cost_allocated`), which is "
                "**allocation-dependent** and NOT the causal free-delivery policy effect (see the **Experiment** "
                f"tab for the full-sample before-store-cost policy effect `{fmt_inr(itt_policy_diff, signed=True)}/assigned user`)."
            )

        # 6 Required KPI Cards (2 clean rows of 3)
        r1 = st.columns(3)
        r1[0].metric(
            "Orders (Delivered)",
            f"{kpis['orders']:,}",
            f"Night: {kpis['night_orders']:,} ({kpis['night_share_pct']:.1f}%) | Day: {kpis['day_orders']:,}",
            delta_color="off",
        )
        r1[1].metric(
            "GMV (Gross)",
            fmt_inr_compact(kpis["gross_gmv"]),
            f"Net GMV: {fmt_inr_compact(kpis['net_gmv'])} | Refunds: {kpis['refund_rate_gmv_pct']:.2f}%",
            delta_color="off",
        )
        r1[2].metric(
            "AOV (Gross GMV / Order)",
            fmt_inr(kpis["aov"]),
            f"Exact GMV: {fmt_inr(kpis['gross_gmv'], decimals=0)}",
            delta_color="off",
        )

        r2 = st.columns(3)
        r2[0].metric(
            f"Margin / Order ({opt_short})",
            fmt_inr(kpis["cm_per_order"], signed=True),
            f"Pre-store: {fmt_inr(kpis['cm_before_store_per_order'], signed=True)} | Total CM: {fmt_inr_compact(kpis['total_cm'], signed=True)}",
            delta_color="off",
        )
        r2[1].metric(
            "Repeat Rate (Filtered Slice)",
            f"{kpis['repeat_rate_pct']:.2f}%",
            f"{kpis['repeat_customers']:,} of {kpis['unique_customers']:,} customers (≥2 orders)",
            delta_color="off",
        )
        r2[2].metric(
            "On-Time %",
            f"{kpis['on_time_pct']:.2f}%",
            f"{kpis['on_time_orders']:,} on-time | Avg {kpis['avg_delivered_minutes']:.2f} min",
            delta_color="off",
        )

        # Weekly Trends (responds to all global filters)
        wk_df = get_weekly_trends(cities, hour_bands, weeks, exp_groups, refund_opt)
        if not wk_df.empty:
            st.markdown("### Weekly Trends (Responding to Global Filters)")
            fig_vol = make_subplots(specs=[[{"secondary_y": True}]])
            fig_vol.add_trace(
                go.Bar(
                    x=wk_df["week_num"],
                    y=wk_df["day_orders"],
                    name="Day Orders (06–24)",
                    marker_color="#94A3B8",
                ),
                secondary_y=False,
            )
            fig_vol.add_trace(
                go.Bar(
                    x=wk_df["week_num"],
                    y=wk_df["night_orders"],
                    name="Night Orders (00–04)",
                    marker_color="#1D4ED8",
                ),
                secondary_y=False,
            )
            fig_vol.add_trace(
                go.Scatter(
                    x=wk_df["week_num"],
                    y=wk_df["gross_gmv"] / 1e5,
                    name="Gross GMV (₹ Lakhs)",
                    mode="lines+markers",
                    line=dict(color="#0F766E", width=2.8),
                ),
                secondary_y=True,
            )
            if wk_df["week_num"].min() <= 8 and wk_df["week_num"].max() >= 9:
                fig_vol.add_vline(
                    x=8.5,
                    line_dash="dash",
                    line_color="#DC2626",
                    annotation_text="Night Owl Launch (W9)",
                    annotation_position="top right",
                )
            fig_vol.update_layout(
                barmode="stack",
                title="Weekly Delivered Orders (Night vs Day) & Gross GMV",
                xaxis=dict(title="Week Number", dtick=1),
                yaxis=dict(title="Delivered Orders"),
                yaxis2=dict(title="Gross GMV (₹ Lakhs)"),
                template="plotly_white",
                height=370,
                legend=dict(orientation="h", y=-0.22),
            )
            st.plotly_chart(fig_vol, width="stretch")

            c_left, c_right = st.columns(2)
            fig_cm = go.Figure()
            fig_cm.add_trace(
                go.Scatter(
                    x=wk_df["week_num"],
                    y=wk_df["cm_per_order"],
                    name=f"Margin / Order After Store ({opt_short})",
                    mode="lines+markers",
                    line=dict(color="#DC2626", width=2.8),
                )
            )
            fig_cm.add_trace(
                go.Scatter(
                    x=wk_df["week_num"],
                    y=wk_df["cm_before_store_per_order"],
                    name=f"Margin / Order Before Store ({opt_short})",
                    mode="lines+markers",
                    line=dict(color="#1D4ED8", width=2.2, dash="dash"),
                )
            )
            fig_cm.add_hline(y=0, line_color="#0F172A", line_width=1, line_dash="dot")
            if wk_df["week_num"].min() <= 8 and wk_df["week_num"].max() >= 9:
                fig_cm.add_vline(x=8.5, line_dash="dash", line_color="#64748B")
            fig_cm.update_layout(
                title=f"Weekly Margin / Order ({opt_short})",
                xaxis=dict(title="Week Number", dtick=1),
                yaxis=dict(title="₹ / Order"),
                template="plotly_white",
                height=330,
                legend=dict(orientation="h", y=-0.28),
            )
            c_left.plotly_chart(fig_cm, width="stretch")

            fig_sla = go.Figure()
            fig_sla.add_trace(
                go.Scatter(
                    x=wk_df["week_num"],
                    y=wk_df["on_time_pct"],
                    name="On-Time %",
                    mode="lines+markers",
                    line=dict(color="#0F766E", width=2.6),
                )
            )
            fig_sla.add_trace(
                go.Scatter(
                    x=wk_df["week_num"],
                    y=wk_df["repeat_rate_pct"],
                    name="Within-Week Repeat Rate %",
                    mode="lines+markers",
                    line=dict(color="#7C3AED", width=2.2, dash="dot"),
                )
            )
            if wk_df["week_num"].min() <= 8 and wk_df["week_num"].max() >= 9:
                fig_sla.add_vline(x=8.5, line_dash="dash", line_color="#64748B")
            fig_sla.update_layout(
                title="Weekly On-Time % & Within-Week Repeat Rate %",
                xaxis=dict(title="Week Number", dtick=1),
                yaxis=dict(title="%", range=[0, 105]),
                template="plotly_white",
                height=330,
                legend=dict(orientation="h", y=-0.28),
            )
            c_right.plotly_chart(fig_sla, width="stretch")

            with st.expander("View Weekly Summary Table"):
                show_wk = wk_df.copy()
                for col in ("gross_gmv", "net_gmv", "aov", "cm_per_order", "cm_before_store_per_order", "night_store_cost_total", "total_cm", "on_time_pct", "repeat_rate_pct"):
                    show_wk[col] = show_wk[col].round(2)
                st.dataframe(show_wk, width="stretch", hide_index=True)

    # Explicit On-Screen Definitions (Requirement 4 — always visible)
    st.markdown("### Metric Behavior Under Global Filters")
    st.info(
        "**1. Repeat rate under filters:** Defined strictly within the currently filtered delivered orders: "
        "`100 × (unique customers with ≥2 filtered orders) / (unique customers with ≥1 filtered order)`. "
        "Filtering to a narrower window (e.g., 1 week or 1 hour band) measures repeat behavior within that slice. "
        "Setting filters to **Night (`00-04`) + Weeks 9–16 + All Cities + Both Groups** reproduces **Q8 = 85.72%** (`7,687 / 8,968`).\n\n"
        f"**2. Night store cost under filters (`₹{sn_cost:,.0f}/store-night`):** Reuses Phase 2 `night_store_cost_allocated` "
        "(fixed `₹2,300/store-night` spread equally over each enabled store-night's delivered night orders since launch `W9–16`; `₹0` for daytime bands `04-08..20-24` and pre-launch `W1–8`). "
        "Because all `896` since-launch enabled store-nights had `≥10` orders (`0` zero-order store-nights), summing `night_store_cost_allocated` "
        "across any **City × Week** selection (both arms, full night `00-04`) equals exact store-night fixed cost (`₹2,300 × store-nights`). "
        "When filtering to a **single experiment arm** or **single night hour**, it reflects that slice's order-allocated pro-rata share of fixed shift cost (allocation-dependent, not incremental fixed cost).\n\n"
        "**3. On-Time % nuance (Q5):** Night SLA is `15 min` vs. Day SLA `10 min`, so higher night on-time % reflects the looser SLA rather than faster delivery."
    )


# ---------------------------------------------------------------------------
# Tab 2: Drill-Down (City > Store > Hour > Order List)
# ---------------------------------------------------------------------------
def render_tab_drilldown(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    weeks: tuple[int, ...],
    exp_groups: tuple[str, ...],
    refund_opt: str,
) -> None:
    st.subheader("Interactive Drill-Down: City → Store → Hour → Order List")
    opt_short = REFUND_OPTION_MAP[refund_opt]["short_label"]

    df_city = get_dd_cities(cities, hour_bands, weeks, exp_groups, refund_opt)
    if df_city.empty:
        kpis = get_overview_kpis(cities, hour_bands, weeks, exp_groups, refund_opt)
        st.warning(kpis["empty_reason"] or "No orders match the active sidebar filters.")
        return

    # Level 1: City
    st.markdown("#### Level 1 — City Breakdown")
    c1, c2 = st.columns([1.2, 1.0])
    show_c = df_city.copy()
    for col in ("gross_gmv", "aov", "cm_before_store_per_order", "night_store_cost_per_order", "cm_per_order", "total_cm", "on_time_pct", "repeat_rate_pct"):
        show_c[col] = show_c[col].round(2)
    c1.dataframe(show_c, width="stretch", hide_index=True)

    fig_c = go.Figure(
        go.Bar(
            x=df_city["cm_per_order"],
            y=df_city["city"],
            orientation="h",
            marker_color=["#DC2626" if v < 0 else "#0F766E" for v in df_city["cm_per_order"]],
            text=[fmt_inr(v, signed=True) for v in df_city["cm_per_order"]],
            textposition="outside",
        )
    )
    fig_c.add_vline(x=0, line_color="#0F172A", line_width=1)
    fig_c.update_layout(
        title=f"Margin / Order by City ({opt_short})",
        xaxis_title="₹ / Order",
        template="plotly_white",
        height=260,
        margin=dict(l=20, r=40, t=40, b=30),
    )
    c2.plotly_chart(fig_c, width="stretch")

    city_opts = ["All"] + df_city["city"].tolist()
    selected_city = st.selectbox("Drill into City → Store", options=city_opts, index=0, key="dd_city_sel")

    # Level 2: Store
    st.markdown(f"#### Level 2 — Store Breakdown (City: `{selected_city}`)")
    df_store = get_dd_stores(cities, hour_bands, weeks, exp_groups, selected_city, refund_opt)
    if df_store.empty:
        st.info("No stores match this selection.")
        return

    s1, s2 = st.columns([1.25, 1.0])
    show_s = df_store.copy()
    for col in ("gross_gmv", "aov", "cm_before_store_per_order", "night_store_cost_per_order", "cm_per_order", "total_cm", "on_time_pct"):
        show_s[col] = show_s[col].round(2)
    s1.dataframe(show_s, width="stretch", hide_index=True, height=320)

    fig_s = go.Figure(
        go.Bar(
            x=df_store["store_id"],
            y=df_store["cm_per_order"],
            marker_color=["#DC2626" if v < 0 else "#0F766E" for v in df_store["cm_per_order"]],
        )
    )
    fig_s.add_hline(y=0, line_color="#0F172A", line_width=1)
    fig_s.update_layout(
        title=f"Margin / Order by Store ({opt_short})",
        yaxis_title="₹ / Order",
        template="plotly_white",
        height=320,
        margin=dict(l=20, r=20, t=40, b=40),
    )
    s2.plotly_chart(fig_s, width="stretch")

    store_opts = ["All"] + df_store["store_id"].tolist()
    selected_store = st.selectbox("Drill into Store → Hour", options=store_opts, index=0, key="dd_store_sel")

    # Level 3: Hour
    st.markdown(f"#### Level 3 — Hour-of-Day Breakdown (City: `{selected_city}` | Store: `{selected_store}`)")
    df_hour = get_dd_hours(
        cities, hour_bands, weeks, exp_groups, selected_city, selected_store, refund_opt
    )
    if df_hour.empty:
        st.info("No hourly records match this selection.")
        return

    h1, h2 = st.columns([1.2, 1.0])
    show_h = df_hour.copy()
    for col in ("gross_gmv", "aov", "cm_before_store_per_order", "night_store_cost_per_order", "cm_per_order", "total_cm", "on_time_pct"):
        show_h[col] = show_h[col].round(2)
    h1.dataframe(show_h, width="stretch", hide_index=True, height=300)

    fig_h = make_subplots(specs=[[{"secondary_y": True}]])
    fig_h.add_trace(
        go.Bar(
            x=df_hour["hour_label"],
            y=df_hour["orders"],
            name="Orders",
            marker_color=["#1D4ED8" if hb == "00-04" else "#94A3B8" for hb in df_hour["hour_band"]],
        ),
        secondary_y=False,
    )
    fig_h.add_trace(
        go.Scatter(
            x=df_hour["hour_label"],
            y=df_hour["cm_per_order"],
            name=f"Margin / Order ({opt_short})",
            mode="lines+markers",
            line=dict(color="#DC2626", width=2.5),
        ),
        secondary_y=True,
    )
    fig_h.update_layout(
        title="Orders & Margin / Order by Hour (IST)",
        yaxis=dict(title="Orders"),
        yaxis2=dict(title="Margin / Order (₹)"),
        template="plotly_white",
        height=300,
        legend=dict(orientation="h", y=-0.3),
    )
    h2.plotly_chart(fig_h, width="stretch")

    hour_choices: list[str] = ["All"] + [
        f"{int(r.order_hour_ist):02d}:00 ({r.hour_band})" for r in df_hour.itertuples()
    ]
    selected_hour_str = st.selectbox("Drill into Hour → Order List", options=hour_choices, index=0, key="dd_hour_sel")
    selected_hour: int | None = None if selected_hour_str == "All" else int(selected_hour_str.split(":")[0])

    # Level 4: Capped Order List
    st.markdown(
        f"#### Level 4 — Order List (`{selected_city}` > `{selected_store}` > `{selected_hour_str}`)"
    )
    row_limit = st.select_slider(
        "Max order rows displayed (capped for responsiveness)",
        options=[100, 250, 500],
        value=250,
        key="dd_order_limit",
    )
    df_orders, total_matching = get_dd_orders(
        cities,
        hour_bands,
        weeks,
        exp_groups,
        selected_city,
        selected_store,
        selected_hour,
        refund_opt,
        limit=row_limit,
    )
    st.caption(
        f"Showing **{len(df_orders):,}** of **{total_matching:,}** matching cleaned delivered orders "
        f"(most recent first; capped at {row_limit} rows; Margin option: {opt_short})."
    )
    st.dataframe(df_orders, width="stretch", hide_index=True, height=360)
    st.download_button(
        label=f"Download shown {len(df_orders):,} orders as CSV",
        data=df_orders.to_csv(index=False).encode("utf-8"),
        file_name="zippto_drilldown_orders_sample.csv",
        mime="text/csv",
    )


# ---------------------------------------------------------------------------
# Tab 3: Unit Economics, Break-Even & Precomputed Scenarios (Full Sample)
# ---------------------------------------------------------------------------
def render_tab_unit_economics(ue: dict[str, Any], cost_sheet: dict[str, Any], refund_opt: str) -> None:
    st.subheader("Unit Economics, Break-Even & Precomputed Scenarios")
    st.info(
        "**Full Since-Launch Sample — Unaffected by Sidebar Filters:** All waterfalls, break-even targets, "
        "and precomputed scenarios below use the complete since-launch delivered dataset "
        "(Weeks 9–16: `173,726` delivered orders, `29,343` night orders, `896` store-nights) and respond "
        "only to the **D9 Refund-in-Margin Rule** toggle (`Option A / B / C`)."
    )

    suf = REFUND_OPTION_MAP[refund_opt]["ue_suffix"]
    opt_short = REFUND_OPTION_MAP[refund_opt]["short_label"]
    wf = {r["daypart"]: r for r in ue["waterfall_night_day"]}
    night, day = wf["Night"], wf["Day"]

    n_cm = night[f"cm_after_store_{suf}_per_order"]
    n_tot = night[f"total_cm_after_store_{suf}"]
    d_cm = day[f"cm_after_store_{suf}_per_order"]
    n_pre = night[f"cm_before_store_{suf}_per_order"]

    st.error(
        f"**Conclusion ({opt_short}) — Are late-night orders margin-positive? NO.** "
        f"Night orders lose **{fmt_inr(n_cm, signed=True)}/order** ({fmt_inr(n_tot, signed=True)} total across 8 weeks) "
        f"vs. Day **+{fmt_inr(d_cm)}/order**. Night earns **{fmt_inr(n_pre, signed=True)}/order before store cost**, "
        f"but actual density (`{ue['breakeven_by_city'][-3]['actual_orders_per_store_night']:.2f}` orders/store-night) "
        f"trails the **{ue['breakeven_by_city'][-3][f'breakeven_orders_opt_{suf}']}** break-even target needed to cover `₹{float(cost_sheet['night_store_cost_per_store_per_night_inr']):,.0f}/store-night`."
    )

    # Night vs Day Waterfall
    st.markdown("### 1. Night vs. Day Per-Order Unit Economics Waterfall")
    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    gm_pct = int(round(100 * gm_rate))
    cogs_pct = 100 - gm_pct

    fig_wf = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=(
            f"Night (00–04 IST) — CM: {fmt_inr(n_cm, signed=True)}/ord ({opt_short})",
            f"Day (06–24 IST) — CM: {fmt_inr(d_cm, signed=True)}/ord ({opt_short})",
        ),
        horizontal_spacing=0.08,
    )
    for col_idx, dp in enumerate([night, day], start=1):
        cogs = round((dp["gmv_per_order"] - dp["discount_per_order"]) - dp["gross_margin_22pct_per_order"], 2)
        refund_adj = round(dp[f"cm_before_store_{suf}_per_order"] - dp["cm_before_store_a_per_order"], 2)
        labels = [
            "GMV",
            "Discount",
            f"COGS ({cogs_pct}%)",
            f"{gm_pct}% Gross Margin",
            "Delivery Fee",
            "Net Revenue",
            "Rider Cost",
            "Packaging",
        ]
        measures = ["absolute", "relative", "relative", "total", "relative", "total", "relative", "relative"]
        vals = [
            dp["gmv_per_order"],
            -dp["discount_per_order"],
            -cogs,
            0.0,
            dp["delivery_fee_per_order"],
            0.0,
            -dp["rider_cost_per_order"],
            -dp["packaging_cost_per_order"],
        ]
        if refund_opt != "A":
            labels.append(f"Refund Adj ({refund_opt})")
            measures.append("relative")
            vals.append(refund_adj)
        labels.extend(["Night Store Cost", "Contribution Margin"])
        measures.extend(["relative", "total"])
        vals.extend([-dp["night_store_cost_per_order"], 0.0])

        fig_wf.add_trace(
            go.Waterfall(
                x=labels,
                y=vals,
                measure=measures,
                connector=dict(line=dict(color="#CBD5E1")),
                increasing=dict(marker=dict(color="#15803D")),
                decreasing=dict(marker=dict(color="#DC2626")),
                totals=dict(marker=dict(color="#1D4ED8")),
            ),
            row=1,
            col=col_idx,
        )
    fig_wf.update_layout(template="plotly_white", height=420, showlegend=False)
    st.plotly_chart(fig_wf, width="stretch")

    # Hour Band x City Heatmap
    st.markdown(f"### 2. Contribution Margin / Order by Hour Band × City ({opt_short})")
    hb_df = pd.DataFrame(ue["hour_band_by_city"])
    piv = (
        hb_df[hb_df["city"] != "ALL"]
        .pivot(index="hour_band", columns="city", values=f"cm_after_store_{suf}")
        .reindex(list(ALL_HOUR_BANDS))
    )
    fig_hm = go.Figure(
        data=go.Heatmap(
            z=piv.values,
            x=piv.columns.tolist(),
            y=piv.index.tolist(),
            colorscale="RdYlGn",
            zmid=0.0,
            text=[[fmt_inr(v, signed=True) for v in row] for row in piv.values],
            texttemplate="%{text}",
        )
    )
    fig_hm.update_layout(
        title=f"Contribution Margin / Order (₹) — All Daytime Bands Positive (Yes), Night 00-04 Negative Everywhere (No)",
        template="plotly_white",
        height=320,
    )
    st.plotly_chart(fig_hm, width="stretch")

    # Break-Even by City
    st.markdown(f"### 3. Break-Even Orders per Store-Night by City ({opt_short})")
    be_df = pd.DataFrame(ue["breakeven_by_city"])
    be_cities = be_df[be_df["city"] != "ALL"]
    fig_be = go.Figure()
    actual_by_city = be_cities[be_cities["fee_regime"] == "blended"]
    fig_be.add_trace(
        go.Bar(
            x=actual_by_city["city"],
            y=actual_by_city["actual_orders_per_store_night"],
            name="Actual Orders / Store-Night",
            marker_color="#0F172A",
        )
    )
    for regime, lbl, col in [
        ("blended", "Break-Even (Blended)", "#1D4ED8"),
        ("control", "Break-Even (Control ₹25 Fee)", "#0F766E"),
        ("free_delivery", "Break-Even (Free Delivery ₹0)", "#DC2626"),
    ]:
        sub_r = be_cities[be_cities["fee_regime"] == regime]
        fig_be.add_trace(
            go.Bar(
                x=sub_r["city"],
                y=sub_r[f"breakeven_orders_opt_{suf}_num"],
                name=lbl,
                marker_color=col,
            )
        )
    fig_be.update_layout(
        barmode="group",
        yaxis_title="Orders / Store-Night",
        template="plotly_white",
        height=350,
        legend=dict(orientation="h", y=-0.22),
    )
    st.plotly_chart(fig_be, width="stretch")

    with st.expander("View Break-Even Table & Basket-Size ('not achievable' on <₹300)"):
        st.caption(
            "**[ASSUMPTION — NOT A FINDING]:** Mechanical break-even delivery fee holds order volume constant "
            "and explicitly **ignores lost demand** from raising fees. Whenever margin before store cost `<= 0`, "
            "break-even is reported as **`not achievable`**."
        )
        show_be = be_df[
            [
                "city",
                "fee_regime",
                "actual_orders_per_store_night",
                f"cm_before_store_{suf}",
                f"breakeven_orders_opt_{suf}",
                "assumption_breakeven_fee_opt_a_ignores_lost_demand",
            ]
        ].rename(
            columns={
                "actual_orders_per_store_night": "Actual Ord/SN",
                f"cm_before_store_{suf}": f"Pre-Store CM ({opt_short})",
                f"breakeven_orders_opt_{suf}": f"Break-Even Ord/SN ({opt_short})",
                "assumption_breakeven_fee_opt_a_ignores_lost_demand": "Break-Even Fee Opt A [ASSUMPTION: ignores lost demand]",
            }
        )
        st.dataframe(show_be, width="stretch", hide_index=True)

        bask_df = pd.DataFrame(ue["by_gmv_bucket_night"])[
            [
                "gmv_bucket",
                "night_orders",
                "share_pct",
                "avg_gmv",
                "cm_before_store_a",
                "cm_after_store_a",
                "breakeven_orders_opt_a",
                "breakeven_orders_opt_b",
            ]
        ]
        st.markdown("**Night Basket-Size Economics (`<₹300` is negative before store cost → `not achievable`):**")
        st.dataframe(bask_df, width="stretch", hide_index=True)

    # Precomputed Scenarios Table ONLY (Requirement 6: skip interactive simulator)
    st.markdown("### 4. Precomputed Counterfactual Scenarios (`S0`–`S8` & `S7_w15_16` — Precomputed Table Only)")
    st.warning(
        "**Findings vs. Assumptions Discipline:** Only `S0` (baseline), `S5a`/`S6a` (literal flat `₹2,300` shift cost), "
        "and `S7` (8-week average RCT scaling) avoid recapture/extrapolation assumptions. "
        "**Every demand-recapture rate (including `0%` in `S1`–`S3` and `S8`), pro-rata hourly savings (`S5b`/`S6b`), "
        "and `S7_w15_16` (extrapolating Weeks 15–16 forward) are explicitly labeled `[ASSUMPTION]`.** "
        "**`S8` was chosen post-hoc after inspecting city results** and is positive ONLY under Options A & C (negative under Option B)."
    )

    sc_df = pd.DataFrame(ue["scenarios"])
    fig_sc = go.Figure(
        go.Bar(
            x=sc_df["scenario_code"],
            y=sc_df[f"cm_after_store_{suf}_total"] / 1e5,
            marker_color=["#15803D" if v > 0 else "#DC2626" for v in sc_df[f"cm_after_store_{suf}_total"]],
            text=[fmt_inr_compact(v, signed=True) for v in sc_df[f"cm_after_store_{suf}_total"]],
            textposition="outside",
        )
    )
    fig_sc.add_hline(y=0, line_color="#0F172A", line_width=1.2)
    fig_sc.update_layout(
        title=f"Projected 8-Week Total Night Contribution Margin by Precomputed Scenario ({opt_short})",
        yaxis_title="Total 8-Week Night CM (₹ Lakhs)",
        template="plotly_white",
        height=350,
    )
    st.plotly_chart(fig_sc, width="stretch")

    show_sc = sc_df[
        [
            "scenario_code",
            "scenario_name",
            "evidence_type",
            "retained_orders",
            "store_cost_saved_inr",
            "cm_after_store_a_total",
            "cm_after_store_a_delta",
            "cm_after_store_a_per_order",
            "cm_after_store_b_total",
            "cm_after_store_c_total",
        ]
    ].rename(
        columns={
            "scenario_code": "Code",
            "scenario_name": "Scenario",
            "evidence_type": "Basis (Finding vs Assumption)",
            "retained_orders": "Orders",
            "store_cost_saved_inr": "Store Cost Saved (₹)",
            "cm_after_store_a_total": "New Total CM (A)",
            "cm_after_store_a_delta": "Delta vs S0 (A)",
            "cm_after_store_a_per_order": "CM/Ord (A)",
            "cm_after_store_b_total": "New Total CM (B)",
            "cm_after_store_c_total": "New Total CM (C)",
        }
    )
    st.dataframe(show_sc, width="stretch", hide_index=True)


# ---------------------------------------------------------------------------
# Tab 4: Free-Delivery Experiment, Novelty & 24-Hour Cannibalisation (Full Sample)
# ---------------------------------------------------------------------------
def render_tab_experiment(exp: dict[str, Any]) -> None:
    st.subheader("Free-Delivery Experiment, Novelty Decay & 24-Hour Cannibalisation")
    st.info(
        "**Statistical Results Notice — Full Sample (Unaffected by Sidebar Filters):** "
        "All randomized experiment estimates, confidence intervals, p-values, randomisation SMDs, "
        "clustered novelty interaction regressions, and 24-hour cannibalisation tests below are computed "
        f"on the complete **`{exp['meta']['assigned_users_total']:,}`-user randomized sample (Weeks 9–16)** "
        "and are **unaffected by sidebar filters**."
    )

    core = exp["core_night"]
    rand = exp["randomisation"]
    nov = exp["novelty"]
    can = exp["cannibalisation_24h"]
    sub = exp["exploratory_subgroups"]

    # 1. Core 5-row Night Orders Table
    st.markdown("### 1. Core Night Orders Table (Since Launch, Weeks 9–16)")
    st.caption(
        "Conversion, Orders/assigned user, and Variable margin/assigned user are **ITT** across all `42,000` assigned users. "
        "**AOV and Variable margin/order are explicitly conditional on ordering** (`29,343` night orders; SEs clustered by `customer_id`)."
    )
    core_display = []
    for r in core["core_rows"]:
        u = r["unit"]
        fmt_u = (
            (lambda v, s=False: f"{v:+.2f} pp" if s else f"{v:.2f}%")
            if u == "pct"
            else (
                (lambda v, s=False: fmt_inr(v, signed=s))
                if u == "inr"
                else (lambda v, s=False: f"{v:+.4f}" if s else f"{v:.4f}")
            )
        )
        core_display.append(
            {
                "Metric": r["metric_label"],
                "free_delivery (₹0)": fmt_u(r["mean_t"]),
                "control (₹25)": fmt_u(r["mean_c"]),
                "Difference (T − C)": fmt_u(r["diff"], True),
                "% Lift": f"{r['pct_lift']:+.2f}%",
                "95% CI (Diff)": f"[{fmt_u(r['ci_diff_low'], True)}, {fmt_u(r['ci_diff_high'], True)}]",
                "95% CI (% Lift)": f"[{r['ci_pct_low']:+.2f}%, {r['ci_pct_high']:+.2f}%]",
                "p-value": fmt_p(r["p_value"]),
            }
        )
    st.dataframe(pd.DataFrame(core_display), width="stretch", hide_index=True)

    with st.expander("D9 Options B & C Sensitivities & Allocation-Dependent View"):
        core_by_key = {r["metric_key"]: r for r in core["core_rows"]}
        sens_by_key = {r["metric_key"]: r for r in core["sensitivities"]}
        alloc_u = sens_by_key["night_alloc_cm_per_assigned_user_a"]
        pol_u = core_by_key["night_var_cm_per_assigned_user_a"]
        sn_rate = float(exp["meta"]["cost_sheet"]["night_store_cost_per_store_per_night_inr"])
        st.caption(
            f"**Allocation-dependent view (`{fmt_inr(alloc_u['diff'], signed=True)}/assigned user`, "
            f"`95% CI: [{fmt_inr(alloc_u['ci_diff_low'], signed=True)}, {fmt_inr(alloc_u['ci_diff_high'], signed=True)}]`):** "
            f"NOT the policy effect because fixed `₹{sn_rate:,.0f}/store-night` cost does not vary with treatment; "
            f"per-order allocation mechanically shifts `{fmt_inr(alloc_u['diff'] - pol_u['diff'], signed=True)}/user` of unchanged fixed store cost onto `free_delivery`."
        )
        sens_rows = [
            {
                "Metric / Sensitivity": r["metric_label"],
                "free_delivery": fmt_inr(r["mean_t"]) if r["unit"] == "inr" else f"{r['mean_t']:.4f}",
                "control": fmt_inr(r["mean_c"]) if r["unit"] == "inr" else f"{r['mean_c']:.4f}",
                "Diff (T − C)": fmt_inr(r["diff"], signed=True) if r["unit"] == "inr" else f"{r['diff']:+.4f}",
                "p-value": fmt_p(r["p_value"]),
            }
            for r in core["sensitivities"]
        ]
        st.dataframe(pd.DataFrame(sens_rows), width="stretch", hide_index=True)

    # 2. Novelty Decay
    st.markdown("### 2. Novelty Decay: Weekly Lift, Clustered `treatment × week` Tests & First 2w vs. Last 2w")
    wk_df = pd.DataFrame(nov["weekly_rows"])
    lin_ord = nov["interaction_tests"]["night_orders"]["linear_interaction"]
    cat_ord = nov["interaction_tests"]["night_orders"]["categorical_joint_wald"]
    fvl_ord = next(r for r in nov["first_vs_last_2w"] if r["metric_key"] == "night_orders")
    fvl_cm = next(r for r in nov["first_vs_last_2w"] if r["metric_key"] == "night_var_cm_a")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Week 9 Order Lift", f"{wk_df.iloc[0]['orders_pct_lift']:+.2f}%", f"p = {fmt_p(wk_df.iloc[0]['orders_p_value'])}", delta_color="off")
    m2.metric("Week 16 Order Lift", f"{wk_df.iloc[-1]['orders_pct_lift']:+.2f}%", f"p = {fmt_p(wk_df.iloc[-1]['orders_p_value'])} (not dist. from 0)", delta_color="off")
    m3.metric("Clustered treat × week", f"{lin_ord['slope_per_week']:+.4f}/wk", f"Linear p={fmt_p(lin_ord['p_value'])} | Cat p={fmt_p(cat_ord['p_value'])}", delta_color="off")
    m4.metric("First 2w vs Last 2w", f"{fvl_ord['pct_of_initial_diff_retained']:.1f}% retained", f"2w Var CM: {fmt_inr(fvl_cm['first_2w_w9_10']['diff'], True)} → {fmt_inr(fvl_cm['last_2w_w15_16']['diff'], True)}", delta_color="off")

    fig_nov = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=(
            "Weekly Night Orders / Assigned User (ITT)",
            "Weekly % Lift with 95% CI (W16 Not Distinguishable from Zero)",
        ),
        horizontal_spacing=0.1,
    )
    fig_nov.add_trace(
        go.Scatter(x=[f"W{w}" for w in wk_df["week_num"]], y=wk_df["orders_mean_t"], name="free_delivery (₹0)", mode="lines+markers", line=dict(color="#1D4ED8", width=2.8)),
        row=1,
        col=1,
    )
    fig_nov.add_trace(
        go.Scatter(x=[f"W{w}" for w in wk_df["week_num"]], y=wk_df["orders_mean_c"], name="control (₹25)", mode="lines+markers", line=dict(color="#64748B", width=2.4, dash="dash")),
        row=1,
        col=1,
    )
    fig_nov.add_trace(
        go.Scatter(
            x=[f"W{w}" for w in wk_df["week_num"]],
            y=wk_df["orders_pct_lift"],
            name="Weekly % Lift (95% CI)",
            mode="lines+markers",
            line=dict(color="#DC2626", width=2.8),
            error_y=dict(
                type="data",
                symmetric=False,
                array=(wk_df["orders_pct_ci_high"] - wk_df["orders_pct_lift"]).tolist(),
                arrayminus=(wk_df["orders_pct_lift"] - wk_df["orders_pct_ci_low"]).tolist(),
            ),
        ),
        row=1,
        col=2,
    )
    fig_nov.add_hline(y=0, line_dash="dot", line_color="#0F172A", row=1, col=2)
    fig_nov.update_layout(template="plotly_white", height=360, legend=dict(orientation="h", y=-0.22))
    st.plotly_chart(fig_nov, width="stretch")

    # S7 vs S7_w15_16 sensitivity callout
    s7s = nov["s7_w15_16_sensitivity"]
    s7_tbl = pd.DataFrame(
        [
            {"Scenario": "S7 (Phase 4 — 8-week avg)", "Basis": "Causal RCT (8-week average W9–16)", "FD Order Drop %": s7s["s7_8w_avg"]["fd_order_drop_pct"], "P&L Recovery Opt A": s7s["s7_8w_avg"]["delta_cm_a_vs_own_baseline"], "New Total CM (Opt A)": s7s["s7_8w_avg"]["new_cm_a"], "New Total CM (Opt B)": s7s["s7_8w_avg"]["new_cm_b"]},
            {"Scenario": "S7_w15_16 (2-week observed)", "Basis": "Observed W15–16 window (224 store-nights)", "FD Order Drop %": s7s["s7_w15_16_2w_observed"]["fd_order_drop_pct"], "P&L Recovery Opt A": s7s["s7_w15_16_2w_observed"]["delta_cm_a_vs_own_baseline"], "New Total CM (Opt A)": s7s["s7_w15_16_2w_observed"]["new_cm_a"], "New Total CM (Opt B)": s7s["s7_w15_16_2w_observed"]["new_cm_b"]},
            {"Scenario": "S7_w15_16 (8-week x4 run rate)", "Basis": "[ASSUMPTION ABOUT THE FUTURE] W15–16 rates x4", "FD Order Drop %": s7s["s7_w15_16_8w_run_rate"]["fd_order_drop_pct"], "P&L Recovery Opt A": s7s["s7_w15_16_8w_run_rate"]["delta_cm_a_vs_own_baseline"], "New Total CM (Opt A)": s7s["s7_w15_16_8w_run_rate"]["new_cm_a"], "New Total CM (Opt B)": s7s["s7_w15_16_8w_run_rate"]["new_cm_b"]},
        ]
    )
    with st.expander("Phase 4 S7 vs. Weeks 15–16 Sensitivity ([ASSUMPTION ABOUT THE FUTURE])"):
        st.dataframe(s7_tbl, width="stretch", hide_index=True)

    # 3. 24-Hour Cannibalisation
    st.markdown("### 3. 24-Hour Cannibalisation Analysis (Unadjusted ITT vs. CUPED)")
    csum = can["summary"]
    st.caption(
        f"No daytime cannibalisation was detected (Day orders diff `{csum['day_orders_diff']:+.4f}`, `p = {fmt_p(csum['day_orders_p_value'])}`). "
        f"Unadjusted ITT 95% CI rules out cannibalisation above `{csum['worst_case_cannibalisation_pct_unadj_ci_low']:.1f}%`; "
        f"ruling out cannibalisation above **`{csum['worst_case_cannibalisation_pct_cuped_ci_low']:.1f}%` applies to the CUPED-adjusted estimate only**. "
        f"Total 24-hour variable CM remains significantly negative across all three refund options (`{fmt_inr(csum['total_24h_var_cm_a_diff'], True)}` Opt A unadj, `p = {fmt_p(csum['total_24h_var_cm_a_p_value'])}`; CUPED `{fmt_inr(csum['total_24h_var_cm_a_cuped_diff'], True)}`, `p = {fmt_p(csum['total_24h_var_cm_a_cuped_p_value'])}`)."
    )
    est_mode = st.radio(
        "Cannibalisation Estimator",
        options=["Unadjusted ITT", "CUPED Covariate-Adjusted"],
        horizontal=True,
        key="exp_cannib_mode",
    )
    is_cuped = est_mode == "CUPED Covariate-Adjusted"
    diff_k = "adj_diff" if is_cuped else "diff"
    lo_k = "adj_ci_low" if is_cuped else "ci_diff_low"
    hi_k = "adj_ci_high" if is_cuped else "ci_diff_high"

    by_col = {r["column"]: r for r in can["rows"]}
    ord_keys = [
        ("night_orders", "Night (00-04)"),
        ("day_orders_04_08", "Day 04-08"),
        ("day_orders_08_12", "Day 08-12"),
        ("day_orders_12_16", "Day 12-16"),
        ("day_orders_16_20", "Day 16-20"),
        ("day_orders_20_24", "Day 20-24"),
        ("day_orders", "Day TOTAL"),
        ("total_orders", "Total 24h"),
    ]
    cm_keys = [
        ("night_var_cm_a", "Night CM (A)"),
        ("day_var_cm_a", "Day CM (A)"),
        ("total_var_cm_a", "Total 24h CM (A)"),
        ("total_var_cm_b", "Total 24h CM (B)"),
        ("total_var_cm_c", "Total 24h CM (C)"),
    ]
    fig_can = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=(f"Orders / User ({est_mode}, 95% CI)", f"Variable CM / User ({est_mode}, ₹, 95% CI)"),
        horizontal_spacing=0.14,
    )
    fig_can.add_trace(
        go.Bar(
            x=[lbl for _, lbl in ord_keys],
            y=[by_col[k][diff_k] for k, _ in ord_keys],
            error_y=dict(type="data", array=[by_col[k][hi_k] - by_col[k][diff_k] for k, _ in ord_keys]),
            marker_color=["#1D4ED8", "#94A3B8", "#94A3B8", "#94A3B8", "#94A3B8", "#94A3B8", "#475569", "#0F766E"],
            showlegend=False,
        ),
        row=1,
        col=1,
    )
    fig_can.add_trace(
        go.Bar(
            x=[lbl for _, lbl in cm_keys],
            y=[by_col[k][diff_k] for k, _ in cm_keys],
            error_y=dict(type="data", array=[by_col[k][hi_k] - by_col[k][diff_k] for k, _ in cm_keys]),
            marker_color=["#DC2626", "#64748B", "#991B1B", "#7F1D1D", "#B91C1C"],
            showlegend=False,
        ),
        row=1,
        col=2,
    )
    fig_can.add_hline(y=0, line_color="#0F172A", line_width=1)
    fig_can.update_layout(template="plotly_white", height=350)
    st.plotly_chart(fig_can, width="stretch")

    # 4. Randomisation Balance (SMDs As Found)
    st.markdown("### 4. Randomisation & Balance Checks (SMDs Reported As Found)")
    rsum = rand["summary"]
    srm = rand["srm"]
    st.warning(
        f"**As-Found Balance Verdict:** SRM (`{srm['n_free_delivery']:,}` vs `{srm['n_control']:,}`, `p = {fmt_p(srm['chi2_p_value'])}`) "
        f"and delivery-fee compliance (`{rand['compliance']['night_fee_violations']}` violations) are clean, and all `{rsum['covariates_checked']}` "
        f"covariates have `|SMD| < 0.05` (`max |SMD| = {rsum['max_abs_smd']:.4f}`). **However, balance does NOT cleanly pass hypothesis testing:** "
        f"`{rsum['count_p_lt_0_05']}` covariates differ at `p < 0.01` (`pre_active`, `tenure_days_at_launch`) and the omnibus joint F-test rejects strict random balance "
        f"(`F = {rsum['omnibus_f_stat']:.3f}`, `p = {fmt_p(rsum['omnibus_p_value'])}`). CUPED adjustment moves night variable CM by `< ₹0.02/user` (`{fmt_inr(core['core_rows'][4]['diff'], signed=True)}` → `{fmt_inr(core['cuped_core']['night_var_cm_per_assigned_user_a']['adj_diff'], signed=True)}`)."
    )
    bal_df = pd.DataFrame(rand["balance_rows"])
    fig_smd = go.Figure(
        go.Scatter(
            x=bal_df["smd"],
            y=bal_df["label"],
            mode="markers",
            marker=dict(
                size=10,
                color=["#DC2626" if p < 0.05 else "#1D4ED8" for p in bal_df["p_value"]],
            ),
            text=[f"SMD={s:+.4f}, p={fmt_p(p)}" for s, p in zip(bal_df["smd"], bal_df["p_value"])],
            hoverinfo="text+y",
        )
    )
    fig_smd.add_vline(x=0, line_color="#0F172A", line_width=1)
    fig_smd.add_vline(x=-0.05, line_color="#94A3B8", line_dash="dash")
    fig_smd.add_vline(x=0.05, line_color="#94A3B8", line_dash="dash")
    fig_smd.update_layout(
        title="Baseline Covariate SMDs (Red = p < 0.05; Dashed Lines = ±0.05)",
        xaxis=dict(title="Standardised Mean Difference (SMD)", range=[-0.065, 0.065]),
        template="plotly_white",
        height=370,
    )
    st.plotly_chart(fig_smd, width="stretch")

    # 5. Exploratory Subgroups
    with st.expander("Exploratory Subgroup Heterogeneity (EXPLORATORY — Not Confirmatory)"):
        st.caption(
            "**EXPLORATORY:** None of the three joint `treatment × subgroup` interaction F-tests is significant at `α = 0.05` "
            f"(City orders `p = {fmt_p(sub['interaction_tests']['city']['night_orders']['p_value'])}`, "
            f"Pre-launch tier `p = {fmt_p(sub['interaction_tests']['pre_activity_tier']['night_orders']['p_value'])}`, "
            f"Signup cohort `p = {fmt_p(sub['interaction_tests']['signup_cohort']['night_orders']['p_value'])}`), "
            "and every exploratory slice loses variable margin."
        )
        sub_df = pd.DataFrame(sub["rows"])[
            ["status_label", "dimension", "subgroup", "n_t", "n_c", "orders_diff", "orders_pct_lift", "orders_p_holm", "var_cm_a_diff", "var_cm_a_p_holm"]
        ]
        st.dataframe(sub_df, width="stretch", hide_index=True)

    # 6. Plain-English Verdict & Ways Result Could Be Wrong
    core_by_key = {r["metric_key"]: r for r in core["core_rows"]}
    c_conv = core_by_key["night_conversion_pct"]
    c_vmu = core_by_key["night_var_cm_per_assigned_user_a"]
    sn_rate = float(exp["meta"]["cost_sheet"]["night_store_cost_per_store_per_night_inr"])
    st.markdown("### 5. Plain-English Verdict & Ways This Result Could Be Wrong")
    st.error(
        "**Plain-English Verdict — End the free-delivery night subsidy.** "
        f"(1) **No conversion effect was detected** (`{c_conv['diff']:+.2f} pp`, `p = {fmt_p(c_conv['p_value'])}`). "
        f"(2) **The order lift faded sharply** from `{wk_df.iloc[0]['orders_pct_lift']:+.1f}%` in Week 9 to `{wk_df.iloc[-1]['orders_pct_lift']:+.2f}%` (`p = {fmt_p(wk_df.iloc[-1]['orders_p_value'])}`) in Week 16 — **not distinguishable from zero** (clustered `treat × week` `p = {fmt_p(lin_ord['p_value'])}`). "
        f"(3) **Night variable margin dropped `{fmt_inr(c_vmu['diff'], signed=True)}/assigned user`** (`95% CI: [{fmt_inr(c_vmu['ci_diff_low'], signed=True)}, {fmt_inr(c_vmu['ci_diff_high'], signed=True)}]`) and worsened to `{fmt_inr(fvl_cm['last_2w_w15_16']['diff'], signed=True)}/user` per 2 weeks by Weeks 15–16. "
        f"(4) **Total 24-hour variable profit remained negative** (`{fmt_inr(csum['total_24h_var_cm_a_diff'], signed=True)}/user` Opt A unadj, `{fmt_inr(csum['total_24h_var_cm_a_cuped_diff'], signed=True)}` CUPED) across all three refund options."
    )
    with st.expander("7 Ways This Result Could Be Wrong (Limitations & Threats to Validity)"):
        st.markdown(
            f"1. **Detected baseline imbalance (`pre_active`, `tenure`, omnibus `p = {fmt_p(rsum['omnibus_p_value'])}`):** CUPED controls for observed covariates, but unobserved imbalance cannot be ruled out.\n"
            "2. **Shared-marketplace interference (SUTVA):** Both arms share 16 dark stores and 240 riders; early treatment volume could have congested control deliveries.\n"
            "3. **Novelty vs. seasonal confounding:** 8-week Oct–Nov window could reflect time-varying elasticity alongside novelty fatigue.\n"
            "4. **Post-removal backlash is untested:** Comparing always-₹0 vs. always-₹25 does not directly measure churn when removing an existing perk.\n"
            "5. **Conditional-on-ordering selection bias:** AOV and margin/order mix causal basket effects with buyer/frequency composition.\n"
            f"6. **Fixed-cost step functions & unmeasured support costs:** Linear rider cost and flat `₹{sn_rate:,.0f}` store shift cost ignore step changes and support overhead.\n"
            "7. **8-week horizon & RCT scope:** Cannot measure 6–12 month LTV, and tests `₹0 vs ₹25` given Night Owl exists rather than launching Night Owl itself."
        )


# ---------------------------------------------------------------------------
# Tab 5: 12 Business Questions & Data Quality (Full Sample)
# ---------------------------------------------------------------------------
def render_tab_questions(
    answers_table: pd.DataFrame,
    cleaning_audit: dict[str, Any],
    sql_texts: dict[str, str],
) -> None:
    st.subheader("All 12 Business Questions & Data Quality Audit")
    st.info(
        "**Full Cleaned / Raw-Audit Sample — Unaffected by Sidebar Filters:** "
        "All 12 answers match `docs/answers_12_questions.md` verbatim from `data/raw/questions.md`."
    )

    show_q = answers_table[["q_num", "question_verbatim", "headline_answer", "sensitivities_or_alternatives", "flags_and_notes"]].rename(
        columns={
            "q_num": "#",
            "question_verbatim": "Question (Verbatim)",
            "headline_answer": "Headline Answer",
            "sensitivities_or_alternatives": "Sensitivities / Alternatives",
            "flags_and_notes": "Flags & Notes",
        }
    )
    st.dataframe(show_q, width="stretch", hide_index=True, height=450)

    st.markdown("### Inspect Exact SQL Query")
    q_labels = [f"Q{int(r.q_num)}: {r.main_sql_file}" for r in answers_table.itertuples()]
    sel_q = st.selectbox("Select question SQL", options=q_labels, index=5, key="q_sql_sel")
    sel_idx = q_labels.index(sel_q)
    main_sql = str(answers_table.iloc[sel_idx]["main_sql_file"])
    fallback_sql = answers_table.iloc[sel_idx]["fallback_sql_file"]
    if main_sql in sql_texts:
        st.code(sql_texts[main_sql], language="sql")
    if isinstance(fallback_sql, str) and fallback_sql in sql_texts:
        with st.expander(f"Fallback query when data/raw is absent ({fallback_sql})"):
            st.code(sql_texts[fallback_sql], language="sql")

    st.markdown("### Data Quality Cleaning Funnel (Phase 2 Audit)")
    ia = cleaning_audit["issues_audit"]
    funnel_df = pd.DataFrame(
        [
            {"Step": "1. Raw orders.csv rows", "Rows": ia["raw_total_rows"], "Note": f"{ia['raw_utc_rows']:,} UTC legacy_pos rows converted to IST (0 mismatches)"},
            {"Step": "2. After deduplication on order_id (D1)", "Rows": ia["raw_total_rows"] - ia["duplicates_removed_total"], "Note": f"Removed {ia['duplicates_removed_total']:,} duplicate rows (alt: 3,685 non-test / 3,461 delivered non-test)"},
            {"Step": "3. After removing test orders (D2)", "Rows": ia["raw_total_rows"] - ia["duplicates_removed_total"] - ia["unique_test_orders_removed"], "Note": f"Removed {ia['unique_test_orders_removed']:,} unique is_test=True orders"},
            {"Step": "4. Final cleaned DELIVERED orders (Q1)", "Rows": ia["clean_status_counts"]["DELIVERED"], "Note": f"Excludes {ia['clean_status_counts']['CANCELLED']:,} CANCELLED; attaches {ia['clean_status_counts']['REFUNDED']:,} linked -R refunds to parent order IST timestamp (D5)"},
        ]
    )
    st.dataframe(funnel_df, width="stretch", hide_index=True)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------
def main() -> None:
    st.set_page_config(
        page_title="Zippto Night Owl — Analytics Dashboard",
        page_icon="🦉",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    artifacts = get_static_artifacts()
    cities, hour_bands, weeks, exp_groups, refund_opt = render_sidebar(artifacts["cost_sheet"])

    st.title("Zippto Night Owl — Profitability & Experiment Dashboard")
    st.caption(
        "Are late-night orders (00:00–03:59 IST) making or losing money? "
        "Code-backed on `data/processed/` (zero `data/raw/` dependency)."
    )

    tabs = st.tabs(
        [
            "1. Overview",
            "2. Drill-Down (City > Store > Hour > Orders)",
            "3. Unit Economics & Scenarios",
            "4. Experiment & Novelty",
            "5. 12 Questions & Data Quality",
        ]
    )

    with tabs[0]:
        render_tab_overview(cities, hour_bands, weeks, exp_groups, refund_opt, artifacts["cost_sheet"])
    with tabs[1]:
        render_tab_drilldown(cities, hour_bands, weeks, exp_groups, refund_opt)
    with tabs[2]:
        render_tab_unit_economics(artifacts["unit_economics"], artifacts["cost_sheet"], refund_opt)
    with tabs[3]:
        render_tab_experiment(artifacts["experiment_deep_dive"])
    with tabs[4]:
        render_tab_questions(artifacts["answers_table"], artifacts["cleaning_audit"], artifacts["sql_texts"])


if __name__ == "__main__":
    main()
