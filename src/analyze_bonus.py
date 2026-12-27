"""Phase 8 (Bonus): Day orders of night users & 4-week night demand forecast by city.

- Strictly processed-only: reads data/processed/*.parquet via sql/08_bonus_day_orders.sql and
  sql/09_bonus_night_daily.sql, plus previously generated outputs/unit_economics_summary.json and
  outputs/experiment_deep_dive.json (break-even targets and Phase 5 cross-checks). Zero data/raw use.
- Analysis 1A (OBSERVATIONAL): difference-in-differences of day orders per user per week,
  night users vs. non-night users, before (W1-8) vs. after (W9-16) launch. Night users chose
  themselves, so this is NOT causal.
- Analysis 1B (CAUSAL, RCT only): day orders per assigned user since launch, free_delivery vs.
  control (all 42,000 assigned users). Measures the fee offer, NOT the effect of launching nights.
- Analysis 2: daily night orders by city (56 days), seasonal naive vs. damped-trend ETS on a
  14-day holdout, pooled-MAE model choice, 28-day forecast with simulated paths, fee-restored
  ASSUMPTION scenario (Weeks 15-16 main, 8-week sensitivity), and 28-day-average forecast per
  store-night vs. each city's break-even using an 80% interval of the 28-day average.
"""

from __future__ import annotations

import csv
import json
import math
import os
import warnings
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

REPO_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
OUT_DIR = REPO_ROOT / "outputs"
SQL_DAY = REPO_ROOT / "sql" / "08_bonus_day_orders.sql"
SQL_DAILY = REPO_ROOT / "sql" / "09_bonus_night_daily.sql"

SUMMARY_JSON = OUT_DIR / "bonus_summary.json"
DAILY_CSV = OUT_DIR / "bonus_daily_forecast.csv"
HOLDOUT_CSV = OUT_DIR / "bonus_holdout_metrics.csv"
CITY_CSV = OUT_DIR / "bonus_city_forecast_vs_breakeven.csv"
DID_CITY_CSV = OUT_DIR / "bonus_did_by_city.csv"
FORECAST_SVG = OUT_DIR / "bonus_night_forecast.svg"

HOLDOUT_DAYS = 14
HORIZON_DAYS = 28
SEASON = 7
N_SIM = 5000
SEED = 20261122
SIGNUP_CUTOFF = date(2026, 8, 3)
CITY_ORDER = ["Bengaluru", "Mumbai", "Hyderabad", "Gurugram"]
MODEL_SNAIVE = "seasonal_naive"
MODEL_ETS = "ets_damped_trend_weekly"
MODEL_LABELS = {
    MODEL_SNAIVE: "Seasonal naive (weekly)",
    MODEL_ETS: "ETS: additive error, damped trend, weekly seasonality",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def to_builtin(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): to_builtin(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_builtin(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        v = float(obj)
        return None if math.isnan(v) else v
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (date, pd.Timestamp)):
        return obj.isoformat()[:10]
    if isinstance(obj, float) and math.isnan(obj):
        return None
    return obj


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    keys: list[str] = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: to_builtin(r.get(k)) for k in keys})


def welch(a: np.ndarray, b: np.ndarray) -> dict[str, float]:
    """Welch two-sample comparison of means (a minus b) with 95% CI."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    na, nb = len(a), len(b)
    ma, mb = a.mean(), b.mean()
    va, vb = a.var(ddof=1) / na, b.var(ddof=1) / nb
    se = math.sqrt(va + vb)
    df = (va + vb) ** 2 / (va**2 / (na - 1) + vb**2 / (nb - 1))
    diff = ma - mb
    t = diff / se
    tcrit = stats.t.ppf(0.975, df)
    p = 2 * stats.t.sf(abs(t), df)
    out = {
        "n_a": na,
        "n_b": nb,
        "mean_a": ma,
        "mean_b": mb,
        "diff": diff,
        "se": se,
        "df": df,
        "ci_low": diff - tcrit * se,
        "ci_high": diff + tcrit * se,
        "t_stat": t,
        "p_value": p,
    }
    if mb != 0:
        out["pct_lift"] = 100.0 * diff / mb
        out["ci_pct_low"] = 100.0 * out["ci_low"] / mb
        out["ci_pct_high"] = 100.0 * out["ci_high"] / mb
    return out


def compute_mape_pct(actual: np.ndarray, pred: np.ndarray) -> float | None:
    """Mean absolute percentage error (%), excluding zero-actual days to avoid division by zero."""
    actual = np.asarray(actual, dtype=float)
    pred = np.asarray(pred, dtype=float)
    nz = actual != 0.0
    if not np.any(nz):
        return None
    return float(100.0 * np.mean(np.abs(actual[nz] - pred[nz]) / np.abs(actual[nz])))


def label_vs_breakeven(p10: float, p90: float, be: float | None) -> str:
    if be is None:
        return "not achievable"
    if p90 < be:
        return "below"
    if p10 > be:
        return "above"
    return "straddles"


# ---------------------------------------------------------------------------
# Analysis 1: day orders of night users (observational) + RCT day orders (causal)
# ---------------------------------------------------------------------------
def did_block(panel: pd.DataFrame) -> dict[str, Any]:
    night = panel[panel["is_night_user"]]
    non = panel[~panel["is_night_user"]]
    w = welch(night["day_change_per_week"].to_numpy(), non["day_change_per_week"].to_numpy())
    groups = []
    for name, g in (("night_users", night), ("non_night_users", non)):
        groups.append(
            {
                "group": name,
                "n_users": len(g),
                "day_orders_pre_per_week": g["day_orders_pre_per_week"].mean(),
                "day_orders_post_per_week": g["day_orders_post_per_week"].mean(),
                "day_change_per_week": g["day_change_per_week"].mean(),
                "pct_change": 100.0 * g["day_change_per_week"].mean() / g["day_orders_pre_per_week"].mean()
                if g["day_orders_pre_per_week"].mean() > 0
                else None,
            }
        )
    pre_gap = welch(night["day_orders_pre_per_week"].to_numpy(), non["day_orders_pre_per_week"].to_numpy())
    return {
        "groups": groups,
        "did_diff_per_week": w["diff"],
        "did_se": w["se"],
        "did_df": w["df"],
        "did_ci_low": w["ci_low"],
        "did_ci_high": w["ci_high"],
        "did_p_value": w["p_value"],
        "did_pct_of_night_users_pre_level": 100.0 * w["diff"] / groups[0]["day_orders_pre_per_week"],
        "pre_launch_level_gap_per_week": pre_gap["diff"],
        "pre_launch_level_gap_ci": [pre_gap["ci_low"], pre_gap["ci_high"]],
        "pre_launch_level_gap_p_value": pre_gap["p_value"],
    }


def analyse_day_orders(con: duckdb.DuckDBPyConnection, exp_json: dict[str, Any]) -> dict[str, Any]:
    panel = con.execute("SELECT * FROM v_bonus_user_panel").df()
    panel["is_night_user"] = panel["is_night_user"].astype(bool)
    panel["signup_date"] = pd.to_datetime(panel["signup_date"]).dt.date

    overall = did_block(panel)

    by_city = []
    for city in CITY_ORDER:
        b = did_block(panel[panel["city"] == city])
        by_city.append(
            {
                "city": city,
                "n_night_users": b["groups"][0]["n_users"],
                "n_non_night_users": b["groups"][1]["n_users"],
                "night_pre_per_week": b["groups"][0]["day_orders_pre_per_week"],
                "night_post_per_week": b["groups"][0]["day_orders_post_per_week"],
                "non_night_pre_per_week": b["groups"][1]["day_orders_pre_per_week"],
                "non_night_post_per_week": b["groups"][1]["day_orders_post_per_week"],
                "did_diff_per_week": b["did_diff_per_week"],
                "did_ci_low": b["did_ci_low"],
                "did_ci_high": b["did_ci_high"],
                "did_p_value": b["did_p_value"],
                "label": "EXPLORATORY",
            }
        )

    sens_panel = panel[panel["signup_date"] <= SIGNUP_CUTOFF]
    sens = did_block(sens_panel)
    sensitivity = {
        "rule": f"Customers who signed up on or before {SIGNUP_CUTOFF.isoformat()} (both periods fully observable)",
        "n_users": len(sens_panel),
        "n_users_all": len(panel),
        "identical_to_main": len(sens_panel) == len(panel),
        "did_diff_per_week": sens["did_diff_per_week"],
        "did_ci_low": sens["did_ci_low"],
        "did_ci_high": sens["did_ci_high"],
        "did_p_value": sens["did_p_value"],
    }

    observational = {
        "label": "OBSERVATIONAL — night users chose themselves; NOT a causal estimate",
        "definition_night_user": ">= 1 cleaned delivered night order (00:00-03:59 IST) since launch",
        "metric": "Day orders (04:00-23:59 IST) per user per week; pre = Weeks 1-8, post = Weeks 9-16",
        "estimator": "Mean per-user change (post - pre) for night users minus the same for non-night users; Welch 95% CI",
        **overall,
        "signup_sensitivity": sensitivity,
        "caveats": [
            "Night users are defined by behaviour after launch, so customers who became more active anyway are more likely to be classed as night users (selection on the outcome period).",
            (
                f"Pre-launch day orders differed by {overall['pre_launch_level_gap_per_week']:+.4f}/user/week "
                f"(95% CI [{overall['pre_launch_level_gap_ci'][0]:+.4f}, {overall['pre_launch_level_gap_ci'][1]:+.4f}], "
                f"p = {overall['pre_launch_level_gap_p_value']:.4f}): no significant difference was detected at baseline, "
                "but self-selection still prevents a causal claim."
            ),
            "The free_delivery offer reached both groups, so their changes also include the fee offer.",
            "City splits are exploratory.",
        ],
    }

    # 1B: Causal (RCT only) — day orders per assigned user since launch, free_delivery vs control
    t = panel[panel["experiment_group"] == "free_delivery"]
    c = panel[panel["experiment_group"] == "control"]
    w = welch(t["day_orders_post"].to_numpy(), c["day_orders_post"].to_numpy())

    # CUPED secondary: covariate = each user's pre-launch day orders (pooled theta)
    x = panel["day_orders_pre"].to_numpy(dtype=float)
    y = panel["day_orders_post"].to_numpy(dtype=float)
    theta = float(np.cov(y, x, ddof=1)[0, 1] / np.var(x, ddof=1))
    y_adj = y - theta * (x - x.mean())
    is_t = (panel["experiment_group"] == "free_delivery").to_numpy()
    wc = welch(y_adj[is_t], y_adj[~is_t])

    p5 = next(r for r in exp_json["cannibalisation_24h"]["rows"] if r["column"] == "day_orders")
    causal = {
        "label": "CAUSAL (randomised experiment) — measures the ₹0 vs ₹25 night fee offer, NOT the effect of launching night delivery",
        "metric": "Day orders (04:00-23:59 IST) per assigned user over Weeks 9-16 (8 weeks); zero-order users included",
        "n_free_delivery": w["n_a"],
        "n_control": w["n_b"],
        "mean_free_delivery": w["mean_a"],
        "mean_control": w["mean_b"],
        "diff": w["diff"],
        "pct_lift": w["pct_lift"],
        "ci_low": w["ci_low"],
        "ci_high": w["ci_high"],
        "ci_pct_low": w["ci_pct_low"],
        "ci_pct_high": w["ci_pct_high"],
        "p_value": w["p_value"],
        "cuped": {
            "covariate": "Pre-launch (Weeks 1-8) day orders per user",
            "theta": theta,
            "diff": wc["diff"],
            "ci_low": wc["ci_low"],
            "ci_high": wc["ci_high"],
            "p_value": wc["p_value"],
        },
        "phase5_crosscheck_day_orders_diff": p5["diff"],
        "phase5_crosscheck_matches": abs(p5["diff"] - w["diff"]) < 1e-9,
    }
    return {"observational": observational, "causal": causal, "by_city": by_city}


# ---------------------------------------------------------------------------
# Analysis 2: forecasting
# ---------------------------------------------------------------------------
def snaive_fit_simulate(y: np.ndarray, h: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray, float]:
    """Seasonal naive point forecast + simulated paths (errors accumulate per weekday)."""
    resid = y[SEASON:] - y[:-SEASON]
    sigma = float(math.sqrt(np.mean(resid**2)))
    last = y[-SEASON:]
    point = np.array([last[i % SEASON] for i in range(h)], dtype=float)
    paths = np.tile(last.astype(float), (N_SIM, 1))
    for _ in range(h):
        new = paths[:, -SEASON] + rng.normal(0.0, sigma, N_SIM)
        paths = np.column_stack([paths, new])
    sims = np.clip(paths[:, SEASON:], 0.0, None)
    return point, sims, sigma


def ets_fit_simulate(y: np.ndarray, start: date, h: int, seed: int) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    from statsmodels.tsa.exponential_smoothing.ets import ETSModel

    idx = pd.date_range(start, periods=len(y), freq="D")
    series = pd.Series(y.astype(float), index=idx)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        model = ETSModel(
            series,
            error="add",
            trend="add",
            damped_trend=True,
            seasonal="add",
            seasonal_periods=SEASON,
        )
        res = model.fit(disp=False, maxiter=2000)
        point = np.asarray(res.forecast(h), dtype=float)
        sims_df = res.simulate(nsimulations=h, repetitions=N_SIM, anchor="end", rng=np.random.default_rng(seed))
    sims = np.clip(np.asarray(sims_df, dtype=float).T, 0.0, None)  # shape (N_SIM, h)
    info = {
        "aic": float(res.aic),
        "params": {k: float(v) for k, v in res.params.items()},
        "warnings": sorted({str(w.message)[:160] for w in caught}),
    }
    return point, sims, info


def fit_simulate(model: str, y: np.ndarray, start: date, h: int, rng: np.random.Generator, seed: int):
    if model == MODEL_SNAIVE:
        point, sims, sigma = snaive_fit_simulate(y, h, rng)
        return point, sims, {"sigma_seasonal_residual": sigma}
    return ets_fit_simulate(y, start, h, seed)


def analyse_forecast(con: duckdb.DuckDBPyConnection, ue: dict[str, Any], exp_json: dict[str, Any]) -> dict[str, Any]:
    daily = con.execute("SELECT * FROM v_bonus_night_daily").df()
    daily["order_date"] = pd.to_datetime(daily["order_date"]).dt.date
    users = con.execute("SELECT * FROM v_bonus_city_users").df().set_index("city")
    n_stores = (
        con.execute(
            "SELECT city, COUNT(*) AS n FROM read_parquet('data/processed/stores.parquet') WHERE night_enabled GROUP BY city"
        )
        .df()
        .set_index("city")["n"]
        .to_dict()
    )

    first_day = min(daily["order_date"])
    last_day = max(daily["order_date"])
    n_days = len(sorted(set(daily["order_date"])))
    train_end = last_day - timedelta(days=HOLDOUT_DAYS)
    holdout_start = train_end + timedelta(days=1)
    fc_start = last_day + timedelta(days=1)
    fc_end = last_day + timedelta(days=HORIZON_DAYS)
    fc_dates = [fc_start + timedelta(days=i) for i in range(HORIZON_DAYS)]
    ho_dates = [holdout_start + timedelta(days=i) for i in range(HOLDOUT_DAYS)]

    series = {
        city: daily[daily["city"] == city].sort_values("order_date")["night_orders"].to_numpy(dtype=float)
        for city in CITY_ORDER
    }

    # ---- Holdout evaluation (models fit on training window only) ----
    rng = np.random.default_rng(SEED)
    holdout_rows: list[dict[str, Any]] = []
    holdout_paths: dict[tuple[str, str], dict[str, Any]] = {}
    model_info: dict[str, dict[str, Any]] = {}
    for model in (MODEL_SNAIVE, MODEL_ETS):
        for ci, city in enumerate(CITY_ORDER):
            y = series[city]
            y_train, y_test = y[:-HOLDOUT_DAYS], y[-HOLDOUT_DAYS:]
            point, sims, info = fit_simulate(model, y_train, first_day, HOLDOUT_DAYS, rng, SEED + ci)
            model_info[f"holdout::{model}::{city}"] = info
            err = y_test - point
            p10, p90 = np.percentile(sims, 10, axis=0), np.percentile(sims, 90, axis=0)
            p025, p975 = np.percentile(sims, 2.5, axis=0), np.percentile(sims, 97.5, axis=0)
            avg_sims = sims.mean(axis=1)
            a10, a90 = np.percentile(avg_sims, [10, 90])
            holdout_rows.append(
                {
                    "model": model,
                    "city": city,
                    "mae": float(np.mean(np.abs(err))),
                    "rmse": float(np.sqrt(np.mean(err**2))),
                    "mape_pct": compute_mape_pct(y_test, point),
                    "mape_zero_days_excluded": int(np.sum(y_test == 0.0)),
                    "coverage_80_pct": float(100 * np.mean((y_test >= p10) & (y_test <= p90))),
                    "coverage_95_pct": float(100 * np.mean((y_test >= p025) & (y_test <= p975))),
                    "holdout_avg_actual": float(y_test.mean()),
                    "holdout_avg_point": float(point.mean()),
                    "holdout_avg_p10": float(a10),
                    "holdout_avg_p90": float(a90),
                    "holdout_avg_in_80": bool(a10 <= y_test.mean() <= a90),
                }
            )
            holdout_paths[(model, city)] = {"point": point, "p10": p10, "p90": p90, "actual": y_test}

    pooled = {}
    for model in (MODEL_SNAIVE, MODEL_ETS):
        errs = np.concatenate([np.abs(holdout_paths[(model, c)]["actual"] - holdout_paths[(model, c)]["point"]) for c in CITY_ORDER])
        sq = np.concatenate([(holdout_paths[(model, c)]["actual"] - holdout_paths[(model, c)]["point"]) ** 2 for c in CITY_ORDER])
        rows = [r for r in holdout_rows if r["model"] == model]
        pooled[model] = {
            "pooled_mae": float(errs.mean()),
            "pooled_rmse": float(np.sqrt(sq.mean())),
            "mean_coverage_80_pct": float(np.mean([r["coverage_80_pct"] for r in rows])),
            "mean_coverage_95_pct": float(np.mean([r["coverage_95_pct"] for r in rows])),
        }
    chosen = min(pooled, key=lambda m: pooled[m]["pooled_mae"])

    # ---- Fee-restored ASSUMPTION factors (applied ONLY to the free_delivery share of the forecast) ----
    def fee_factor(city: str, weeks: list[int]) -> dict[str, Any]:
        d = daily[(daily["city"] == city) & (daily["week_num"].isin(weeks))]
        tot = float(d["night_orders"].sum())
        ctrl = float(d["night_orders_control"].sum())
        fd = float(d["night_orders_free_delivery"].sum())
        sn = float(d["store_nights"].sum())
        total_u = float(users.loc[city, "total_users"])
        ctrl_u = float(users.loc[city, "control_users"])
        fd_u = total_u - ctrl_u
        scale = total_u / ctrl_u
        expected_fd = ctrl * (fd_u / ctrl_u)
        fd_drop_factor = expected_fd / fd if fd > 0 else 1.0
        expected_tot = ctrl + expected_fd
        return {
            "actual_orders": tot,
            "control_orders": ctrl,
            "free_delivery_orders": fd,
            "user_scale": scale,
            "fd_user_to_ctrl_ratio": fd_u / ctrl_u,
            "expected_fd_orders_fee_restored": expected_fd,
            "expected_orders_fee_restored": expected_tot,
            "fd_order_factor": fd_drop_factor,
            "fd_order_change_pct": 100.0 * (fd_drop_factor - 1.0),
            "is_noise_above_one": bool(fd_drop_factor > 1.0),
            "actual_density": tot / sn,
            "expected_density": expected_tot / sn,
        }

    # Exact observed free_delivery order share in the forecast baseline (last observed week, repeated by seasonal naive)
    last_week_num = int(daily["week_num"].max())
    fd_share_by_city: dict[str, dict[str, Any]] = {}
    for city in CITY_ORDER:
        dw = daily[(daily["city"] == city) & (daily["week_num"] == last_week_num)].sort_values("order_date")
        tot_arr = dw["night_orders"].to_numpy(dtype=float)
        fd_arr = dw["night_orders_free_delivery"].to_numpy(dtype=float)
        daily_share = np.where(tot_arr > 0, fd_arr / np.maximum(tot_arr, 1.0), 0.5)
        fd_share_by_city[city] = {
            "week_num": last_week_num,
            "pooled_fd_share": float(fd_arr.sum() / tot_arr.sum()) if tot_arr.sum() > 0 else 0.5,
            "weekday_fd_shares": daily_share,
        }

    fee_main = {c: fee_factor(c, [15, 16]) for c in CITY_ORDER}
    fee_sens = {c: fee_factor(c, list(range(9, 17))) for c in CITY_ORDER}

    be = {(r["city"], r["fee_regime"]): r for r in ue["breakeven_by_city"]}

    # ---- Final forecast: refit chosen (and comparison) model on all 56 days ----
    daily_rows: list[dict[str, Any]] = []
    city_rows: list[dict[str, Any]] = []
    for city in CITY_ORDER:
        y = series[city]
        hist_dates = sorted(daily[daily["city"] == city]["order_date"])
        for d_, v in zip(hist_dates, y):
            daily_rows.append({"city": city, "date": d_, "kind": "actual", "model": "", "night_orders": v})
        for model, (p, p10, p90) in (
            (m, (holdout_paths[(m, city)]["point"], holdout_paths[(m, city)]["p10"], holdout_paths[(m, city)]["p90"]))
            for m in (MODEL_SNAIVE, MODEL_ETS)
        ):
            for i, d_ in enumerate(ho_dates):
                daily_rows.append(
                    {"city": city, "date": d_, "kind": "holdout_forecast", "model": model, "point": p[i], "p10": p10[i], "p90": p90[i]}
                )

    fc_store: dict[str, Any] = {}
    for ci, city in enumerate(CITY_ORDER):
        y = series[city]
        for model in (MODEL_SNAIVE, MODEL_ETS):
            point, sims, info = fit_simulate(model, y, first_day, HORIZON_DAYS, rng, SEED + 100 + ci)
            model_info[f"final::{model}::{city}"] = info
            p10, p90 = np.percentile(sims, 10, axis=0), np.percentile(sims, 90, axis=0)
            p025, p975 = np.percentile(sims, 2.5, axis=0), np.percentile(sims, 97.5, axis=0)
            for i, d_ in enumerate(fc_dates):
                daily_rows.append(
                    {
                        "city": city,
                        "date": d_,
                        "kind": "forecast",
                        "model": model,
                        "point": point[i],
                        "p10": p10[i],
                        "p90": p90[i],
                        "p2_5": p025[i],
                        "p97_5": p975[i],
                        "chosen": model == chosen,
                    }
                )
            fc_store[(model, city)] = {"point": point, "sims": sims}

        ns = int(n_stores[city])
        point = fc_store[(chosen, city)]["point"]
        sims = fc_store[(chosen, city)]["sims"]
        avg_sims = sims.mean(axis=1)  # 28-day average per simulated path (no averaging of daily bounds)
        avg_pt = float(point.mean())
        a10, a90 = (float(v) for v in np.percentile(avg_sims, [10, 90]))

        row: dict[str, Any] = {
            "city": city,
            "model": chosen,
            "night_stores": ns,
            "hist_avg_daily_orders_56d": float(y.mean()),
            "hist_avg_daily_orders_last_14d": float(y[-HOLDOUT_DAYS:].mean()),
            "fc_avg_daily_orders": avg_pt,
            "fc_avg_daily_orders_p10": a10,
            "fc_avg_daily_orders_p90": a90,
            "fc_total_orders_28d": float(point.sum()),
            "fc_per_sn": avg_pt / ns,
            "fc_per_sn_p10": a10 / ns,
            "fc_per_sn_p90": a90 / ns,
        }
        fd_info = fd_share_by_city[city]
        # Per-day free_delivery order share over the 28-day forecast (control share stays multiplied by 1.0)
        if chosen == MODEL_SNAIVE:
            wd_shares = fd_info["weekday_fd_shares"]
            p_fd = np.array([wd_shares[i % SEASON] for i in range(HORIZON_DAYS)], dtype=float)
        else:
            p_fd = np.full(HORIZON_DAYS, fd_info["pooled_fd_share"], dtype=float)
        row["forecast_fd_share"] = fd_info["pooled_fd_share"]
        row["forecast_ctrl_share"] = 1.0 - fd_info["pooled_fd_share"]

        for tag, fee in (("fee_main_w15_16", fee_main[city]), ("fee_sens_8w", fee_sens[city])):
            f_fd = float(fee["fd_order_factor"])
            # Apply drop factor ONLY to the free_delivery share; control share is untouched (× 1.0)
            day_mult = (1.0 - p_fd) + p_fd * f_fd
            pt_fee = point * day_mult
            sims_fee = sims * day_mult[None, :]
            avg_fee_sims = sims_fee.mean(axis=1)
            row[f"{tag}_fd_factor"] = f_fd
            row[f"{tag}_fd_change_pct"] = float(fee["fd_order_change_pct"])
            row[f"{tag}_is_noise_above_one"] = bool(fee["is_noise_above_one"])
            row[f"{tag}_effective_total_factor"] = float(pt_fee.mean() / avg_pt) if avg_pt > 0 else 1.0
            row[f"{tag}_per_sn"] = float(pt_fee.mean()) / ns
            row[f"{tag}_per_sn_p10"] = float(np.percentile(avg_fee_sims, 10)) / ns
            row[f"{tag}_per_sn_p90"] = float(np.percentile(avg_fee_sims, 90)) / ns
        for opt in ("a", "b", "c"):
            be_bl = be[(city, "blended")].get(f"breakeven_orders_opt_{opt}_num")
            be_ct = be[(city, "control")].get(f"breakeven_orders_opt_{opt}_num")
            row[f"be_blended_opt_{opt}"] = be_bl
            row[f"be_control_opt_{opt}"] = be_ct
            row[f"label_baseline_opt_{opt}"] = label_vs_breakeven(row["fc_per_sn_p10"], row["fc_per_sn_p90"], be_bl)
            row[f"label_fee_main_opt_{opt}"] = label_vs_breakeven(
                row["fee_main_w15_16_per_sn_p10"], row["fee_main_w15_16_per_sn_p90"], be_ct
            )
            row[f"label_fee_sens_opt_{opt}"] = label_vs_breakeven(
                row["fee_sens_8w_per_sn_p10"], row["fee_sens_8w_per_sn_p90"], be_ct
            )
        city_rows.append(row)

    w15 = exp_json["novelty"]["s7_w15_16_sensitivity"]
    result = {
        "series": {
            "metric": "Daily cleaned delivered night orders (00:00-03:59 IST) by city",
            "first_date": first_day,
            "last_date": last_day,
            "n_days": n_days,
            "total_night_orders": float(sum(s.sum() for s in series.values())),
            "store_night_orders_total": float(daily["store_night_orders"].sum()),
        },
        "holdout": {
            "train_start": first_day,
            "train_end": train_end,
            "holdout_start": holdout_start,
            "holdout_end": last_day,
            "holdout_days": HOLDOUT_DAYS,
            "metrics": holdout_rows,
            "pooled": pooled,
            "selection_rule": "Single model for all cities: lower pooled holdout MAE across all 4 cities x 14 days (pre-specified)",
            "chosen_model": chosen,
            "chosen_model_label": MODEL_LABELS[chosen],
        },
        "models": {
            MODEL_SNAIVE: "Each day repeats the same weekday of the last observed week; intervals from simulated paths with normal errors scaled to past seasonal-naive residuals (errors accumulate each week ahead).",
            MODEL_ETS: "statsmodels ETSModel(error='add', trend='add', damped_trend=True, seasonal='add', seasonal_periods=7); intervals from 5,000 simulated paths.",
        },
        "horizon": {
            "start": fc_start,
            "end": fc_end,
            "days": HORIZON_DAYS,
            "n_simulated_paths": N_SIM,
            "note": (
                f"The 28-day forecast starts where the data ends ({last_day.strftime('%d %B %Y')}), covering "
                f"{fc_start.strftime('%d %B %Y')} to {fc_end.strftime('%d %B %Y')}. Those dates are already past, "
                "but no data after the last date is in this repo, so the forecast is NOT checked against actuals."
            ),
        },
        "interval_method_28d_average": (
            "80% interval of the 28-day average = 10th-90th percentile of the average of each simulated 28-day path "
            "(daily interval bounds are never averaged or added)."
        ),
        "fee_restored_scenario": {
            "label": "ASSUMPTION — not a finding",
            "method": (
                "For each city and reference window, the free_delivery factor is "
                "[control-arm orders × (free_delivery users / control users)] / free_delivery orders. "
                "This factor is applied ONLY to the free_delivery share of each simulated forecast day "
                "(from the last observed week's weekday-level order shares under seasonal naive); "
                "the control share is left unchanged (× 1.0). "
                "A factor above 1.0 is flagged as short-window noise rather than a real fee-increase demand boost."
            ),
            "main": {
                "basis": "Weeks 15-16 (lift had faded; Phase 5 S7_w15_16)",
                "phase5_fd_order_drop_pct": w15["s7_w15_16_2w_observed"]["fd_order_drop_pct"],
                "factors": fee_main,
            },
            "sensitivity": {
                "basis": "8-week average, Weeks 9-16 (Phase 4 S7)",
                "phase5_fd_order_drop_pct": w15["s7_8w_avg"]["fd_order_drop_pct"],
                "factors": fee_sens,
            },
            "caveats": [
                "Assumes users who had free delivery behave like the control arm once the ₹25 fee returns (no backlash from losing a perk).",
                "Applies the same assumption (no backlash, reference-window control rate persists) to every city while using each city's own free_delivery factor (a factor above 1.0, such as Bengaluru in Weeks 15–16, reflects 2-week sampling noise).",
                "The 80% interval reflects forecast uncertainty only, not uncertainty in the fee factor.",
            ],
        },
        "breakeven_comparison": {
            "baseline_uses": "Blended break-even (current 50/50 fee mix, 8-week Weeks 9–16 margin), Options A/B/C",
            "fee_restored_uses": "Control-arm (₹25 fee) break-even from the full 8-week control margin per order (Weeks 9–16, lower noise than a 2-week slice), Options A/B/C",
            "labels": "below = 80% interval entirely below break-even; above = entirely above; straddles = interval contains break-even",
            "source": "outputs/unit_economics_summary.json breakeven_by_city",
        },
        "city_forecast": city_rows,
        "model_fit_info": model_info,
        "caveats": [
            "8 weeks (56 days) is a short history: only 8 weekly cycles, and the last 14 days are used for the holdout.",
            "The history includes the free-delivery novelty fade and a 50/50 fee mix, so the trend may not continue.",
            "No holiday, payday or yearly seasonality can be learned from 8 weeks.",
            "Forecast dates (23 Nov - 20 Dec 2026) are already past but cannot be checked: no data after 22 Nov 2026 is in the repo.",
        ],
    }
    return {"result": result, "daily_rows": daily_rows}


# ---------------------------------------------------------------------------
# SVG chart (report): 2x2 small multiples, chosen model, with Opt A break-even line
# ---------------------------------------------------------------------------
def build_forecast_svg(daily_rows: list[dict[str, Any]], fc: dict[str, Any]) -> str:
    chosen = fc["holdout"]["chosen_model"]
    W, H = 920, 415
    pw, ph = 415, 140
    origins = [(52, 42), (496, 42), (52, 228), (496, 228)]
    city_be = {r["city"]: r["be_blended_opt_a"] * r["night_stores"] for r in fc["city_forecast"]}
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Segoe UI, Arial, sans-serif">',
        f'<rect x="0" y="0" width="{W}" height="{H}" fill="#ffffff"/>',
        f'<text x="{W/2}" y="18" text-anchor="middle" font-size="13.5" font-weight="700" fill="#0f172a">'
        f"Daily night orders by city: 56 days actual + 28-day forecast ({MODEL_LABELS[chosen]}, 80% band)</text>",
    ]
    for (ox, oy), city in zip(origins, CITY_ORDER):
        act = [r for r in daily_rows if r["city"] == city and r["kind"] == "actual"]
        fcr = [r for r in daily_rows if r["city"] == city and r["kind"] == "forecast" and r["model"] == chosen]
        vals = [r["night_orders"] for r in act] + [r["p90"] for r in fcr] + [r["p10"] for r in fcr] + [city_be[city]]
        ymax = max(vals) * 1.12
        ymin = 0.0
        n = len(act) + len(fcr)

        def X(i: int) -> float:
            return ox + pw * i / (n - 1)

        def Y(v: float) -> float:
            return oy + ph - ph * (v - ymin) / (ymax - ymin)

        parts.append(f'<text x="{ox}" y="{oy - 6}" font-size="11.5" font-weight="700" fill="#0f172a">{city}</text>')
        parts.append(f'<rect x="{ox}" y="{oy}" width="{pw}" height="{ph}" fill="#f8fafc" stroke="#cbd5e1" stroke-width="0.8"/>')
        for frac in (0.0, 0.5, 1.0):
            v = ymin + frac * (ymax - ymin)
            parts.append(f'<text x="{ox - 4}" y="{Y(v) + 3:.1f}" text-anchor="end" font-size="8.8" fill="#475569">{v:.0f}</text>')
        # band
        band = [f"{X(len(act) + i):.1f},{Y(r['p90']):.1f}" for i, r in enumerate(fcr)] + [
            f"{X(len(act) + i):.1f},{Y(r['p10']):.1f}" for i, r in reversed(list(enumerate(fcr)))
        ]
        band_pts = " ".join(band)
        parts.append(f'<polygon points="{band_pts}" fill="#fbd5c5" stroke="none"/>')
        act_pts = " ".join(f"{X(i):.1f},{Y(r['night_orders']):.1f}" for i, r in enumerate(act))
        fc_pts = " ".join(f"{X(len(act) + i):.1f},{Y(r['point']):.1f}" for i, r in enumerate(fcr))
        parts.append(f'<polyline points="{act_pts}" fill="none" stroke="#1c1917" stroke-width="1.4"/>')
        parts.append(f'<polyline points="{fc_pts}" fill="none" stroke="#b9380e" stroke-width="1.8"/>')
        parts.append(
            f'<line x1="{ox}" x2="{ox + pw}" y1="{Y(city_be[city]):.1f}" y2="{Y(city_be[city]):.1f}" '
            'stroke="#2f5d50" stroke-width="1.2" stroke-dasharray="5,3"/>'
        )
        parts.append(
            f'<text x="{ox + pw - 4}" y="{Y(city_be[city]) - 4:.1f}" text-anchor="end" font-size="8.8" fill="#2f5d50">'
            f"Opt A blended break-even ({city_be[city]:.0f}/day)</text>"
        )
        parts.append(
            f'<line x1="{X(len(act) - 0.5):.1f}" x2="{X(len(act) - 0.5):.1f}" y1="{oy}" y2="{oy + ph}" '
            'stroke="#94a3b8" stroke-width="0.8" stroke-dasharray="2,2"/>'
        )
        parts.append(f'<text x="{ox}" y="{oy + ph + 13}" font-size="8.8" fill="#475569">{act[0]["date"]}</text>')
        parts.append(
            f'<text x="{ox + pw}" y="{oy + ph + 13}" text-anchor="end" font-size="8.8" fill="#475569">{fcr[-1]["date"]}</text>'
        )
    parts.append(
        f'<text x="{W/2}" y="{H - 10}" text-anchor="middle" font-size="9.5" fill="#475569">'
        "Black = actual; terracotta = forecast with 80% daily band; green dashed = Opt A blended break-even x night stores. "
        "Forecast dates are past but not checked against actuals.</text>"
    )
    parts.append("</svg>")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def run_bonus() -> dict[str, Any]:
    os.chdir(REPO_ROOT)
    ue = json.loads((OUT_DIR / "unit_economics_summary.json").read_text(encoding="utf-8"))
    exp_json = json.loads((OUT_DIR / "experiment_deep_dive.json").read_text(encoding="utf-8"))
    con = duckdb.connect()
    try:
        con.execute(SQL_DAY.read_text(encoding="utf-8"))
        con.execute(SQL_DAILY.read_text(encoding="utf-8"))
        day = analyse_day_orders(con, exp_json)
        fc_pack = analyse_forecast(con, ue, exp_json)
    finally:
        con.close()

    fc = fc_pack["result"]
    summary = {
        "meta": {
            "phase": "Phase 8 (Bonus)",
            "source": "data/processed/ only (zero data/raw dependency)",
            "sql_files": ["sql/08_bonus_day_orders.sql", "sql/09_bonus_night_daily.sql"],
            "uses_outputs": ["outputs/unit_economics_summary.json", "outputs/experiment_deep_dive.json"],
            "random_seed": SEED,
        },
        "day_orders": day,
        "forecast": fc,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    SUMMARY_JSON.write_text(json.dumps(to_builtin(summary), indent=2, ensure_ascii=False), encoding="utf-8")
    write_csv(DAILY_CSV, fc_pack["daily_rows"])
    write_csv(HOLDOUT_CSV, fc["holdout"]["metrics"])
    write_csv(CITY_CSV, fc["city_forecast"])
    write_csv(DID_CITY_CSV, day["by_city"])
    FORECAST_SVG.write_text(build_forecast_svg(fc_pack["daily_rows"], fc), encoding="utf-8")
    return summary


def main() -> None:
    s = run_bonus()
    obs = s["day_orders"]["observational"]
    cau = s["day_orders"]["causal"]
    fc = s["forecast"]
    print(f"DiD (observational): {obs['did_diff_per_week']:+.4f} day orders/user/week "
          f"[{obs['did_ci_low']:+.4f}, {obs['did_ci_high']:+.4f}], p={obs['did_p_value']:.3g}")
    print(f"RCT day orders/assigned user: {cau['diff']:+.4f} ({cau['pct_lift']:+.2f}%) "
          f"[{cau['ci_low']:+.4f}, {cau['ci_high']:+.4f}], p={cau['p_value']:.4f}; Phase 5 match={cau['phase5_crosscheck_matches']}")
    print("Pooled holdout:", json.dumps(to_builtin(fc["holdout"]["pooled"])), "chosen:", fc["holdout"]["chosen_model"])
    for r in fc["city_forecast"]:
        print(
            f"{r['city']}: {r['fc_per_sn']:.2f} [{r['fc_per_sn_p10']:.2f}, {r['fc_per_sn_p90']:.2f}] vs BE A {r['be_blended_opt_a']} -> {r['label_baseline_opt_a']}; "
            f"fee W15-16 {r['fee_main_w15_16_per_sn']:.2f} [{r['fee_main_w15_16_per_sn_p10']:.2f}, {r['fee_main_w15_16_per_sn_p90']:.2f}] vs ctrl BE A {r['be_control_opt_a']} -> {r['label_fee_main_opt_a']}"
        )
    print(f"Wrote {SUMMARY_JSON}, {DAILY_CSV}, {HOLDOUT_CSV}, {CITY_CSV}, {DID_CITY_CSV}, {FORECAST_SVG}")


if __name__ == "__main__":
    main()
