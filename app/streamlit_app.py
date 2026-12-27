"""Zippto Night Owl — Executive Decision Dashboard (Studio Editorial Frontend).

Backend contract unchanged: reads strictly from app/data_loader.py -> data/processed/
and outputs/ (ZERO dependency on data/raw/). Preserves every existing filter, drill-down,
KPI, precomputed scenario table, statistical readout, and verbatim Q1-Q12 SQL view.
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
# Studio palette (matches .streamlit/config.toml: warm paper + stone + terracotta)
# ---------------------------------------------------------------------------
COL_ACCENT = "#B9380E"     # High-contrast burnt terracotta (Night / loss / primary)
COL_ACCENT_SOFT = "#D96B43"
COL_PINE = "#1E6B47"       # Muted pine (positive margin / benchmark)
COL_INK = "#1C1917"        # Primary espresso charcoal ink
COL_SLATE = "#6B655E"      # Muted slate (Day / control / secondary)
COL_STONE = "#C4BCAE"      # Soft stone (neutral bars / baseline)
COL_GRID = "#E7DFD2"       # Subtle chart hairlines
COL_OCHRE = "#A16207"      # Muted ochre (secondary metric line)
FONT_UI = "Instrument Sans, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"


def style_studio_fig(fig: go.Figure, height: int = 340, **layout_kwargs: Any) -> go.Figure:
    """Apply consistent studio editorial styling with transparent surface integration."""
    base_layout: dict[str, Any] = dict(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT_UI, color=COL_INK, size=12),
        title_font=dict(family=FONT_UI, color=COL_INK, size=14),
        height=height,
        margin=dict(l=12, r=16, t=42, b=36),
        hoverlabel=dict(bgcolor="#FBF9F4", bordercolor="#DFD6C7", font=dict(color=COL_INK, family=FONT_UI)),
    )
    base_layout.update(layout_kwargs)
    fig.update_layout(**base_layout)
    fig.update_xaxes(showgrid=False, linecolor="#D4C9B8", zerolinecolor="#D4C9B8")
    fig.update_yaxes(gridcolor=COL_GRID, zerolinecolor="#B8AEA0", linecolor="#D4C9B8")
    return fig


# ---------------------------------------------------------------------------
# Cached wrappers (unchanged backend calls; fast on Streamlit Cloud)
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
# Session-state initialization & safe filter callbacks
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


def _apply_all_data_preset() -> None:
    st.session_state["flt_cities"] = list(ALL_CITIES)
    st.session_state["flt_hour_bands"] = list(ALL_HOUR_BANDS)
    st.session_state["flt_weeks"] = list(ALL_WEEKS)
    st.session_state["flt_exp_groups"] = list(ALL_EXPERIMENT_GROUPS)


def _apply_night_since_launch_preset() -> None:
    st.session_state["flt_cities"] = list(ALL_CITIES)
    st.session_state["flt_hour_bands"] = ["00-04"]
    st.session_state["flt_weeks"] = list(range(9, 17))
    st.session_state["flt_exp_groups"] = list(ALL_EXPERIMENT_GROUPS)


# ---------------------------------------------------------------------------
# Sidebar: restrained filter rail (all existing keys preserved)
# ---------------------------------------------------------------------------
def render_sidebar(
    cost_sheet: dict[str, Any],
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[int, ...], tuple[str, ...], str]:
    init_filter_state()

    with st.sidebar:
        st.markdown("### Zippto Night Owl")
        st.caption("Slice filters apply to **Overview** and **Drill-Down** only.")

        pcol1, pcol2 = st.columns(2, gap="medium")
        pcol1.button(
            "All 16 weeks",
            icon=":material/restart_alt:",
            on_click=_apply_all_data_preset,
            width="stretch",
            key="sb_preset_all",
        )
        pcol2.button(
            "Night W9–16",
            icon=":material/dark_mode:",
            on_click=_apply_night_since_launch_preset,
            width="stretch",
            key="sb_preset_night",
        )

        cities = st.multiselect(
            "City",
            options=list(ALL_CITIES),
            key="flt_cities",
        )
        hour_bands = st.multiselect(
            "Hour band (IST — 00-04 is night)",
            options=list(ALL_HOUR_BANDS),
            key="flt_hour_bands",
        )
        weeks = st.multiselect(
            "Week (W1–8 pre-launch | W9–16 since launch)",
            options=list(ALL_WEEKS),
            key="flt_weeks",
        )
        exp_groups = st.multiselect(
            "Experiment group",
            options=list(ALL_EXPERIMENT_GROUPS),
            key="flt_exp_groups",
        )

        st.space("small")
        refund_opt = st.radio(
            "Refund-in-margin rule (D9)",
            options=["A", "B", "C"],
            format_func=lambda k: REFUND_OPTION_MAP[k]["label"],
            key="flt_refund_opt",
        )

        st.space("small")
        sn_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
        gm_pct = int(round(100 * float(cost_sheet["gross_margin_on_goods"])))
        pkg = float(cost_sheet["packaging_cost_per_order"])
        st.info(
            "- **Overview** and **Drill-Down** respond dynamically to all 4 filters.\n"
            "- **Unit Economics**, **Experiment**, and **12 Questions** remain on the full sample "
            "(unaffected by sidebar filters) for statistical integrity.\n\n"
            f"`cost_sheet.json`: {gm_pct}% goods margin · ₹{pkg:.0f} packaging · ₹{sn_cost:,.0f}/store-night.",
            title="Filter scope & cost basis",
            icon=":material/tune:",
        )

    return tuple(cities), tuple(hour_bands), tuple(weeks), tuple(exp_groups), refund_opt


# ---------------------------------------------------------------------------
# Editorial Masthead: logical argument (Audience -> Problem -> Walkthrough -> Proof -> Single CTA)
# ---------------------------------------------------------------------------
def render_editorial_masthead(
    artifacts: dict[str, Any],
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    weeks: tuple[int, ...],
    exp_groups: tuple[str, ...],
    refund_opt: str,
) -> None:
    ue = artifacts["unit_economics"]
    exp = artifacts["experiment_deep_dive"]
    cs = artifacts["cost_sheet"]
    suf = REFUND_OPTION_MAP[refund_opt]["ue_suffix"]
    opt_short = REFUND_OPTION_MAP[refund_opt]["short_label"]

    wf = {r["daypart"]: r for r in ue["waterfall_night_day"]}
    night = wf["Night"]
    be_all = next(r for r in ue["breakeven_by_city"] if r["city"] == "ALL" and r["fee_regime"] == "blended")
    core_by = {r["metric_key"]: r for r in exp["core_night"]["core_rows"]}
    w16 = exp["novelty"]["weekly_rows"][-1]
    sn_cost = float(cs["night_store_cost_per_store_per_night_inr"])

    # 1. Who it's for (eyebrow) + Editorial title
    st.caption(
        "FOR ZIPPTO'S CFO, CITY OPERATIONS LEADS, AND PRICING TEAM  ·  "
        "NIGHT OWL PROFITABILITY AUDIT (00:00–03:59 IST · WEEKS 1–16)"
    )
    st.title("Zippto Night Owl: late-night unit economics & fee experiment")

    # 2. Concrete problem (code-backed executive argument) + Single primary CTA
    n_cm = night[f"cm_after_store_{suf}_per_order"]
    n_tot = night[f"total_cm_after_store_{suf}"]
    be_target = be_all[f"breakeven_orders_opt_{suf}"]
    pol_diff = core_by["night_var_cm_per_assigned_user_a"]["diff"]

    st.markdown(
        f"Across its first 8 weeks (`{night['orders']:,}` delivered night orders, `896` store-nights), "
        f"Night Owl has a contribution margin of **{fmt_inr(n_cm, signed=True)}/order** "
        f"(**{fmt_inr(n_tot, signed=True)}** total under Option {refund_opt}) "
        f"because actual density (`{be_all['actual_orders_per_store_night']:.2f}` orders/store-night) trails the "
        f"`{be_target}` break-even needed to absorb `₹{sn_cost:,.0f}/store-night` fixed shift cost. "
        f"Meanwhile, the `free_delivery` subsidy has a policy effect of **{fmt_inr(pol_diff, signed=True)}/assigned user** "
        f"on night variable margin, while Week 16 order lift (`{w16['orders_pct_lift']:+.2f}%`, `p = {fmt_p(w16['orders_p_value'])}`) "
        "is not distinguishable from zero."
    )

    # 3. Proof strip (code-backed credibility facts)
    with st.container(horizontal=True, gap="small"):
        st.badge("316,981 cleaned delivered orders", icon=":material/inventory_2:", color="gray")
        st.badge(f"{exp['meta']['assigned_users_total']:,} RCT users", icon=":material/science:", color="gray")
        st.badge("896 enabled store-nights (0 empty)", icon=":material/storefront:", color="gray")
        st.badge("12 verbatim SQL queries", icon=":material/database:", color="gray")
        st.badge("Zero raw-data dependency", icon=":material/verified:", color="green")

    # 4. Single primary CTA + quiet reset + current filter status
    is_night_slice = (
        set(hour_bands) == {"00-04"}
        and set(weeks) == set(range(9, 17))
        and set(cities) == set(ALL_CITIES)
        and set(exp_groups) == set(ALL_EXPERIMENT_GROUPS)
    )
    with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
        st.button(
            "Inspect Night Owl since launch (W9–16)",
            type="primary",
            icon=":material/dark_mode:",
            on_click=_apply_night_since_launch_preset,
            disabled=is_night_slice,
            key="hero_cta_night",
        )
        st.button(
            "Reset to all 16 weeks",
            type="secondary",
            icon=":material/restart_alt:",
            on_click=_apply_all_data_preset,
            key="hero_reset_all",
        )
        st.caption(
            f"Active slice: **{len(cities)}/4** cities · **{len(hour_bands)}/6** hour bands · "
            f"**{len(weeks)}/16** weeks · **{len(exp_groups)}/2** arms · **{opt_short}**"
        )


def render_page_guide() -> None:
    """Bottom-of-page 3-card walkthrough summarizing how the 5 dashboard tabs fit together."""
    st.space("medium")
    st.divider()
    st.caption("DASHBOARD GUIDE  ·  HOW THE 6 TABS FIT TOGETHER")
    with st.grid(3, min_column_width=240, gap="small"):
        with st.card(
            "1. Slice operations & orders",
            icon=":material/analytics:",
            caption="Tabs 1–2 · Respond to sidebar filters",
        ):
            st.markdown(
                "Track all 6 KPIs and 16-week trends across cities, hour bands, and arms, then drill down "
                "`City → Store → Hour → Order list`."
            )
        with st.card(
            "2. Audit unit economics",
            icon=":material/account_balance:",
            caption="Tab 3 · Full since-launch sample",
        ):
            st.markdown(
                "Inspect the Night vs. Day waterfall, `<₹300` margin by fee arm, Mumbai post-fee density "
                "vs. break-even, and precomputed `S0–S8` scenarios."
            )
        with st.card(
            "3. Verify causality & SQL",
            icon=":material/fact_check:",
            caption="Tabs 4–6 · Full 42,000-user RCT + audit + bonus",
        ):
            st.markdown(
                "Review the 5-row RCT table, Week 9→16 novelty decay, 24-hour cannibalisation, as-found "
                "SMDs, all 12 verbatim DuckDB queries, and the Bonus tab (night users' day orders and a 4-week forecast)."
            )


# ---------------------------------------------------------------------------
# Tab 1: Overview (6 KPI Cards + Weekly Trends + Explicit Filter Definitions)
# ---------------------------------------------------------------------------
def render_tab_overview(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    weeks: tuple[int, ...],
    exp_groups: tuple[str, ...],
    refund_opt: str,
    cost_sheet: dict[str, Any],
) -> None:
    st.subheader("Overview — cleaned delivered orders & weekly trends", icon=":material/analytics:")
    kpis = get_overview_kpis(cities, hour_bands, weeks, exp_groups, refund_opt)
    opt_short = REFUND_OPTION_MAP[refund_opt]["short_label"]
    sn_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    if kpis["is_empty"]:
        st.warning(
            kpis["empty_reason"] or "No data matches the current filter selection.",
            title="No matching orders for current filter selection",
            icon=":material/filter_alt_off:",
        )
    else:
        if kpis["single_arm_filtered"] and kpis["night_orders"] > 0:
            itt_policy_diff = (
                get_static_artifacts()["experiment_deep_dive"]["core_night"]["core_rows"][4]["diff"]
            )
            st.warning(
                f"Filtering to one experiment arm (`{exp_groups[0]}`) with night orders included displays "
                f"each order's pro-rata share of the fixed `₹{sn_cost:,.0f}/store-night` shift cost "
                "(`night_store_cost_allocated`), which is **allocation-dependent** and not the causal "
                f"free-delivery policy effect (see the **Experiment** tab for `{fmt_inr(itt_policy_diff, signed=True)}/assigned user` before store cost).",
                title="Single-arm fixed-cost allocation caution",
                icon=":material/warning:",
            )

        # 6 Responsive Equal-Height KPI Cards (reflows 3 -> 2 -> 1 cleanly across desktop/tablet/mobile)
        with st.grid(3, min_column_width=240, gap="small"):
            st.metric(
                "Orders (Delivered)",
                f"{kpis['orders']:,}",
                f"Night {kpis['night_orders']:,} ({kpis['night_share_pct']:.1f}%) · Day {kpis['day_orders']:,}",
                delta_color="off",
                delta_arrow="off",
                icon=":material/receipt_long:",
                border=True,
                height="stretch",
            )
            st.metric(
                "GMV (Gross)",
                fmt_inr_compact(kpis["gross_gmv"]),
                f"Net {fmt_inr_compact(kpis['net_gmv'])} · Refunds {kpis['refund_rate_gmv_pct']:.2f}%",
                delta_color="off",
                delta_arrow="off",
                icon=":material/payments:",
                border=True,
                height="stretch",
            )
            st.metric(
                "AOV (Gross GMV / Order)",
                fmt_inr(kpis["aov"]),
                f"Total GMV {fmt_inr(kpis['gross_gmv'], decimals=0)}",
                delta_color="off",
                delta_arrow="off",
                icon=":material/shopping_bag:",
                border=True,
                height="stretch",
            )
            st.metric(
                f"Margin / Order ({opt_short})",
                fmt_inr(kpis["cm_per_order"], signed=True),
                f"Pre-store {fmt_inr(kpis['cm_before_store_per_order'], signed=True)} · Total {fmt_inr_compact(kpis['total_cm'], signed=True)}",
                delta_color="off",
                delta_arrow="off",
                icon=":material/trending_down:" if (kpis["cm_per_order"] or 0) < 0 else ":material/trending_up:",
                border=True,
                height="stretch",
            )
            st.metric(
                "Repeat Rate (Filtered Slice)",
                f"{kpis['repeat_rate_pct']:.2f}%",
                f"{kpis['repeat_customers']:,} of {kpis['unique_customers']:,} customers (≥2 orders)",
                delta_color="off",
                delta_arrow="off",
                icon=":material/repeat:",
                border=True,
                height="stretch",
            )
            st.metric(
                "On-Time %",
                f"{kpis['on_time_pct']:.2f}%",
                f"{kpis['on_time_orders']:,} on-time · Avg {kpis['avg_delivered_minutes']:.2f} min",
                delta_color="off",
                delta_arrow="off",
                icon=":material/schedule:",
                border=True,
                height="stretch",
            )

        # Weekly trends responding to all global filters
        wk_df = get_weekly_trends(cities, hour_bands, weeks, exp_groups, refund_opt)
        if not wk_df.empty:
            st.space("small")
            with st.card(
                "Weekly delivered orders (night vs. day) & gross GMV",
                icon=":material/bar_chart:",
                caption="Responds to all 4 sidebar filters. Dashed vertical line marks Week 9 Night Owl launch (2026-09-28).",
            ):
                fig_vol = make_subplots(specs=[[{"secondary_y": True}]])
                fig_vol.add_trace(
                    go.Bar(
                        x=wk_df["week_num"],
                        y=wk_df["day_orders"],
                        name="Day orders (06–24)",
                        marker_color=COL_STONE,
                    ),
                    secondary_y=False,
                )
                fig_vol.add_trace(
                    go.Bar(
                        x=wk_df["week_num"],
                        y=wk_df["night_orders"],
                        name="Night orders (00–04)",
                        marker_color=COL_ACCENT,
                    ),
                    secondary_y=False,
                )
                fig_vol.add_trace(
                    go.Scatter(
                        x=wk_df["week_num"],
                        y=wk_df["gross_gmv"] / 1e5,
                        name="Gross GMV (₹ Lakhs)",
                        mode="lines+markers",
                        line=dict(color=COL_INK, width=2.4),
                        marker=dict(size=6),
                    ),
                    secondary_y=True,
                )
                if wk_df["week_num"].min() <= 8 and wk_df["week_num"].max() >= 9:
                    fig_vol.add_vline(
                        x=8.5,
                        line_dash="dash",
                        line_color=COL_ACCENT,
                        annotation_text="Night Owl launch (W9)",
                        annotation_position="top right",
                    )
                style_studio_fig(
                    fig_vol,
                    height=340,
                    barmode="stack",
                    xaxis=dict(title="Week number", dtick=1),
                    yaxis=dict(title="Delivered orders"),
                    yaxis2=dict(title="Gross GMV (₹ Lakhs)", showgrid=False),
                    legend=dict(orientation="h", y=-0.22, x=0),
                )
                st.plotly_chart(
                    fig_vol,
                    width="stretch",
                    alt="Weekly delivered orders split by day and night alongside gross GMV across selected weeks",
                )

            c_left, c_right = st.columns(2, gap="small")
            with c_left.card(
                f"Weekly margin / order ({opt_short})",
                icon=":material/show_chart:",
                caption="Solid terracotta = after allocated store cost; dashed ink = before store cost.",
            ):
                fig_cm = go.Figure()
                fig_cm.add_trace(
                    go.Scatter(
                        x=wk_df["week_num"],
                        y=wk_df["cm_per_order"],
                        name=f"After store ({opt_short})",
                        mode="lines+markers",
                        line=dict(color=COL_ACCENT, width=2.6),
                    )
                )
                fig_cm.add_trace(
                    go.Scatter(
                        x=wk_df["week_num"],
                        y=wk_df["cm_before_store_per_order"],
                        name=f"Before store ({opt_short})",
                        mode="lines+markers",
                        line=dict(color=COL_INK, width=2.0, dash="dash"),
                    )
                )
                fig_cm.add_hline(y=0, line_color=COL_SLATE, line_width=1, line_dash="dot")
                if wk_df["week_num"].min() <= 8 and wk_df["week_num"].max() >= 9:
                    fig_cm.add_vline(x=8.5, line_dash="dash", line_color=COL_STONE)
                style_studio_fig(
                    fig_cm,
                    height=300,
                    xaxis=dict(title="Week number", dtick=1),
                    yaxis=dict(title="₹ / order"),
                    legend=dict(orientation="h", y=-0.28, x=0),
                )
                st.plotly_chart(
                    fig_cm,
                    width="stretch",
                    alt=f"Weekly contribution margin per order before and after store cost under {opt_short}",
                )

            with c_right.card(
                "Weekly on-time % & within-week repeat rate %",
                icon=":material/timer:",
                caption="Night uses a 15-minute SLA vs. 10 minutes during the day (Q5).",
            ):
                fig_sla = go.Figure()
                fig_sla.add_trace(
                    go.Scatter(
                        x=wk_df["week_num"],
                        y=wk_df["on_time_pct"],
                        name="On-time %",
                        mode="lines+markers",
                        line=dict(color=COL_PINE, width=2.4),
                    )
                )
                fig_sla.add_trace(
                    go.Scatter(
                        x=wk_df["week_num"],
                        y=wk_df["repeat_rate_pct"],
                        name="Within-week repeat %",
                        mode="lines+markers",
                        line=dict(color=COL_OCHRE, width=2.1, dash="dot"),
                    )
                )
                if wk_df["week_num"].min() <= 8 and wk_df["week_num"].max() >= 9:
                    fig_sla.add_vline(x=8.5, line_dash="dash", line_color=COL_STONE)
                style_studio_fig(
                    fig_sla,
                    height=300,
                    xaxis=dict(title="Week number", dtick=1),
                    yaxis=dict(title="%", range=[0, 105]),
                    legend=dict(orientation="h", y=-0.28, x=0),
                )
                st.plotly_chart(
                    fig_sla,
                    width="stretch",
                    alt="Weekly on-time delivery percentage and within-week customer repeat percentage",
                )

            with st.expander("View weekly summary table", icon=":material/table_chart:"):
                show_wk = wk_df.copy()
                for col in (
                    "gross_gmv",
                    "net_gmv",
                    "aov",
                    "cm_per_order",
                    "cm_before_store_per_order",
                    "night_store_cost_total",
                    "total_cm",
                    "on_time_pct",
                    "repeat_rate_pct",
                ):
                    show_wk[col] = show_wk[col].round(2)
                st.dataframe(
                    show_wk,
                    width="stretch",
                    hide_index=True,
                    alt="Weekly orders, GMV, contribution margin, on-time percentage, and repeat rate",
                )

    # Always-visible explicit filter definitions (required by Phase 6 contract & tests)
    st.space("small")
    st.info(
        "**1. Repeat rate under filters:** Computed strictly within the currently filtered delivered orders: "
        "`100 × (unique customers with ≥2 filtered orders) / (unique customers with ≥1 filtered order)`. "
        "Filtering to a narrower slice measures repeat behavior inside that slice. "
        "Setting filters to **Night (`00-04`) + Weeks 9–16 + All cities + Both arms** reproduces **Q8 = 85.72%** (`7,687 / 8,968`).\n\n"
        f"**2. Night store cost under filters (`₹{sn_cost:,.0f}/store-night`):** Reuses Phase 2 `night_store_cost_allocated` "
        "(fixed `₹2,300/store-night` spread equally over each enabled store-night's delivered night orders since launch `W9–16`; "
        "`₹0` for daytime bands `04-08..20-24` and pre-launch `W1–8`). Because all `896` since-launch enabled store-nights "
        "had `≥10` orders (`0` zero-order store-nights), summing `night_store_cost_allocated` across any **City × Week** "
        "selection (both arms, full night `00-04`) equals exact store-night fixed cost (`₹2,300 × store-nights`). Under a "
        "**single experiment arm** or **single night hour**, it represents that slice's order-allocated pro-rata share of fixed shift cost.\n\n"
        "**3. On-Time % nuance (Q5):** Night SLA is `15 min` vs. Day SLA `10 min`, so higher night on-time % reflects the wider SLA rather than faster delivery.",
        title="Metric behavior under global filters",
        icon=":material/info:",
    )


# ---------------------------------------------------------------------------
# Tab 2: Drill-Down (City > Store > Hour > Capped Order List)
# ---------------------------------------------------------------------------
def render_tab_drilldown(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    weeks: tuple[int, ...],
    exp_groups: tuple[str, ...],
    refund_opt: str,
) -> None:
    st.subheader("Interactive drill-down: city → store → hour → order list", icon=":material/account_tree:")
    opt_short = REFUND_OPTION_MAP[refund_opt]["short_label"]

    df_city = get_dd_cities(cities, hour_bands, weeks, exp_groups, refund_opt)
    if df_city.empty:
        kpis = get_overview_kpis(cities, hour_bands, weeks, exp_groups, refund_opt)
        st.warning(
            kpis["empty_reason"] or "No orders match the active sidebar filters.",
            title="No matching orders to drill into",
            icon=":material/filter_alt_off:",
        )
        return

    # Level 1: City
    with st.card(
        "Level 1 — city breakdown",
        icon=":material/location_city:",
        caption=f"Ranked from lowest to highest margin per order ({opt_short}).",
    ):
        c1, c2 = st.columns([1.25, 1.0], gap="small")
        show_c = df_city.copy()
        for col in (
            "gross_gmv",
            "aov",
            "cm_before_store_per_order",
            "night_store_cost_per_order",
            "cm_per_order",
            "total_cm",
            "on_time_pct",
            "repeat_rate_pct",
        ):
            show_c[col] = show_c[col].round(2)
        c1.dataframe(
            show_c,
            width="stretch",
            hide_index=True,
            alt="City-level orders, GMV, AOV, contribution margin, on-time percentage, and repeat rate",
        )

        fig_c = go.Figure(
            go.Bar(
                x=df_city["cm_per_order"],
                y=df_city["city"],
                orientation="h",
                marker_color=[COL_ACCENT if v < 0 else COL_PINE for v in df_city["cm_per_order"]],
                text=[fmt_inr(v, signed=True) for v in df_city["cm_per_order"]],
                textposition="outside",
            )
        )
        fig_c.add_vline(x=0, line_color=COL_INK, line_width=1)
        style_studio_fig(
            fig_c,
            height=245,
            title=f"Margin / order by city ({opt_short})",
            xaxis_title="₹ / order",
            margin=dict(l=10, r=48, t=38, b=30),
        )
        c2.plotly_chart(
            fig_c,
            width="stretch",
            alt=f"Horizontal bar comparison of contribution margin per order by city under {opt_short}",
        )

        city_opts = ["All"] + df_city["city"].tolist()
        selected_city = st.selectbox("Select city to inspect stores", options=city_opts, index=0, key="dd_city_sel")

    # Level 2: Store
    df_store = get_dd_stores(cities, hour_bands, weeks, exp_groups, selected_city, refund_opt)
    if df_store.empty:
        st.info("No stores match this selection.")
        return

    with st.card(
        f"Level 2 — store breakdown (city: {selected_city})",
        icon=":material/storefront:",
        caption="Includes night_enabled indicator and per-order allocated night store cost.",
    ):
        s1, s2 = st.columns([1.25, 1.0], gap="small")
        show_s = df_store.copy()
        for col in (
            "gross_gmv",
            "aov",
            "cm_before_store_per_order",
            "night_store_cost_per_order",
            "cm_per_order",
            "total_cm",
            "on_time_pct",
        ):
            show_s[col] = show_s[col].round(2)
        s1.dataframe(
            show_s,
            width="stretch",
            hide_index=True,
            height=300,
            alt=f"Store-level metrics for city selection {selected_city}",
        )

        fig_s = go.Figure(
            go.Bar(
                x=df_store["store_id"],
                y=df_store["cm_per_order"],
                marker_color=[COL_ACCENT if v < 0 else COL_PINE for v in df_store["cm_per_order"]],
            )
        )
        fig_s.add_hline(y=0, line_color=COL_INK, line_width=1)
        style_studio_fig(
            fig_s,
            height=300,
            title=f"Margin / order by store ({opt_short})",
            yaxis_title="₹ / order",
        )
        s2.plotly_chart(
            fig_s,
            width="stretch",
            alt=f"Contribution margin per order across dark stores for city selection {selected_city}",
        )

        store_opts = ["All"] + df_store["store_id"].tolist()
        selected_store = st.selectbox("Select store to inspect hours", options=store_opts, index=0, key="dd_store_sel")

    # Level 3: Hour
    df_hour = get_dd_hours(
        cities, hour_bands, weeks, exp_groups, selected_city, selected_store, refund_opt
    )
    if df_hour.empty:
        st.info("No hourly records match this selection.")
        return

    with st.card(
        f"Level 3 — hour-of-day breakdown ({selected_city} → {selected_store})",
        icon=":material/schedule:",
        caption="Terracotta bars mark night hours (00:00–03:59 IST); stone bars mark daytime hours.",
    ):
        h1, h2 = st.columns([1.2, 1.0], gap="small")
        show_h = df_hour.copy()
        for col in (
            "gross_gmv",
            "aov",
            "cm_before_store_per_order",
            "night_store_cost_per_order",
            "cm_per_order",
            "total_cm",
            "on_time_pct",
        ):
            show_h[col] = show_h[col].round(2)
        h1.dataframe(
            show_h,
            width="stretch",
            hide_index=True,
            height=290,
            alt=f"Hour-of-day orders and margin breakdown for {selected_city}, store {selected_store}",
        )

        fig_h = make_subplots(specs=[[{"secondary_y": True}]])
        fig_h.add_trace(
            go.Bar(
                x=df_hour["hour_label"],
                y=df_hour["orders"],
                name="Orders",
                marker_color=[COL_ACCENT if hb == "00-04" else COL_STONE for hb in df_hour["hour_band"]],
            ),
            secondary_y=False,
        )
        fig_h.add_trace(
            go.Scatter(
                x=df_hour["hour_label"],
                y=df_hour["cm_per_order"],
                name=f"Margin / order ({opt_short})",
                mode="lines+markers",
                line=dict(color=COL_INK, width=2.4),
            ),
            secondary_y=True,
        )
        style_studio_fig(
            fig_h,
            height=290,
            title="Orders & margin / order by IST hour",
            yaxis=dict(title="Orders"),
            yaxis2=dict(title="Margin / order (₹)", showgrid=False),
            legend=dict(orientation="h", y=-0.3, x=0),
        )
        h2.plotly_chart(
            fig_h,
            width="stretch",
            alt=f"Hourly order volume and contribution margin per order for {selected_city}, store {selected_store}",
        )

        hour_choices: list[str] = ["All"] + [
            f"{int(r.order_hour_ist):02d}:00 ({r.hour_band})" for r in df_hour.itertuples()
        ]
        selected_hour_str = st.selectbox(
            "Select hour to inspect order rows", options=hour_choices, index=0, key="dd_hour_sel"
        )
        selected_hour: int | None = None if selected_hour_str == "All" else int(selected_hour_str.split(":")[0])

    # Level 4: Capped Order List
    with st.card(
        f"Level 4 — order list ({selected_city} → {selected_store} → {selected_hour_str})",
        icon=":material/list_alt:",
        caption="Capped at 100–500 most recent rows for responsive browser rendering.",
    ):
        row_limit = st.select_slider(
            "Maximum order rows shown",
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
            f"(most recent first · capped at {row_limit} rows · {opt_short})."
        )
        st.dataframe(
            df_orders,
            width="stretch",
            hide_index=True,
            height=340,
            alt=f"Sample of {len(df_orders)} matching delivered orders for {selected_city}, {selected_store}, hour {selected_hour_str}",
        )
        st.download_button(
            label=f"Download shown {len(df_orders):,} orders (CSV)",
            icon=":material/download:",
            data=df_orders.to_csv(index=False).encode("utf-8"),
            file_name="zippto_drilldown_orders_sample.csv",
            mime="text/csv",
        )


# ---------------------------------------------------------------------------
# Tab 3: Unit Economics, Break-Even & Precomputed Scenarios (Full Sample)
# ---------------------------------------------------------------------------
def render_tab_unit_economics(ue: dict[str, Any], cost_sheet: dict[str, Any], refund_opt: str) -> None:
    st.subheader("Unit economics, break-even & precomputed scenarios", icon=":material/account_balance:")
    st.info(
        "All waterfalls, break-even targets, and precomputed scenarios below use the complete since-launch "
        "delivered dataset (Weeks 9–16: `173,726` delivered orders, `29,343` night orders, `896` store-nights) "
        "and are **unaffected by sidebar filters** — responding only to the **D9 refund-in-margin rule** (`Option A / B / C`).",
        title="Full since-launch sample — unaffected by sidebar filters",
        icon=":material/lock:",
    )

    suf = REFUND_OPTION_MAP[refund_opt]["ue_suffix"]
    opt_short = REFUND_OPTION_MAP[refund_opt]["short_label"]
    wf = {r["daypart"]: r for r in ue["waterfall_night_day"]}
    night, day = wf["Night"], wf["Day"]

    n_cm = night[f"cm_after_store_{suf}_per_order"]
    n_tot = night[f"total_cm_after_store_{suf}"]
    d_cm = day[f"cm_after_store_{suf}_per_order"]
    n_pre = night[f"cm_before_store_{suf}_per_order"]
    be_all = next(r for r in ue["breakeven_by_city"] if r["city"] == "ALL" and r["fee_regime"] == "blended")
    sn_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    st.error(
        f"Night contribution margin is **{fmt_inr(n_cm, signed=True)}/order** ({fmt_inr(n_tot, signed=True)} total across 8 weeks) "
        f"vs. Day **{fmt_inr(d_cm, signed=True)}/order**. Night earns **{fmt_inr(n_pre, signed=True)}/order before store cost**, "
        f"but actual density (`{be_all['actual_orders_per_store_night']:.2f}` orders/store-night) trails the "
        f"**{be_all[f'breakeven_orders_opt_{suf}']}** break-even target needed to cover `₹{sn_cost:,.0f}/store-night`.",
        title=f"Verdict ({opt_short}) — are late-night orders margin-positive? No.",
        icon=":material/report:",
    )

    # 1. Night vs. Day Waterfall
    with st.card(
        "1. Night vs. day per-order unit economics waterfall",
        icon=":material/waterfall_chart:",
        caption=f"Dynamic to D9 toggle ({opt_short}). Pine = positive inflow; terracotta = costs; charcoal = subtotals.",
    ):
        gm_rate = float(cost_sheet["gross_margin_on_goods"])
        gm_pct = int(round(100 * gm_rate))
        cogs_pct = 100 - gm_pct

        fig_wf = make_subplots(
            rows=1,
            cols=2,
            subplot_titles=(
                f"Night (00–04 IST) · CM: {fmt_inr(n_cm, signed=True)}/ord ({opt_short})",
                f"Day (06–24 IST) · CM: {fmt_inr(d_cm, signed=True)}/ord ({opt_short})",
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
                    connector=dict(line=dict(color="#D4C9B8")),
                    increasing=dict(marker=dict(color=COL_PINE)),
                    decreasing=dict(marker=dict(color=COL_ACCENT)),
                    totals=dict(marker=dict(color=COL_INK)),
                ),
                row=1,
                col=col_idx,
            )
        style_studio_fig(fig_wf, height=400, showlegend=False)
        st.plotly_chart(
            fig_wf,
            width="stretch",
            alt=f"Per-order unit economics waterfall comparing Night ({fmt_inr(n_cm, True)}) against Day ({fmt_inr(d_cm, True)}) under {opt_short}",
        )

    # 2. Hour Band x City Heatmap
    with st.card(
        f"2. Contribution margin / order by hour band × city ({opt_short})",
        icon=":material/grid_on:",
        caption="Every daytime hour band (04-08 to 20-24) is positive in all 4 cities (Yes); 00-04 is negative everywhere (No).",
    ):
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
                colorscale=[[0.0, "#B9380E"], [0.42, "#F3D3C3"], [0.5, "#FBF9F4"], [1.0, "#1E6B47"]],
                zmid=0.0,
                text=[[fmt_inr(v, signed=True) for v in row] for row in piv.values],
                texttemplate="%{text}",
                colorbar=dict(title="₹ / ord"),
            )
        )
        style_studio_fig(fig_hm, height=300, margin=dict(l=12, r=12, t=20, b=28))
        st.plotly_chart(
            fig_hm,
            width="stretch",
            alt=f"Hour-band by city contribution margin heatmap under {opt_short} showing night 00-04 negative across all four cities and all daytime bands positive",
        )

    # 3. Break-Even Orders per Store-Night + <₹300 by Arm + Post-Fee City Density
    with st.card(
        f"3. Break-even orders per store-night by city ({opt_short})",
        icon=":material/balance:",
        caption="Charcoal = actual blended density; terracotta = free-delivery break-even; pine = control ₹25 fee break-even.",
    ):
        be_df = pd.DataFrame(ue["breakeven_by_city"])
        be_cities = be_df[be_df["city"] != "ALL"]
        actual_by_city = be_cities[be_cities["fee_regime"] == "blended"]

        fig_be = go.Figure()
        fig_be.add_trace(
            go.Bar(
                x=actual_by_city["city"],
                y=actual_by_city["actual_orders_per_store_night"],
                name="Actual orders / store-night",
                marker_color=COL_INK,
            )
        )
        for regime, lbl, col in [
            ("blended", "Break-even (blended)", COL_SLATE),
            ("control", "Break-even (control ₹25 fee)", COL_PINE),
            ("free_delivery", "Break-even (free delivery ₹0)", COL_ACCENT),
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
        style_studio_fig(
            fig_be,
            height=340,
            barmode="group",
            yaxis_title="Orders / store-night",
            legend=dict(orientation="h", y=-0.22, x=0),
        )
        st.plotly_chart(
            fig_be,
            width="stretch",
            alt=f"Grouped bar chart comparing actual orders per store-night against break-even targets by city under {opt_short}",
        )

        with st.expander(
            "Inspect break-even tables, <₹300 by fee arm & post-fee city density",
            icon=":material/table_view:",
        ):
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
            st.dataframe(show_be, width="stretch", hide_index=True, alt="Break-even orders per store-night by city and fee regime")

            if "lt300_by_arm" in ue:
                st.markdown("**`<₹300` night baskets by experiment arm (why no basket floor is recommended):**")
                st.caption(
                    "The blended `-₹2.60/order` loss mixes both arms; under the `₹25` fee (`control`), `<₹300` orders "
                    "are positive before store cost across all three refund options."
                )
                st.dataframe(
                    pd.DataFrame(ue["lt300_by_arm"]),
                    width="stretch",
                    hide_index=True,
                    alt="Night orders under 300 rupees split by control versus free_delivery showing positive pre-store margin under the 25 rupee fee",
                )

            if "post_fee_city_density_vs_breakeven" in ue:
                st.markdown("**Post-fee expected city density (`S7` 8-week avg & W15–16 run rate) vs. own break-even:**")
                st.dataframe(
                    pd.DataFrame(ue["post_fee_city_density_vs_breakeven"]),
                    width="stretch",
                    hide_index=True,
                    alt="Expected post-fee orders per store-night compared against each city's own control-arm break-even",
                )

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
            st.markdown("**Blended night basket-size buckets (`<₹300` blended pre-store < 0 → `not achievable`):**")
            st.dataframe(bask_df, width="stretch", hide_index=True, alt="Night unit economics by GMV basket bucket")

    # 4. Precomputed Counterfactual Scenarios Table ONLY (NO interactive simulator)
    with st.card(
        "4. Precomputed counterfactual scenarios (S0–S8 & S7_w15_16)",
        icon=":material/compare_arrows:",
        caption="Precomputed verified table only — no interactive simulator.",
    ):
        st.warning(
            "Only `S0` (baseline), `S5a`/`S6a` (literal flat `₹2,300` shift cost), and `S7` (8-week average RCT scaling) "
            "avoid recapture/extrapolation assumptions. In `S1`–`S3` and `S8`, **`0%` demand recapture** and **`0%` daytime "
            "spillover** are two separate untested assumptions. `S7_w15_16` is an `[ASSUMPTION ABOUT THE FUTURE]`. "
            "`S8` was chosen post-hoc after inspecting city results, is **sensitive to assumptions**, is **thin under Option C**, "
            "and is **negative under Option B**.",
            title="Findings vs. assumptions discipline",
            icon=":material/warning:",
        )

        sc_df = pd.DataFrame(ue["scenarios"])
        fig_sc = go.Figure(
            go.Bar(
                x=sc_df["scenario_code"],
                y=sc_df[f"cm_after_store_{suf}_total"] / 1e5,
                marker_color=[COL_PINE if v > 0 else COL_ACCENT for v in sc_df[f"cm_after_store_{suf}_total"]],
                text=[fmt_inr_compact(v, signed=True) for v in sc_df[f"cm_after_store_{suf}_total"]],
                textposition="outside",
            )
        )
        fig_sc.add_hline(y=0, line_color=COL_INK, line_width=1.2)
        style_studio_fig(
            fig_sc,
            height=330,
            title=f"Projected 8-week total night contribution margin by precomputed scenario ({opt_short})",
            yaxis_title="Total 8-week night CM (₹ Lakhs)",
        )
        st.plotly_chart(
            fig_sc,
            width="stretch",
            alt=f"Projected 8-week total night contribution margin across precomputed scenarios S0 through S8 under {opt_short}",
        )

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
        st.dataframe(
            show_sc,
            width="stretch",
            hide_index=True,
            alt="Precomputed counterfactual scenarios S0 through S8 and S7_w15_16 across refund options A, B, and C",
        )


# ---------------------------------------------------------------------------
# Tab 4: Free-Delivery Experiment, Novelty & 24-Hour Cannibalisation (Full Sample)
# ---------------------------------------------------------------------------
def render_tab_experiment(exp: dict[str, Any]) -> None:
    st.subheader("Free-delivery experiment, novelty decay & 24-hour cannibalisation", icon=":material/science:")
    st.info(
        "All randomized experiment estimates, confidence intervals, p-values, randomisation SMDs, "
        "clustered novelty interaction regressions, and 24-hour cannibalisation tests below are computed "
        f"on the complete **`{exp['meta']['assigned_users_total']:,}`-user randomized sample (Weeks 9–16)** "
        "and are **unaffected by sidebar filters**.",
        title="Full 42,000-user randomized sample — unaffected by sidebar filters",
        icon=":material/lock:",
    )

    core = exp["core_night"]
    rand = exp["randomisation"]
    nov = exp["novelty"]
    can = exp["cannibalisation_24h"]
    sub = exp["exploratory_subgroups"]
    core_by_key = {r["metric_key"]: r for r in core["core_rows"]}
    sens_by_key = {r["metric_key"]: r for r in core["sensitivities"]}
    sn_rate = float(exp["meta"]["cost_sheet"]["night_store_cost_per_store_per_night_inr"])

    # 1. Core 5-row Night Orders Table
    with st.card(
        "1. Core night orders table (since launch, Weeks 9–16)",
        icon=":material/fact_check:",
        caption="Conversion, orders/assigned user, and variable margin/assigned user are ITT (n=42,000). AOV and variable margin/order are conditional on ordering (user-clustered SEs).",
    ):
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
        st.dataframe(
            pd.DataFrame(core_display),
            width="stretch",
            hide_index=True,
            alt="Core five-row experiment table comparing free_delivery against control on conversion, orders per assigned user, conditional AOV, conditional variable margin per order, and variable margin per assigned user",
        )

        with st.expander("D9 Options B & C sensitivities & allocation-dependent view", icon=":material/tune:"):
            alloc_u = sens_by_key["night_alloc_cm_per_assigned_user_a"]
            pol_u = core_by_key["night_var_cm_per_assigned_user_a"]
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
            st.dataframe(
                pd.DataFrame(sens_rows),
                width="stretch",
                hide_index=True,
                alt="Experiment sensitivities across D9 refund options B and C, active-buyer order frequency, and allocation-dependent margin",
            )

    # 2. Novelty Decay
    wk_df = pd.DataFrame(nov["weekly_rows"])
    lin_ord = nov["interaction_tests"]["night_orders"]["linear_interaction"]
    cat_ord = nov["interaction_tests"]["night_orders"]["categorical_joint_wald"]
    fvl_ord = next(r for r in nov["first_vs_last_2w"] if r["metric_key"] == "night_orders")
    fvl_cm = next(r for r in nov["first_vs_last_2w"] if r["metric_key"] == "night_var_cm_a")

    with st.card(
        "2. Novelty decay: weekly lift, clustered treatment × week tests & first 2w vs. last 2w",
        icon=":material/trending_down:",
        caption="Clustered SEs across 42,000 users (336,000 user-weeks). Week 16 lift is not distinguishable from zero.",
    ):
        with st.grid(4, min_column_width=190, gap="small"):
            st.metric(
                "Week 9 order lift",
                f"{wk_df.iloc[0]['orders_pct_lift']:+.2f}%",
                f"p = {fmt_p(wk_df.iloc[0]['orders_p_value'])}",
                delta_color="off",
                delta_arrow="off",
                border=True,
                height="stretch",
            )
            st.metric(
                "Week 16 order lift",
                f"{wk_df.iloc[-1]['orders_pct_lift']:+.2f}%",
                f"p = {fmt_p(wk_df.iloc[-1]['orders_p_value'])} (not dist. from 0)",
                delta_color="off",
                delta_arrow="off",
                border=True,
                height="stretch",
            )
            st.metric(
                "Clustered treat × week",
                f"{lin_ord['slope_per_week']:+.4f}/wk",
                f"Linear p={fmt_p(lin_ord['p_value'])} · Cat p={fmt_p(cat_ord['p_value'])}",
                delta_color="off",
                delta_arrow="off",
                border=True,
                height="stretch",
            )
            st.metric(
                "First 2w vs. last 2w",
                f"{fvl_ord['pct_of_initial_diff_retained']:.1f}% retained",
                f"2w CM: {fmt_inr(fvl_cm['first_2w_w9_10']['diff'], True)} → {fmt_inr(fvl_cm['last_2w_w15_16']['diff'], True)}",
                delta_color="off",
                delta_arrow="off",
                border=True,
                height="stretch",
            )

        fig_nov = make_subplots(
            rows=1,
            cols=2,
            subplot_titles=(
                "Weekly night orders / assigned user (ITT)",
                "Weekly % lift with 95% CI (W16 not distinguishable from zero)",
            ),
            horizontal_spacing=0.1,
        )
        fig_nov.add_trace(
            go.Scatter(
                x=[f"W{w}" for w in wk_df["week_num"]],
                y=wk_df["orders_mean_t"],
                name="free_delivery (₹0)",
                mode="lines+markers",
                line=dict(color=COL_ACCENT, width=2.8),
            ),
            row=1,
            col=1,
        )
        fig_nov.add_trace(
            go.Scatter(
                x=[f"W{w}" for w in wk_df["week_num"]],
                y=wk_df["orders_mean_c"],
                name="control (₹25)",
                mode="lines+markers",
                line=dict(color=COL_SLATE, width=2.3, dash="dash"),
            ),
            row=1,
            col=1,
        )
        fig_nov.add_trace(
            go.Scatter(
                x=[f"W{w}" for w in wk_df["week_num"]],
                y=wk_df["orders_pct_lift"],
                name="Weekly % lift (95% CI)",
                mode="lines+markers",
                line=dict(color=COL_INK, width=2.6),
                error_y=dict(
                    type="data",
                    symmetric=False,
                    color=COL_ACCENT,
                    array=(wk_df["orders_pct_ci_high"] - wk_df["orders_pct_lift"]).tolist(),
                    arrayminus=(wk_df["orders_pct_lift"] - wk_df["orders_pct_ci_low"]).tolist(),
                ),
            ),
            row=1,
            col=2,
        )
        fig_nov.add_hline(y=0, line_dash="dot", line_color=COL_SLATE, row=1, col=2)
        style_studio_fig(fig_nov, height=345, legend=dict(orientation="h", y=-0.24, x=0))
        st.plotly_chart(
            fig_nov,
            width="stretch",
            alt="Weekly night orders per user and percentage lift decaying from +36.6% in Week 9 to -0.03% in Week 16",
        )

        s7s = nov["s7_w15_16_sensitivity"]
        s7_tbl = pd.DataFrame(
            [
                {
                    "Scenario": "S7 (Phase 4 — 8-week avg)",
                    "Basis": "Causal RCT (8-week average W9–16)",
                    "FD Order Drop %": s7s["s7_8w_avg"]["fd_order_drop_pct"],
                    "P&L Recovery Opt A": s7s["s7_8w_avg"]["delta_cm_a_vs_own_baseline"],
                    "New Total CM (Opt A)": s7s["s7_8w_avg"]["new_cm_a"],
                    "New Total CM (Opt B)": s7s["s7_8w_avg"]["new_cm_b"],
                },
                {
                    "Scenario": "S7_w15_16 (2-week observed)",
                    "Basis": "Observed W15–16 window (224 store-nights)",
                    "FD Order Drop %": s7s["s7_w15_16_2w_observed"]["fd_order_drop_pct"],
                    "P&L Recovery Opt A": s7s["s7_w15_16_2w_observed"]["delta_cm_a_vs_own_baseline"],
                    "New Total CM (Opt A)": s7s["s7_w15_16_2w_observed"]["new_cm_a"],
                    "New Total CM (Opt B)": s7s["s7_w15_16_2w_observed"]["new_cm_b"],
                },
                {
                    "Scenario": "S7_w15_16 (8-week x4 run rate)",
                    "Basis": "[ASSUMPTION ABOUT THE FUTURE] W15–16 rates x4",
                    "FD Order Drop %": s7s["s7_w15_16_8w_run_rate"]["fd_order_drop_pct"],
                    "P&L Recovery Opt A": s7s["s7_w15_16_8w_run_rate"]["delta_cm_a_vs_own_baseline"],
                    "New Total CM (Opt A)": s7s["s7_w15_16_8w_run_rate"]["new_cm_a"],
                    "New Total CM (Opt B)": s7s["s7_w15_16_8w_run_rate"]["new_cm_b"],
                },
            ]
        )
        with st.expander(
            "Phase 4 S7 vs. Weeks 15–16 sensitivity ([ASSUMPTION ABOUT THE FUTURE])",
            icon=":material/compare:",
        ):
            st.dataframe(
                s7_tbl,
                width="stretch",
                hide_index=True,
                alt="Comparison of Phase 4 S7 8-week average counterfactual against Weeks 15-16 future run-rate assumption",
            )

    # 3. 24-Hour Cannibalisation
    csum = can["summary"]
    with st.card(
        "3. 24-hour cannibalisation analysis (unadjusted ITT vs. CUPED)",
        icon=":material/donut_large:",
        caption="No daytime cannibalisation detected, yet total 24-hour variable CM remains negative across Options A, B, and C.",
    ):
        st.markdown(
            f"Daytime (`06–24`) orders diff was `{csum['day_orders_diff']:+.4f}` (`p = {fmt_p(csum['day_orders_p_value'])}`). "
            f"Unadjusted ITT 95% CI rules out cannibalisation above `{csum['worst_case_cannibalisation_pct_unadj_ci_low']:.1f}%`; "
            f"ruling out cannibalisation above **`{csum['worst_case_cannibalisation_pct_cuped_ci_low']:.1f}%` applies to the CUPED-adjusted estimate only**. "
            f"Total 24-hour variable CM dropped `{fmt_inr(csum['total_24h_var_cm_a_diff'], True)}` Opt A unadj (`p = {fmt_p(csum['total_24h_var_cm_a_p_value'])}`; "
            f"CUPED `{fmt_inr(csum['total_24h_var_cm_a_cuped_diff'], True)}`, `p = {fmt_p(csum['total_24h_var_cm_a_cuped_p_value'])}`)."
        )
        est_mode = st.segmented_control(
            "Cannibalisation estimator",
            options=["Unadjusted ITT", "CUPED Covariate-Adjusted"],
            default="Unadjusted ITT",
            required=True,
            key="exp_cannib_mode",
        )
        is_cuped = est_mode == "CUPED Covariate-Adjusted"
        diff_k = "adj_diff" if is_cuped else "diff"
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
            subplot_titles=(f"Orders / user ({est_mode}, 95% CI)", f"Variable CM / user ({est_mode}, ₹, 95% CI)"),
            horizontal_spacing=0.14,
        )
        fig_can.add_trace(
            go.Bar(
                x=[lbl for _, lbl in ord_keys],
                y=[by_col[k][diff_k] for k, _ in ord_keys],
                error_y=dict(type="data", array=[by_col[k][hi_k] - by_col[k][diff_k] for k, _ in ord_keys], color=COL_INK),
                marker_color=[COL_ACCENT, COL_STONE, COL_STONE, COL_STONE, COL_STONE, COL_STONE, COL_SLATE, COL_PINE],
                showlegend=False,
            ),
            row=1,
            col=1,
        )
        fig_can.add_trace(
            go.Bar(
                x=[lbl for _, lbl in cm_keys],
                y=[by_col[k][diff_k] for k, _ in cm_keys],
                error_y=dict(type="data", array=[by_col[k][hi_k] - by_col[k][diff_k] for k, _ in cm_keys], color=COL_INK),
                marker_color=[COL_ACCENT, COL_SLATE, "#9A2D0B", "#7F1D1D", COL_ACCENT_SOFT],
                showlegend=False,
            ),
            row=1,
            col=2,
        )
        fig_can.add_hline(y=0, line_color=COL_INK, line_width=1)
        style_studio_fig(fig_can, height=340)
        st.plotly_chart(
            fig_can,
            width="stretch",
            alt=f"24-hour cannibalisation bars using {est_mode} showing positive total orders alongside negative total 24-hour variable margin across Options A, B, and C",
        )

    # 4. Randomisation Balance (SMDs As Found)
    rsum = rand["summary"]
    srm = rand["srm"]
    with st.card(
        "4. Randomisation & balance checks (SMDs reported as found)",
        icon=":material/rule:",
        caption="Terracotta dots = p < 0.05; charcoal dots = balanced. Dashed lines mark ±0.05 SMD.",
    ):
        st.warning(
            f"SRM (`{srm['n_free_delivery']:,}` vs. `{srm['n_control']:,}`, `p = {fmt_p(srm['chi2_p_value'])}`) "
            f"and delivery-fee compliance (`{rand['compliance']['night_fee_violations']}` violations) are clean, and all `{rsum['covariates_checked']}` "
            f"covariates have `|SMD| < 0.05` (`max |SMD| = {rsum['max_abs_smd']:.4f}`). **However, balance does NOT cleanly pass hypothesis testing:** "
            f"`{rsum['count_p_lt_0_05']}` covariates differ at `p < 0.01` (`pre_active`, `tenure_days_at_launch`) and the omnibus joint F-test rejects strict random balance "
            f"(`F = {rsum['omnibus_f_stat']:.3f}`, `p = {fmt_p(rsum['omnibus_p_value'])}`). CUPED adjustment moves night variable CM by `< ₹0.02/user` "
            f"(`{fmt_inr(core['core_rows'][4]['diff'], signed=True)}` → `{fmt_inr(core['cuped_core']['night_var_cm_per_assigned_user_a']['adj_diff'], signed=True)}`).",
            title="As-found balance verdict",
            icon=":material/warning:",
        )
        bal_df = pd.DataFrame(rand["balance_rows"])
        fig_smd = go.Figure(
            go.Scatter(
                x=bal_df["smd"],
                y=bal_df["label"],
                mode="markers+text",
                marker=dict(
                    size=10,
                    symbol=["diamond" if p < 0.05 else "circle" for p in bal_df["p_value"]],
                    color=[COL_ACCENT if p < 0.05 else COL_INK for p in bal_df["p_value"]],
                ),
                text=[f" {s:+.4f}*" if p < 0.05 else "" for s, p in zip(bal_df["smd"], bal_df["p_value"])],
                textposition="middle right",
                hovertext=[f"SMD={s:+.4f}, p={fmt_p(p)}" for s, p in zip(bal_df["smd"], bal_df["p_value"])],
                hoverinfo="text+y",
            )
        )
        fig_smd.add_vline(x=0, line_color=COL_INK, line_width=1)
        fig_smd.add_vline(x=-0.05, line_color=COL_STONE, line_dash="dash")
        fig_smd.add_vline(x=0.05, line_color=COL_STONE, line_dash="dash")
        style_studio_fig(
            fig_smd,
            height=360,
            xaxis=dict(title="Standardised mean difference (SMD)", range=[-0.068, 0.068]),
            margin=dict(l=12, r=24, t=18, b=36),
        )
        st.plotly_chart(
            fig_smd,
            width="stretch",
            alt="Standardised mean differences across 13 pre-launch baseline covariates flagging pre_active and account tenure at p under 0.01",
        )

    # 5. Exploratory Subgroups
    with st.expander("Exploratory subgroup heterogeneity (EXPLORATORY — not confirmatory)", icon=":material/groups:"):
        st.caption(
            "**EXPLORATORY:** None of the three joint `treatment × subgroup` interaction F-tests is significant at `α = 0.05` "
            f"(City orders `p = {fmt_p(sub['interaction_tests']['city']['night_orders']['p_value'])}`, "
            f"Pre-launch tier `p = {fmt_p(sub['interaction_tests']['pre_activity_tier']['night_orders']['p_value'])}`, "
            f"Signup cohort `p = {fmt_p(sub['interaction_tests']['signup_cohort']['night_orders']['p_value'])}`), "
            "and every exploratory slice loses variable margin."
        )
        sub_df = pd.DataFrame(sub["rows"])[
            [
                "status_label",
                "dimension",
                "subgroup",
                "n_t",
                "n_c",
                "orders_diff",
                "orders_pct_lift",
                "orders_p_holm",
                "var_cm_a_diff",
                "var_cm_a_p_holm",
            ]
        ]
        st.dataframe(
            sub_df,
            width="stretch",
            hide_index=True,
            alt="Exploratory subgroup treatment effects by city, pre-launch activity tier, and signup cohort with Holm-adjusted p-values",
        )

    # 6. Plain-English Verdict & Ways Result Could Be Wrong
    c_conv = core_by_key["night_conversion_pct"]
    c_vmu = core_by_key["night_var_cm_per_assigned_user_a"]
    st.error(
        f"(1) **No conversion effect was detected** (`{c_conv['diff']:+.2f} pp`, `p = {fmt_p(c_conv['p_value'])}`). "
        f"(2) **The order lift faded sharply** from `{wk_df.iloc[0]['orders_pct_lift']:+.1f}%` in Week 9 to "
        f"`{wk_df.iloc[-1]['orders_pct_lift']:+.2f}%` (`p = {fmt_p(wk_df.iloc[-1]['orders_p_value'])}`) in Week 16 — "
        f"**not distinguishable from zero** (clustered `treat × week` `p = {fmt_p(lin_ord['p_value'])}`). "
        f"(3) **Night variable margin dropped `{fmt_inr(c_vmu['diff'], signed=True)}/assigned user`** "
        f"(`95% CI: [{fmt_inr(c_vmu['ci_diff_low'], signed=True)}, {fmt_inr(c_vmu['ci_diff_high'], signed=True)}]`) "
        f"and worsened to `{fmt_inr(fvl_cm['last_2w_w15_16']['diff'], signed=True)}/user` per 2 weeks by Weeks 15–16. "
        f"(4) **Total 24-hour variable profit remained negative** (`{fmt_inr(csum['total_24h_var_cm_a_diff'], signed=True)}/user` Opt A unadj, "
        f"`{fmt_inr(csum['total_24h_var_cm_a_cuped_diff'], signed=True)}` CUPED) across all three refund options.",
        title="Plain-English verdict — end the free-delivery night subsidy",
        icon=":material/gavel:",
    )
    with st.expander("7 ways this result could be wrong (limitations & threats to validity)", icon=":material/help:"):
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
    st.subheader("All 12 business questions & data quality audit", icon=":material/fact_check:")
    st.info(
        "All 12 answers match `docs/answers_12_questions.md` verbatim from `data/raw/questions.md` "
        "and are **unaffected by sidebar filters**.",
        title="Full cleaned / raw-audit sample — unaffected by sidebar filters",
        icon=":material/lock:",
    )

    with st.card(
        "Verbatim answers (Q1–Q12)",
        icon=":material/quiz:",
        caption="Q1–Q9 and Q12 run strictly on data/processed/; Q10–Q11 use raw queries with audit fallbacks.",
    ):
        show_q = answers_table[
            ["q_num", "question_verbatim", "headline_answer", "sensitivities_or_alternatives", "flags_and_notes"]
        ].rename(
            columns={
                "q_num": "#",
                "question_verbatim": "Question (Verbatim)",
                "headline_answer": "Headline Answer",
                "sensitivities_or_alternatives": "Sensitivities / Alternatives",
                "flags_and_notes": "Flags & Notes",
            }
        )
        st.dataframe(
            show_q,
            width="stretch",
            hide_index=True,
            height=430,
            alt="Answers to all 12 verbatim business questions with sensitivities and analytical flags",
        )

    with st.card(
        "Inspect exact DuckDB SQL query",
        icon=":material/code:",
        caption="Every metric in this application is backed by version-controlled DuckDB SQL.",
    ):
        q_labels = [f"Q{int(r.q_num)}: {r.main_sql_file}" for r in answers_table.itertuples()]
        sel_q = st.selectbox("Select question SQL", options=q_labels, index=5, key="q_sql_sel")
        sel_idx = q_labels.index(sel_q)
        main_sql = str(answers_table.iloc[sel_idx]["main_sql_file"])
        fallback_sql = answers_table.iloc[sel_idx]["fallback_sql_file"]
        if main_sql in sql_texts:
            st.code(sql_texts[main_sql], language="sql")
        if isinstance(fallback_sql, str) and fallback_sql in sql_texts:
            with st.expander(f"Fallback query when data/raw is absent ({fallback_sql})", icon=":material/history:"):
                st.code(sql_texts[fallback_sql], language="sql")

    with st.card(
        "Data quality cleaning funnel (Phase 2 audit)",
        icon=":material/cleaning_services:",
        caption="Raw files verified unmodified via SHA-256 checksums.",
    ):
        ia = cleaning_audit["issues_audit"]
        funnel_df = pd.DataFrame(
            [
                {
                    "Step": "1. Raw orders.csv rows",
                    "Rows": ia["raw_total_rows"],
                    "Note": f"{ia['raw_utc_rows']:,} UTC legacy_pos rows converted to IST (0 mismatches)",
                },
                {
                    "Step": "2. After deduplication on order_id (D1)",
                    "Rows": ia["raw_total_rows"] - ia["duplicates_removed_total"],
                    "Note": f"Removed {ia['duplicates_removed_total']:,} duplicate rows (alt: 3,685 non-test / 3,461 delivered non-test)",
                },
                {
                    "Step": "3. After removing test orders (D2)",
                    "Rows": ia["raw_total_rows"] - ia["duplicates_removed_total"] - ia["unique_test_orders_removed"],
                    "Note": f"Removed {ia['unique_test_orders_removed']:,} unique is_test=True orders",
                },
                {
                    "Step": "4. Final cleaned DELIVERED orders (Q1)",
                    "Rows": ia["clean_status_counts"]["DELIVERED"],
                    "Note": f"Excludes {ia['clean_status_counts']['CANCELLED']:,} CANCELLED; attaches {ia['clean_status_counts']['REFUNDED']:,} linked -R refunds to parent order IST timestamp (D5)",
                },
            ]
        )
        st.dataframe(
            funnel_df,
            width="stretch",
            hide_index=True,
            alt="Four-step cleaning funnel from 340,249 raw order rows to 316,981 cleaned delivered orders",
        )


# ---------------------------------------------------------------------------
# Tab 6: Bonus — Day orders of night users & 4-week night demand forecast
# ---------------------------------------------------------------------------
BONUS_LABEL_TEXT = {"below": "Below", "above": "Above", "straddles": "Straddles", "not achievable": "Not achievable"}


def render_tab_bonus(bonus: dict[str, Any], daily: pd.DataFrame) -> None:
    st.subheader("Bonus: do night users order more in the day? · 4-week night demand forecast", icon=":material/insights:")
    st.info(
        "Everything in this tab is precomputed by `src/analyze_bonus.py` from `data/processed/` on the full sample "
        "and is **unaffected by sidebar filters**.",
        title="Full sample — unaffected by sidebar filters",
        icon=":material/lock:",
    )

    obs = bonus["day_orders"]["observational"]
    cau = bonus["day_orders"]["causal"]
    fc = bonus["forecast"]
    ho = fc["holdout"]
    chosen = ho["chosen_model"]
    g_night, g_non = obs["groups"][0], obs["groups"][1]

    # ---- 1A Observational ----
    with st.card(
        "1A. Night users vs. other users: day orders before and after launch",
        icon=":material/compare_arrows:",
        caption="OBSERVATIONAL: night users chose themselves, so this is not a causal estimate.",
    ):
        st.warning(
            obs["label"] + ". " + " ".join(obs["caveats"]),
            title="Observational, not causal",
            icon=":material/visibility:",
        )
        rows = []
        for g, name in ((g_night, "Night users (≥1 night order since launch)"), (g_non, "Non-night users")):
            rows.append(
                {
                    "Group": name,
                    "Users": f"{g['n_users']:,}",
                    "Day orders / user / week, W1–8": f"{g['day_orders_pre_per_week']:.4f}",
                    "Day orders / user / week, W9–16": f"{g['day_orders_post_per_week']:.4f}",
                    "Change": f"{g['day_change_per_week']:+.4f}",
                    "% change": f"{g['pct_change']:+.2f}%",
                }
            )
        st.dataframe(
            pd.DataFrame(rows),
            width="stretch",
            hide_index=True,
            alt="Day orders per user per week before and after launch for night users and non-night users",
        )
        c1, c2, c3 = st.columns(3)
        c1.metric(
            "Difference-in-differences",
            f"{obs['did_diff_per_week']:+.4f}",
            f"95% CI [{obs['did_ci_low']:+.4f}, {obs['did_ci_high']:+.4f}]",
            delta_color="off",
            delta_arrow="off",
            border=True,
            help="Day orders per user per week: night users' change minus non-night users' change.",
        )
        c2.metric("p-value (Welch)", fmt_p(obs["did_p_value"]), "Observational", delta_color="off", delta_arrow="off", border=True)
        c3.metric(
            "Pre-launch level gap",
            f"{obs['pre_launch_level_gap_per_week']:+.4f}",
            f"p = {fmt_p(obs['pre_launch_level_gap_p_value'])} (not significant)",
            delta_color="off",
            delta_arrow="off",
            border=True,
            help="Night users' pre-launch day orders per week minus non-night users'. No significant difference detected at baseline, but self-selection still prevents a causal claim.",
        )
        sens = obs["signup_sensitivity"]
        st.caption(
            f"Signup check ({sens['rule']}): {sens['n_users']:,} of {sens['n_users_all']:,} customers qualify, "
            + ("so the check is identical to the main result." if sens["identical_to_main"] else
               f"DiD {sens['did_diff_per_week']:+.4f} [{sens['did_ci_low']:+.4f}, {sens['did_ci_high']:+.4f}].")
        )
        with st.expander("By city (EXPLORATORY)", icon=":material/location_city:"):
            dc = pd.DataFrame(bonus["day_orders"]["by_city"])
            show = pd.DataFrame(
                {
                    "City": dc["city"],
                    "Night users": dc["n_night_users"],
                    "DiD / user / week": dc["did_diff_per_week"].round(4),
                    "95% CI low": dc["did_ci_low"].round(4),
                    "95% CI high": dc["did_ci_high"].round(4),
                    "p-value": dc["did_p_value"].map(fmt_p),
                    "Label": dc["label"],
                }
            )
            st.dataframe(show, width="stretch", hide_index=True, alt="Exploratory difference-in-differences by city")

    # ---- 1B Causal ----
    with st.card(
        "1B. Causal (experiment only): day orders per assigned user, free_delivery vs. control",
        icon=":material/science:",
        caption="Measures the ₹0 vs ₹25 night fee offer, not the effect of launching night delivery.",
    ):
        tbl = pd.DataFrame(
            [
                {
                    "Metric": "Day orders / assigned user (W9–16)",
                    "free_delivery (₹0)": f"{cau['mean_free_delivery']:.4f}",
                    "control (₹25)": f"{cau['mean_control']:.4f}",
                    "Difference": f"{cau['diff']:+.4f}",
                    "% Lift": f"{cau['pct_lift']:+.2f}%",
                    "95% CI": f"[{cau['ci_low']:+.4f}, {cau['ci_high']:+.4f}]",
                    "p-value": fmt_p(cau["p_value"]),
                },
                {
                    "Metric": "CUPED (pre-launch day orders)",
                    "free_delivery (₹0)": "—",
                    "control (₹25)": "—",
                    "Difference": f"{cau['cuped']['diff']:+.4f}",
                    "% Lift": "—",
                    "95% CI": f"[{cau['cuped']['ci_low']:+.4f}, {cau['cuped']['ci_high']:+.4f}]",
                    "p-value": fmt_p(cau["cuped"]["p_value"]),
                },
            ]
        )
        st.dataframe(tbl, width="stretch", hide_index=True, alt="Experiment day orders per assigned user with CUPED secondary estimate")
        st.caption(
            f"n = {cau['n_free_delivery']:,} free_delivery + {cau['n_control']:,} control (zero-order users included). "
            f"Matches the Phase 5 day-orders estimate: {'yes' if cau['phase5_crosscheck_matches'] else 'NO'}."
        )

    # ---- 2 Forecast ----
    with st.card(
        "2. Night demand forecast: next 4 weeks by city",
        icon=":material/query_stats:",
        caption=f"Chosen model: {ho['chosen_model_label']} ({ho['selection_rule']}).",
    ):
        st.warning(
            fc["horizon"]["note"] + " " + " ".join(fc["caveats"][:3]),
            title="Short history: read with care",
            icon=":material/history:",
        )
        city_sel = st.segmented_control(
            "City",
            options=[r["city"] for r in fc["city_forecast"]],
            default=fc["city_forecast"][0]["city"],
            required=True,
            key="bonus_city",
        )
        d = daily[daily["city"] == city_sel]
        act = d[d["kind"] == "actual"]
        fcd = d[(d["kind"] == "forecast") & (d["model"] == chosen)]
        crow = next(r for r in fc["city_forecast"] if r["city"] == city_sel)
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=fcd["date"], y=fcd["p90"], line=dict(width=0), showlegend=False, hoverinfo="skip"))
        fig.add_trace(
            go.Scatter(
                x=fcd["date"], y=fcd["p10"], fill="tonexty", fillcolor="rgba(185,56,14,0.18)",
                line=dict(width=0), name="80% daily interval",
            )
        )
        fig.add_trace(go.Scatter(x=act["date"], y=act["night_orders"], name="Actual", line=dict(color=COL_INK, width=1.8)))
        fig.add_trace(go.Scatter(x=fcd["date"], y=fcd["point"], name="Forecast", line=dict(color=COL_ACCENT, width=2.2)))
        be_day = crow["be_blended_opt_a"] * crow["night_stores"]
        fig.add_hline(
            y=be_day, line_dash="dash", line_color=COL_PINE,
            annotation_text=f"Opt A blended break-even ({be_day:.0f}/day)", annotation_position="top left",
        )
        style_studio_fig(fig, height=330, yaxis_title="Night orders / day", legend=dict(orientation="h", y=-0.2, x=0))
        st.plotly_chart(
            fig, width="stretch",
            alt=f"Daily night orders for {city_sel}: 56 days actual and 28-day forecast with 80% interval and break-even line",
        )

        st.markdown("**Holdout test (last 14 days, models fit on the first 42 days only)**")
        hm = pd.DataFrame(ho["metrics"])
        pooled = ho["pooled"]
        hm_show = pd.DataFrame(
            {
                "Model": hm["model"].map(lambda m: m + (" (chosen)" if m == chosen else "")),
                "City": hm["city"],
                "MAE": hm["mae"].round(2),
                "RMSE": hm["rmse"].round(2),
                "MAPE %": hm["mape_pct"].map(lambda v: "—" if pd.isna(v) else f"{v:.2f}"),
                "80% coverage %": hm["coverage_80_pct"].round(1),
                "95% coverage %": hm["coverage_95_pct"].round(1),
            }
        )
        st.dataframe(hm_show, width="stretch", hide_index=True, alt="Holdout error metrics and interval coverage by model and city")
        st.caption(
            " · ".join(
                f"{m}: pooled MAE {v['pooled_mae']:.2f}, RMSE {v['pooled_rmse']:.2f}, mean 80% coverage {v['mean_coverage_80_pct']:.1f}%"
                for m, v in pooled.items()
            )
        )

        st.markdown("**28-day average forecast per store-night vs. break-even (80% interval of the 28-day average)**")
        st.caption(
            fc["interval_method_28d_average"]
            + " "
            + fc["breakeven_comparison"]["labels"]
            + ". Fee-restored break-even: "
            + fc["breakeven_comparison"]["fee_restored_uses"]
            + "."
        )
        be_rows = []
        for r in fc["city_forecast"]:
            be_rows.append(
                {
                    "City": r["city"],
                    "Scenario": "Current fee mix (forecast)",
                    "Orders / store-night": f"{r['fc_per_sn']:.2f} [{r['fc_per_sn_p10']:.2f}, {r['fc_per_sn_p90']:.2f}]",
                    "Break-even A / B / C": f"{r['be_blended_opt_a']:.2f} / {r['be_blended_opt_b']:.2f} / {r['be_blended_opt_c']:.2f} (blended)",
                    "vs. A": BONUS_LABEL_TEXT[r["label_baseline_opt_a"]],
                    "vs. B": BONUS_LABEL_TEXT[r["label_baseline_opt_b"]],
                    "vs. C": BONUS_LABEL_TEXT[r["label_baseline_opt_c"]],
                }
            )
            be_rows.append(
                {
                    "City": r["city"],
                    "Scenario": "₹25 fee restored — W15–16 basis (MAIN, ASSUMPTION)",
                    "Orders / store-night": f"{r['fee_main_w15_16_per_sn']:.2f} [{r['fee_main_w15_16_per_sn_p10']:.2f}, {r['fee_main_w15_16_per_sn_p90']:.2f}]",
                    "Break-even A / B / C": f"{r['be_control_opt_a']:.2f} / {r['be_control_opt_b']:.2f} / {r['be_control_opt_c']:.2f} (₹25 fee)",
                    "vs. A": BONUS_LABEL_TEXT[r["label_fee_main_opt_a"]],
                    "vs. B": BONUS_LABEL_TEXT[r["label_fee_main_opt_b"]],
                    "vs. C": BONUS_LABEL_TEXT[r["label_fee_main_opt_c"]],
                }
            )
            be_rows.append(
                {
                    "City": r["city"],
                    "Scenario": "₹25 fee restored — 8-week basis (sensitivity, ASSUMPTION)",
                    "Orders / store-night": f"{r['fee_sens_8w_per_sn']:.2f} [{r['fee_sens_8w_per_sn_p10']:.2f}, {r['fee_sens_8w_per_sn_p90']:.2f}]",
                    "Break-even A / B / C": f"{r['be_control_opt_a']:.2f} / {r['be_control_opt_b']:.2f} / {r['be_control_opt_c']:.2f} (₹25 fee)",
                    "vs. A": BONUS_LABEL_TEXT[r["label_fee_sens_opt_a"]],
                    "vs. B": BONUS_LABEL_TEXT[r["label_fee_sens_opt_b"]],
                    "vs. C": BONUS_LABEL_TEXT[r["label_fee_sens_opt_c"]],
                }
            )
        st.dataframe(
            pd.DataFrame(be_rows), width="stretch", hide_index=True,
            alt="Forecast 28-day average night orders per store-night with 80 percent interval versus each city's break-even under options A, B and C",
        )
        st.markdown("**City `free_delivery` fee-removal factors (applied only to the `free_delivery` share; `control` share × 1.0)**")
        factor_rows = []
        for r in fc["city_forecast"]:
            factor_rows.append(
                {
                    "City": r["city"],
                    "Forecast free_delivery share (W16)": f"{100 * r['forecast_fd_share']:.1f}%",
                    "W15–16 factor (main)": f"{r['fee_main_w15_16_fd_factor']:.4f}",
                    "W15–16 % change": f"{r['fee_main_w15_16_fd_change_pct']:+.2f}%",
                    "Flag": "Noise (> 1.0)" if r["fee_main_w15_16_is_noise_above_one"] else "—",
                    "8-week factor (sens.)": f"{r['fee_sens_8w_fd_factor']:.4f}",
                    "8-week % change": f"{r['fee_sens_8w_fd_change_pct']:+.2f}%",
                }
            )
        st.dataframe(
            pd.DataFrame(factor_rows),
            width="stretch",
            hide_index=True,
            alt="City-level free_delivery fee-removal factors for Weeks 15–16 and 8-week sensitivity, flagging factors above 1.0 as noise",
        )
        fee = fc["fee_restored_scenario"]
        st.warning(
            f"**{fee['label']}.** {fee['method']} Main basis: {fee['main']['basis']}; sensitivity: {fee['sensitivity']['basis']}. "
            + " ".join(fee["caveats"]),
            title="Fee-restored scenario is an assumption",
            icon=":material/rule:",
        )


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------
def inject_studio_interaction_styles() -> None:
    """Apply user-requested visible tab-bar background and crisp hover borders on buttons."""
    st.html(
        """
        <style>
        /* Directly visible 6-tab navigation bar with generous button spacing */
        .st-key-main_nav_tabs [role="tablist"] {
            background-color: #EAE1D2;
            border: 1px solid #D5C8B5;
            border-radius: 10px;
            padding: 8px 10px;
            column-gap: 12px;
            row-gap: 10px;
            flex-wrap: wrap;
        }
        .st-key-exp_cannib_mode [role="radiogroup"],
        .st-key-exp_cannib_mode [role="group"] {
            gap: 8px;
        }
        .st-key-main_nav_tabs button[role="tab"] {
            background-color: #FBF9F4;
            color: #1C1917;
            border: 1px solid #D8CCB9;
            border-radius: 6px;
            padding: 8px 14px;
            font-weight: 500;
            transition: border-color 140ms ease, box-shadow 140ms ease, background-color 140ms ease;
        }
        .st-key-main_nav_tabs button[role="tab"] * {
            color: inherit;
        }
        .st-key-main_nav_tabs button[role="tab"][aria-selected="true"] {
            background-color: #B9380E;
            color: #FFFFFF;
            border-color: #8F2A08;
            font-weight: 600;
        }
        /* Crisp hover border on all interactive buttons without layout shift */
        button:not(:disabled) {
            transition: border-color 140ms ease, box-shadow 140ms ease;
        }
        button:not(:disabled):hover {
            border-color: #B9380E !important;
            box-shadow: 0 0 0 1.5px #B9380E !important;
        }
        .st-key-hero_cta_night button:not(:disabled):hover,
        .st-key-main_nav_tabs button[role="tab"][aria-selected="true"]:hover {
            border-color: #1C1917 !important;
            box-shadow: 0 0 0 1.5px #1C1917 !important;
        }
        button:focus-visible {
            outline: 2px solid #B9380E !important;
            outline-offset: 2px !important;
        }
        </style>
        """
    )


def main() -> None:
    st.set_page_config(
        page_title="Zippto Night Owl — unit economics & fee experiment",
        page_icon=":material/dark_mode:",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_studio_interaction_styles()

    artifacts = get_static_artifacts()
    cities, hour_bands, weeks, exp_groups, refund_opt = render_sidebar(artifacts["cost_sheet"])

    render_editorial_masthead(artifacts, cities, hour_bands, weeks, exp_groups, refund_opt)

    st.space("small")
    with st.container(key="main_nav_tabs"):
        tabs = st.tabs(
            [
                ":material/analytics: 1. Overview",
                ":material/account_tree: 2. Drill-Down (City > Store > Hour > Orders)",
                ":material/account_balance: 3. Unit Economics & Scenarios",
                ":material/science: 4. Experiment & Novelty",
                ":material/fact_check: 5. 12 Questions & Data Quality",
                ":material/insights: 6. Bonus: Day Orders & Forecast",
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
        with tabs[5]:
            render_tab_bonus(artifacts["bonus_summary"], artifacts["bonus_daily"])

    render_page_guide()


if __name__ == "__main__":
    main()
