"""Read-only profiling script for all 9 files in data/raw/.

Never writes to or modifies data/raw/. Produces structured metrics in
outputs/data_profile_metrics.json so every number in docs/data_profile.md
is code-backed.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "data" / "raw"
OUTPUT_JSON = REPO_ROOT / "outputs" / "data_profile_metrics.json"

LAUNCH_IST = pd.Timestamp("2026-09-28 00:00:00")
NIGHT_HOURS = {0, 1, 2, 3}

CSV_FILES = [
    "orders.csv",
    "customers.csv",
    "stores.csv",
    "riders.csv",
    "experiment_assignment.csv",
    "cost_rider_by_hour.csv",
]
OTHER_FILES = ["cost_sheet.json", "README.md", "questions.md"]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def to_builtin(obj: Any) -> Any:
    """Convert numpy/pandas scalars to plain Python JSON-serializable objects."""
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
    if isinstance(obj, pd.Timestamp):
        return None if pd.isna(obj) else obj.strftime("%Y-%m-%d %H:%M:%S")
    if pd.isna(obj) if not isinstance(obj, (str, bytes, dict, list)) else False:
        return None
    return obj


def classify_timestamp_pattern(val: str) -> str:
    if val == "":
        return "EMPTY"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", val):
        return "ISO_UTC_Z (YYYY-MM-DDTHH:MM:SSZ)"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", val):
        return "SPACE_NAIVE (YYYY-MM-DD HH:MM:SS)"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}", val):
        return "ISO_WITH_OFFSET"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}", val):
        return "SPACE_WITH_OFFSET"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", val):
        return "ISO_NAIVE"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", val):
        return "DATE_ONLY"
    return f"OTHER:{val[:30]}"


def normalize_city_in_memory(series: pd.Series) -> pd.Series:
    """Normalize known city spelling/case/whitespace variants in memory only."""
    cleaned = series.astype(str).str.strip().str.lower()
    mapping = {
        "bengaluru": "Bengaluru",
        "bangalore": "Bengaluru",
        "blr": "Bengaluru",
        "bengalore": "Bengaluru",
        "mumbai": "Mumbai",
        "bombay": "Mumbai",
        "mum": "Mumbai",
        "gurugram": "Gurugram",
        "gurgaon": "Gurugram",
        "ggn": "Gurugram",
        "hyderabad": "Hyderabad",
        "hyd": "Hyderabad",
        "hyderbad": "Hyderabad",
    }
    return cleaned.map(lambda x: mapping.get(x, series.name and x.title() or x))


def convert_created_at_to_ist(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Parse raw created_at strings; convert trailing-Z UTC timestamps to naive IST.

    Returns (ist_naive_timestamps, is_utc_z_mask).
    """
    raw = series.astype(str)
    is_utc_z = raw.str.endswith("Z")
    out = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")

    if is_utc_z.any():
        utc_dt = pd.to_datetime(raw[is_utc_z], format="%Y-%m-%dT%H:%M:%SZ", errors="coerce")
        out.loc[is_utc_z] = utc_dt + pd.Timedelta(hours=5, minutes=30)

    non_z = ~is_utc_z
    if non_z.any():
        ist_dt = pd.to_datetime(raw[non_z], format="%Y-%m-%d %H:%M:%S", errors="coerce")
        # Fallback for any other formats
        still_nat = non_z & ist_dt.reindex(series.index).isna()
        out.loc[non_z] = ist_dt
        if still_nat.any():
            fallback = pd.to_datetime(raw[still_nat], errors="coerce")
            if getattr(fallback.dt, "tz", None) is not None:
                fallback = fallback.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
            out.loc[still_nat] = fallback

    return out, is_utc_z


def profile_csv_table(con: duckdb.DuckDBPyConnection, filename: str) -> dict[str, Any]:
    path = RAW_DIR / filename
    raw_df = pd.read_csv(path, dtype=str, keep_default_na=False)
    # DuckDB inferred schema
    rel_desc = con.execute(
        f"DESCRIBE SELECT * FROM read_csv_auto('{path.as_posix()}', sample_size=-1)"
    ).fetchall()
    duckdb_types = {row[0]: row[1] for row in rel_desc}

    n_rows = len(raw_df)
    cols_info = []
    for col in raw_df.columns:
        s = raw_df[col]
        empty_cnt = int((s == "").sum())
        ws_only_cnt = int(((s != "") & (s.str.strip() == "")).sum())
        na_lit_cnt = int(s.str.strip().str.lower().isin({"null", "none", "na", "nan", "n/a"}).sum())
        non_empty = s[s != ""]
        distinct_raw = int(non_empty.nunique())
        distinct_trim = int(non_empty.str.strip().nunique())
        has_edge_ws = int((non_empty != non_empty.str.strip()).sum())

        info: dict[str, Any] = {
            "column": col,
            "duckdb_type": duckdb_types.get(col, "UNKNOWN"),
            "empty_count": empty_cnt,
            "empty_pct": round(100.0 * empty_cnt / n_rows, 4) if n_rows else 0.0,
            "whitespace_only_count": ws_only_cnt,
            "na_literal_count": na_lit_cnt,
            "distinct_non_empty_raw": distinct_raw,
            "distinct_non_empty_trimmed": distinct_trim,
            "values_with_leading_or_trailing_ws": has_edge_ws,
        }

        if distinct_raw <= 30:
            vc = s.value_counts(dropna=False)
            info["value_counts_raw"] = {repr(k): int(v) for k, v in vc.items()}
        else:
            top10 = s.value_counts(dropna=False).head(10)
            info["top_10_values_raw"] = {repr(k): int(v) for k, v in top10.items()}

        # Numeric summary if DuckDB inferred numeric
        dtype_upper = duckdb_types.get(col, "").upper()
        if any(t in dtype_upper for t in ("INT", "DOUBLE", "FLOAT", "DECIMAL", "BIGINT")):
            num = pd.to_numeric(s.replace("", np.nan), errors="coerce")
            valid = num.dropna()
            if len(valid) > 0:
                info["numeric_stats"] = {
                    "count": int(len(valid)),
                    "parse_failures": int((s != "").sum() - len(valid)),
                    "min": float(valid.min()),
                    "p01": float(valid.quantile(0.01)),
                    "p05": float(valid.quantile(0.05)),
                    "p25": float(valid.quantile(0.25)),
                    "p50": float(valid.quantile(0.50)),
                    "p75": float(valid.quantile(0.75)),
                    "p95": float(valid.quantile(0.95)),
                    "p99": float(valid.quantile(0.99)),
                    "p999": float(valid.quantile(0.999)),
                    "max": float(valid.max()),
                    "mean": float(valid.mean()),
                    "neg_count": int((valid < 0).sum()),
                    "zero_count": int((valid == 0).sum()),
                }

        # Date/timestamp range if date-like column
        col_low = col.lower()
        if col_low.endswith(("_at", "_date", "_time")) or col_low in {"date", "timestamp"}:
            if col == "created_at":
                ist_dt, _ = convert_created_at_to_ist(s)
                valid_dt = ist_dt.dropna()
                info["date_range_ist"] = {
                    "min": str(valid_dt.min()),
                    "max": str(valid_dt.max()),
                    "parse_failures": int(ist_dt.isna().sum()),
                }
                info["date_range_raw_lex"] = {
                    "min": str(non_empty.min()),
                    "max": str(non_empty.max()),
                }
            else:
                dt = pd.to_datetime(s.replace("", np.nan), errors="coerce")
                valid_dt = dt.dropna()
                if len(valid_dt) > 0:
                    info["date_range"] = {
                        "min": str(valid_dt.min()),
                        "max": str(valid_dt.max()),
                        "parse_failures": int((s != "").sum() - len(valid_dt)),
                    }

        cols_info.append(info)

    exact_dup_rows = int(raw_df.duplicated(keep="first").sum())
    return {
        "file": filename,
        "rows": n_rows,
        "columns_count": len(raw_df.columns),
        "column_names": list(raw_df.columns),
        "exact_full_row_duplicates": exact_dup_rows,
        "columns": cols_info,
    }


def main() -> None:
    all_files = sorted(p.name for p in RAW_DIR.iterdir() if p.is_file())
    inventory = []
    for fname in all_files:
        p = RAW_DIR / fname
        inventory.append(
            {
                "file": fname,
                "size_bytes": p.stat().st_size,
                "sha256": sha256_file(p),
            }
        )

    con = duckdb.connect(":memory:")

    # 1. Profile all 6 CSV tables
    tables_profile = {}
    for fname in CSV_FILES:
        tables_profile[fname] = profile_csv_table(con, fname)

    # Read config & docs
    cost_sheet = json.loads((RAW_DIR / "cost_sheet.json").read_text(encoding="utf-8"))
    readme_text = (RAW_DIR / "README.md").read_text(encoding="utf-8")
    questions_text = (RAW_DIR / "questions.md").read_text(encoding="utf-8")

    # Load all CSV tables raw for deep cross-table & anomaly profiling
    orders_raw = pd.read_csv(RAW_DIR / "orders.csv", dtype=str, keep_default_na=False)
    customers_raw = pd.read_csv(RAW_DIR / "customers.csv", dtype=str, keep_default_na=False)
    stores_raw = pd.read_csv(RAW_DIR / "stores.csv", dtype=str, keep_default_na=False)
    riders_raw = pd.read_csv(RAW_DIR / "riders.csv", dtype=str, keep_default_na=False)
    exp_raw = pd.read_csv(RAW_DIR / "experiment_assignment.csv", dtype=str, keep_default_na=False)
    cost_rider_raw = pd.read_csv(RAW_DIR / "cost_rider_by_hour.csv", dtype=str, keep_default_na=False)

    # Candidate key checks
    candidate_keys = {
        "orders.csv": {
            "rows": len(orders_raw),
            "distinct_order_id": int(orders_raw["order_id"].nunique()),
            "distinct_order_id_status": int(orders_raw[["order_id", "status"]].drop_duplicates().shape[0]),
            "distinct_full_row_raw": int(orders_raw.drop_duplicates().shape[0]),
        },
        "customers.csv": {
            "rows": len(customers_raw),
            "distinct_customer_id": int(customers_raw["customer_id"].nunique()),
            "duplicate_customer_id_rows": int(customers_raw.duplicated(subset=["customer_id"]).sum()),
        },
        "stores.csv": {
            "rows": len(stores_raw),
            "distinct_store_id": int(stores_raw["store_id"].nunique()),
            "duplicate_store_id_rows": int(stores_raw.duplicated(subset=["store_id"]).sum()),
        },
        "riders.csv": {
            "rows": len(riders_raw),
            "distinct_rider_id": int(riders_raw["rider_id"].nunique()),
            "duplicate_rider_id_rows": int(riders_raw.duplicated(subset=["rider_id"]).sum()),
        },
        "experiment_assignment.csv": {
            "rows": len(exp_raw),
            "distinct_customer_id": int(exp_raw["customer_id"].nunique()),
            "duplicate_customer_id_rows": int(exp_raw.duplicated(subset=["customer_id"]).sum()),
            "distinct_customer_group_pairs": int(
                exp_raw[["customer_id", "experiment_group"]].drop_duplicates().shape[0]
            ),
            "exact_full_row_duplicates": int(exp_raw.duplicated().sum()),
        },
        "cost_rider_by_hour.csv": {
            "rows": len(cost_rider_raw),
            "distinct_hour": int(cost_rider_raw["hour"].nunique()),
            "hours_present": sorted(int(h) for h in cost_rider_raw["hour"]),
        },
    }

    # Prepare in-memory augmented copy of orders (NEVER written back to data/raw)
    orders = orders_raw.copy()
    orders["raw_row_num"] = np.arange(2, len(orders) + 2)  # 1-indexed CSV line number (header=1)
    orders["ts_pattern"] = orders["created_at"].map(classify_timestamp_pattern)
    orders["created_at_ist"], orders["is_utc_z"] = convert_created_at_to_ist(orders["created_at"])
    orders["created_at_ist_str"] = orders["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
    orders["ist_hour"] = orders["created_at_ist"].dt.hour
    orders["ist_date"] = orders["created_at_ist"].dt.strftime("%Y-%m-%d")
    orders["is_night_ist"] = orders["ist_hour"].isin(NIGHT_HOURS)
    orders["since_launch_ist"] = orders["created_at_ist"] >= LAUNCH_IST

    # Raw (unconverted) hour/launch for comparison
    raw_dt_unconverted = pd.to_datetime(
        orders["created_at"].str.replace("T", " ", regex=False).str.replace("Z", "", regex=False),
        errors="coerce",
    )
    orders["raw_hour_unconverted"] = raw_dt_unconverted.dt.hour
    orders["is_night_raw_unconverted"] = orders["raw_hour_unconverted"].isin(NIGHT_HOURS)
    orders["since_launch_raw_unconverted"] = raw_dt_unconverted >= LAUNCH_IST

    # City variants & in-memory normalization
    raw_city_counts_orders = {
        repr(k): int(v) for k, v in orders["city"].value_counts(dropna=False).items()
    }
    raw_city_counts_customers = {
        repr(k): int(v) for k, v in customers_raw["city"].value_counts(dropna=False).items()
    }
    raw_city_counts_stores = {
        repr(k): int(v) for k, v in stores_raw["city"].value_counts(dropna=False).items()
    }
    raw_city_counts_riders = {
        repr(k): int(v) for k, v in riders_raw["city"].value_counts(dropna=False).items()
    }

    # Check every distinct raw city value in orders
    orders["city_norm"] = normalize_city_in_memory(orders["city"])
    city_norm_counts_orders = {
        repr(k): int(v) for k, v in orders["city_norm"].value_counts(dropna=False).items()
    }
    city_variant_mapping_check = (
        orders.groupby(["city", "city_norm"]).size().reset_index(name="rows")
        .sort_values(["city_norm", "rows"], ascending=[True, False])
    )
    city_variant_table = [
        {"raw_city": repr(r["city"]), "raw_city_str": r["city"], "normalized_city": r["city_norm"], "rows": int(r["rows"])}
        for _, r in city_variant_mapping_check.iterrows()
    ]

    # Numeric columns parsed
    for col in ["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]:
        orders[f"{col}_num"] = pd.to_numeric(orders[col].replace("", np.nan), errors="coerce")

    orders["is_test_bool"] = orders["is_test"].str.strip().str.lower() == "true"

    # =========================================================================
    # JOIN COVERAGE & CROSS-TABLE CONSISTENCY
    # =========================================================================
    cust_ids = set(customers_raw["customer_id"])
    store_ids = set(stores_raw["store_id"])
    rider_ids = set(riders_raw["rider_id"])
    exp_cust_ids = set(exp_raw["customer_id"])
    valid_hours = set(int(h) for h in cost_rider_raw["hour"])

    non_empty_rider = orders["rider_id"] != ""
    join_coverage = {
        "orders_to_customers": {
            "total_order_rows": len(orders),
            "empty_customer_id_rows": int((orders["customer_id"] == "").sum()),
            "matched_rows": int(orders["customer_id"].isin(cust_ids).sum()),
            "orphan_rows": int(((orders["customer_id"] != "") & (~orders["customer_id"].isin(cust_ids))).sum()),
            "distinct_order_customers": int(orders["customer_id"].nunique()),
            "distinct_orphan_customers": int(orders.loc[~orders["customer_id"].isin(cust_ids), "customer_id"].nunique()),
            "orphan_sample_ids": sorted(orders.loc[~orders["customer_id"].isin(cust_ids), "customer_id"].unique().tolist())[:10],
        },
        "orders_to_stores": {
            "total_order_rows": len(orders),
            "empty_store_id_rows": int((orders["store_id"] == "").sum()),
            "matched_rows": int(orders["store_id"].isin(store_ids).sum()),
            "orphan_rows": int(((orders["store_id"] != "") & (~orders["store_id"].isin(store_ids))).sum()),
            "orphan_sample_ids": sorted(orders.loc[~orders["store_id"].isin(store_ids), "store_id"].unique().tolist())[:10],
        },
        "orders_to_riders": {
            "total_order_rows": len(orders),
            "empty_rider_id_rows": int((~non_empty_rider).sum()),
            "empty_rider_id_by_status": {
                str(k): int(v) for k, v in orders.loc[~non_empty_rider, "status"].value_counts().items()
            },
            "non_empty_matched_rows": int((non_empty_rider & orders["rider_id"].isin(rider_ids)).sum()),
            "non_empty_orphan_rows": int((non_empty_rider & (~orders["rider_id"].isin(rider_ids))).sum()),
            "orphan_sample_ids": sorted(
                orders.loc[non_empty_rider & (~orders["rider_id"].isin(rider_ids)), "rider_id"].unique().tolist()
            )[:10],
        },
        "orders_to_experiment": {
            "total_order_rows": len(orders),
            "matched_rows": int(orders["customer_id"].isin(exp_cust_ids).sum()),
            "unmatched_rows": int((~orders["customer_id"].isin(exp_cust_ids)).sum()),
            "since_launch_night_matched_rows": int(
                (orders["since_launch_ist"] & orders["is_night_ist"] & orders["customer_id"].isin(exp_cust_ids)).sum()
            ),
            "since_launch_night_unmatched_rows": int(
                (orders["since_launch_ist"] & orders["is_night_ist"] & (~orders["customer_id"].isin(exp_cust_ids))).sum()
            ),
        },
        "customers_to_experiment": {
            "customers_total": len(cust_ids),
            "experiment_distinct_customers": len(exp_cust_ids),
            "customers_in_experiment": len(cust_ids & exp_cust_ids),
            "customers_not_in_experiment": len(cust_ids - exp_cust_ids),
            "experiment_orphan_customers": len(exp_cust_ids - cust_ids),
            "experiment_orphan_sample": sorted(list(exp_cust_ids - cust_ids))[:10],
        },
        "orders_to_cost_rider_by_hour": {
            "matched_rows": int(orders["ist_hour"].isin(valid_hours).sum()),
            "unmatched_rows": int((~orders["ist_hour"].isin(valid_hours)).sum()),
        },
    }

    # Cross-table city consistency
    store_city_map = dict(zip(stores_raw["store_id"], stores_raw["city"]))
    rider_city_map = dict(zip(riders_raw["rider_id"], riders_raw["city"]))
    cust_city_map = dict(zip(customers_raw["customer_id"], customers_raw["city"]))
    orders["store_city"] = orders["store_id"].map(store_city_map)
    orders["rider_city"] = orders["rider_id"].map(rider_city_map)
    orders["cust_city"] = orders["customer_id"].map(cust_city_map)

    store_mismatch = orders["store_city"].notna() & (orders["city_norm"] != orders["store_city"])
    rider_mismatch = orders["rider_city"].notna() & (orders["city_norm"] != orders["rider_city"])
    cust_mismatch = orders["cust_city"].notna() & (orders["city_norm"] != orders["cust_city"])
    city_consistency = {
        "orders_norm_city_vs_store_city_mismatch_rows": int(store_mismatch.sum()),
        "orders_norm_city_vs_rider_city_mismatch_rows": int(rider_mismatch.sum()),
        "orders_norm_city_vs_customer_city_mismatch_rows": int(cust_mismatch.sum()),
        "store_mismatch_samples": orders.loc[
            store_mismatch, ["raw_row_num", "order_id", "city", "city_norm", "store_id", "store_city", "status", "is_test"]
        ].head(10).to_dict(orient="records"),
        "rider_mismatch_samples": orders.loc[
            rider_mismatch, ["raw_row_num", "order_id", "city", "city_norm", "rider_id", "rider_city", "status", "is_test"]
        ].head(10).to_dict(orient="records"),
        "cust_mismatch_samples": orders.loc[
            cust_mismatch, ["raw_row_num", "order_id", "city", "city_norm", "customer_id", "cust_city", "status", "is_test"]
        ].head(10).to_dict(orient="records"),
    }

    # =========================================================================
    # HUNT 1: EXACT AND NEAR DUPLICATES (RAW VS IST + CITY NORMALIZED)
    # =========================================================================
    raw_cols = list(orders_raw.columns)
    norm_cols_ist_only = [c if c != "created_at" else "created_at_ist_str" for c in raw_cols]
    norm_cols_city_only = [c if c != "city" else "city_norm" for c in raw_cols]
    norm_cols_both = [
        "created_at_ist_str" if c == "created_at" else ("city_norm" if c == "city" else c)
        for c in raw_cols
    ]
    norm_cols_both_no_source = [c for c in norm_cols_both if c != "source_system"]

    dup_raw_exact = orders.duplicated(subset=raw_cols, keep="first")
    dup_ist_only = orders.duplicated(subset=norm_cols_ist_only, keep="first")
    dup_city_only = orders.duplicated(subset=norm_cols_city_only, keep="first")
    dup_both = orders.duplicated(subset=norm_cols_both, keep="first")
    dup_both_no_source = orders.duplicated(subset=norm_cols_both_no_source, keep="first")
    dup_oid_status = orders.duplicated(subset=["order_id", "status"], keep="first")

    # Identify newly revealed exact duplicates after IST + city normalization (and without source_system)
    newly_exact_both = dup_both & (~dup_raw_exact)
    newly_exact_both_no_source = dup_both_no_source & (~dup_both)

    # Detailed analysis of ALL order_id groups with >1 row
    oid_counts = orders["order_id"].value_counts()
    multi_oids = set(oid_counts[oid_counts > 1].index)
    multi_df = orders[orders["order_id"].isin(multi_oids)].copy()

    # Pattern of statuses per multi-row order_id
    oid_status_patterns = (
        multi_df.groupby("order_id")["status"]
        .apply(lambda s: " + ".join(sorted(s.tolist())))
        .value_counts()
    )

    # Same (order_id, status) duplicate analysis
    oid_st_counts = orders.groupby(["order_id", "status"]).size()
    dup_oid_st_keys = oid_st_counts[oid_st_counts > 1]
    dup_oid_st_df = orders.set_index(["order_id", "status"]).loc[dup_oid_st_keys.index].reset_index()

    # For each duplicate (order_id, status) group, check WHICH columns differ (raw and normalized)
    col_diff_counts_raw: dict[str, int] = {}
    col_diff_counts_norm: dict[str, int] = {}
    diff_combo_counts_raw: dict[str, int] = {}
    diff_combo_counts_norm: dict[str, int] = {}
    still_diff_samples = []
    norm_resolved_samples = []
    raw_exact_samples = []

    check_cols_raw = [c for c in raw_cols if c not in ("order_id", "status")]
    check_cols_norm = [c for c in norm_cols_both if c not in ("order_id", "status")]

    # Vectorized groupby nunique for speed!
    grp_raw_nu = dup_oid_st_df.groupby(["order_id", "status"])[check_cols_raw].nunique(dropna=False)
    grp_norm_nu = dup_oid_st_df.groupby(["order_id", "status"])[check_cols_norm].nunique(dropna=False)

    for c in check_cols_raw:
        col_diff_counts_raw[c] = int((grp_raw_nu[c] > 1).sum())
    for c in check_cols_norm:
        col_diff_counts_norm[c] = int((grp_norm_nu[c] > 1).sum())

    # Build combination strings
    def combo_series(nu_df: pd.DataFrame) -> pd.Series:
        cols = list(nu_df.columns)
        arr = (nu_df.values > 1)
        combos = []
        for row in arr:
            diff_c = [cols[i] for i, flag in enumerate(row) if flag]
            combos.append("EXACT_MATCH" if not diff_c else ", ".join(diff_c))
        return pd.Series(combos, index=nu_df.index)

    combos_raw = combo_series(grp_raw_nu)
    combos_norm = combo_series(grp_norm_nu)
    diff_combo_counts_raw = {k: int(v) for k, v in combos_raw.value_counts().items()}
    diff_combo_counts_norm = {k: int(v) for k, v in combos_norm.value_counts().items()}

    # Grab examples of each interesting category
    # 1) Raw exact match pairs
    raw_exact_keys = combos_raw[combos_raw == "EXACT_MATCH"].index[:3].tolist()
    for oid, st in raw_exact_keys:
        rows = dup_oid_st_df[(dup_oid_st_df["order_id"] == oid) & (dup_oid_st_df["status"] == st)]
        raw_exact_samples.append(rows[["raw_row_num"] + raw_cols].to_dict(orient="records"))

    # 2) Resolved by IST + city normalization (not raw exact, became exact in norm)
    resolved_keys = combos_raw[(combos_raw != "EXACT_MATCH") & (combos_norm == "EXACT_MATCH")].index[:5].tolist()
    for oid, st in resolved_keys:
        rows = dup_oid_st_df[(dup_oid_st_df["order_id"] == oid) & (dup_oid_st_df["status"] == st)]
        norm_resolved_samples.append(
            rows[["raw_row_num"] + raw_cols + ["created_at_ist_str", "city_norm"]].to_dict(orient="records")
        )

    # 3) Still differ even after IST + city normalization (pick up to 3 per distinct diff combo)
    for combo_label in combos_norm[combos_norm != "EXACT_MATCH"].value_counts().index[:8]:
        sample_keys = combos_norm[combos_norm == combo_label].index[:2].tolist()
        for oid, st in sample_keys:
            rows = dup_oid_st_df[(dup_oid_st_df["order_id"] == oid) & (dup_oid_st_df["status"] == st)]
            still_diff_samples.append(
                {
                    "diff_columns_after_ist_and_city_norm": combo_label,
                    "rows": rows[["raw_row_num"] + raw_cols + ["created_at_ist_str", "city_norm"]].to_dict(
                        orient="records"
                    ),
                }
            )

    # Check if there are duplicate (order_id, status) rows broken down by status & is_test & multiplicity
    dup_oid_st_multiplicity = {str(k): int(v) for k, v in dup_oid_st_keys.value_counts().sort_index().items()}
    dup_oid_st_extra_by_status = {
        str(k): int(v) for k, v in orders.loc[dup_oid_status, "status"].value_counts().items()
    }
    dup_oid_st_extra_by_is_test = {
        str(k): int(v) for k, v in orders.loc[dup_oid_status, "is_test"].value_counts().items()
    }
    dup_raw_exact_by_status = {
        str(k): int(v) for k, v in orders.loc[dup_raw_exact, "status"].value_counts().items()
    }
    dup_both_by_status = {
        str(k): int(v) for k, v in orders.loc[dup_both, "status"].value_counts().items()
    }
    dup_both_no_src_by_status = {
        str(k): int(v) for k, v in orders.loc[dup_both_no_source, "status"].value_counts().items()
    }

    # Check cross-order_id near-duplicates (different order_id, same customer + store + created_at_ist + status + gmv)
    dedup_oid_st = orders.drop_duplicates(subset=["order_id", "status"], keep="first")
    cross_oid_exact_biz = dedup_oid_st.duplicated(
        subset=["customer_id", "store_id", "created_at_ist_str", "status", "gmv"], keep=False
    )
    cross_oid_same_ts_cust = dedup_oid_st.duplicated(
        subset=["customer_id", "created_at_ist_str", "status"], keep=False
    )
    cross_oid_samples = (
        dedup_oid_st.loc[cross_oid_exact_biz, ["raw_row_num"] + raw_cols + ["created_at_ist_str"]]
        .sort_values(["customer_id", "created_at_ist_str"])
        .head(10)
        .to_dict(orient="records")
    )

    # Also check exact timestamp differences within same-(order_id, status) groups where created_at_ist_str differs
    ts_diff_groups = grp_norm_nu[grp_norm_nu["created_at_ist_str"] > 1].index
    ts_diff_summary = {}
    if len(ts_diff_groups) > 0:
        sub = dup_oid_st_df.set_index(["order_id", "status"]).loc[ts_diff_groups].reset_index()
        diffs_sec = sub.groupby(["order_id", "status"])["created_at_ist"].apply(
            lambda s: (s.max() - s.min()).total_seconds()
        )
        ts_diff_summary = {
            "groups_count": int(len(diffs_sec)),
            "min_sec": float(diffs_sec.min()),
            "p50_sec": float(diffs_sec.median()),
            "max_sec": float(diffs_sec.max()),
            "top_diff_seconds": {str(k): int(v) for k, v in diffs_sec.value_counts().head(10).items()},
        }

    duplicates_report = {
        "raw_exact_full_row_extra_duplicates": int(dup_raw_exact.sum()),
        "ist_only_norm_full_row_extra_duplicates": int(dup_ist_only.sum()),
        "city_only_norm_full_row_extra_duplicates": int(dup_city_only.sum()),
        "ist_and_city_norm_full_row_extra_duplicates": int(dup_both.sum()),
        "delta_ist_and_city_vs_raw_exact": int(dup_both.sum() - dup_raw_exact.sum()),
        "ist_city_and_ignore_source_system_extra_duplicates": int(dup_both_no_source.sum()),
        "delta_ignore_source_system_vs_ist_city": int(dup_both_no_source.sum() - dup_both.sum()),
        "same_order_id_and_status_extra_duplicates": int(dup_oid_status.sum()),
        "same_order_id_and_status_duplicate_groups": int(len(dup_oid_st_keys)),
        "same_order_id_and_status_multiplicity": dup_oid_st_multiplicity,
        "dup_raw_exact_by_status": dup_raw_exact_by_status,
        "dup_ist_and_city_by_status": dup_both_by_status,
        "dup_ist_city_ignore_source_by_status": dup_both_no_src_by_status,
        "dup_oid_status_extra_by_status": dup_oid_st_extra_by_status,
        "dup_oid_status_extra_by_is_test": dup_oid_st_extra_by_is_test,
        "multi_row_order_id_total_distinct_ids": int(len(multi_oids)),
        "multi_row_order_id_status_patterns": {str(k): int(v) for k, v in oid_status_patterns.items()},
        "within_same_oid_status_column_diffs_raw": col_diff_counts_raw,
        "within_same_oid_status_column_diffs_after_ist_and_city_norm": col_diff_counts_norm,
        "within_same_oid_status_diff_combos_raw": diff_combo_counts_raw,
        "within_same_oid_status_diff_combos_after_ist_and_city_norm": diff_combo_counts_norm,
        "timestamp_diff_within_same_oid_status_after_ist": ts_diff_summary,
        "cross_order_id_same_cust_store_ts_status_gmv_rows": int(cross_oid_exact_biz.sum()),
        "cross_order_id_same_cust_ts_status_rows": int(cross_oid_same_ts_cust.sum()),
        "cross_order_id_samples": cross_oid_samples,
        "raw_exact_duplicate_samples": raw_exact_samples,
        "newly_exact_after_ist_city_norm_samples": norm_resolved_samples,
        "still_differing_after_ist_city_norm_samples": still_diff_samples,
    }

    # =========================================================================
    # HUNT 3: MIXED UTC AND IST TIMESTAMPS
    # =========================================================================
    ts_pattern_counts = {str(k): int(v) for k, v in orders["ts_pattern"].value_counts().items()}
    ts_x_source = (
        orders.groupby(["source_system", "ts_pattern"]).size().reset_index(name="rows").to_dict(orient="records")
    )
    ts_x_status = (
        orders.groupby(["status", "ts_pattern"]).size().reset_index(name="rows").to_dict(orient="records")
    )
    ts_x_test = (
        orders.groupby(["is_test", "ts_pattern"]).size().reset_index(name="rows").to_dict(orient="records")
    )
    # Hourly distributions by source_system before and after conversion (on non-test delivered)
    deliv_non_test = orders[(orders["status"] == "DELIVERED") & (~orders["is_test_bool"])]
    hourly_by_source_raw = {}
    hourly_by_source_ist = {}
    for src, grp in deliv_non_test.groupby("source_system"):
        hourly_by_source_raw[str(src)] = {
            int(h): int(v) for h, v in grp["raw_hour_unconverted"].value_counts().sort_index().items()
        }
        hourly_by_source_ist[str(src)] = {
            int(h): int(v) for h, v in grp["ist_hour"].value_counts().sort_index().items()
        }

    # Boundary shifts due to UTC -> IST (+5h30m)
    utc_rows = orders[orders["is_utc_z"]]
    boundary_shifts = {
        "total_raw_utc_z_rows": int(orders["is_utc_z"].sum()),
        "total_raw_non_utc_z_rows": int((~orders["is_utc_z"]).sum()),
        "legacy_pos_rows": int((orders["source_system"] == "legacy_pos").sum()),
        "utc_z_but_not_legacy_pos": int((orders["is_utc_z"] & (orders["source_system"] != "legacy_pos")).sum()),
        "legacy_pos_but_not_utc_z": int(((~orders["is_utc_z"]) & (orders["source_system"] == "legacy_pos")).sum()),
        "utc_rows_shift_into_night_ist": int((utc_rows["is_night_ist"] & (~utc_rows["is_night_raw_unconverted"])).sum()),
        "utc_rows_shift_out_of_night_ist": int(((~utc_rows["is_night_ist"]) & utc_rows["is_night_raw_unconverted"]).sum()),
        "utc_rows_shift_across_launch_boundary": int(
            (utc_rows["since_launch_ist"] != utc_rows["since_launch_raw_unconverted"]).sum()
        ),
        "utc_rows_parse_failures": int(orders["created_at_ist"].isna().sum()),
        "raw_samples_utc": orders.loc[orders["is_utc_z"], ["raw_row_num", "order_id", "source_system", "status", "created_at", "created_at_ist_str", "city", "is_test"]].head(5).to_dict(orient="records"),
        "raw_samples_ist": orders.loc[~orders["is_utc_z"], ["raw_row_num", "order_id", "source_system", "status", "created_at", "created_at_ist_str", "city", "is_test"]].head(5).to_dict(orient="records"),
        "date_range_ist_all_rows": {
            "min": str(orders["created_at_ist"].min()),
            "max": str(orders["created_at_ist"].max()),
        },
        "date_range_ist_delivered_non_test": {
            "min": str(deliv_non_test["created_at_ist"].min()),
            "max": str(deliv_non_test["created_at_ist"].max()),
        },
        "rows_before_2026_08_03_ist": int((orders["created_at_ist"] < pd.Timestamp("2026-08-03 00:00:00")).sum()),
        "rows_on_or_after_2026_11_23_ist": int((orders["created_at_ist"] >= pd.Timestamp("2026-11-23 00:00:00")).sum()),
    }

    # Check if there are any non-UTC rows from other source_systems
    timestamps_report = {
        "pattern_counts": ts_pattern_counts,
        "pattern_x_source_system": ts_x_source,
        "pattern_x_status": ts_x_status,
        "pattern_x_is_test": ts_x_test,
        "boundary_and_identification": boundary_shifts,
        "hourly_by_source_raw_unconverted": hourly_by_source_raw,
        "hourly_by_source_ist": hourly_by_source_ist,
    }

    # =========================================================================
    # HUNT 4: REFUNDS AS NEGATIVE ROWS & LINKAGE TO ORIGINAL ORDERS
    # =========================================================================
    orders["gmv_sign"] = np.where(
        orders["gmv_num"] < 0, "negative", np.where(orders["gmv_num"] == 0, "zero", np.where(orders["gmv_num"] > 0, "positive", "null"))
    )
    status_x_gmv_sign = (
        orders.groupby(["status", "gmv_sign"]).size().reset_index(name="rows").to_dict(orient="records")
    )

    refund_raw = orders[orders["status"] == "REFUNDED"].copy()
    non_refund_raw = orders[orders["status"] != "REFUNDED"].copy()

    # Check -R suffix pattern on refund order_ids
    refund_ends_r = refund_raw["order_id"].str.endswith("-R")
    refund_raw["base_order_id"] = refund_raw["order_id"].str.removesuffix("-R")

    # Deduplicate non-refund and refund by order_id to inspect clean linkage
    refund_dedup = refund_raw.drop_duplicates(subset=["order_id"], keep="first").copy()
    orig_by_oid = (
        non_refund_raw.drop_duplicates(subset=["order_id", "status"], keep="first")
        .groupby("order_id")["status"]
        .apply(lambda s: "+".join(sorted(s.tolist())))
    )
    refund_dedup["orig_statuses_exact_oid"] = refund_dedup["order_id"].map(orig_by_oid).fillna("ORPHAN_NO_ORIGINAL")
    refund_dedup["orig_statuses_base_oid"] = refund_dedup["base_order_id"].map(orig_by_oid).fillna("ORPHAN_NO_ORIGINAL")

    # Join refund_dedup with original non-refund rows on base_order_id (stripping "-R")
    orig_first = non_refund_raw.drop_duplicates(subset=["order_id"], keep="first").set_index("order_id")
    r_joined = refund_dedup.join(orig_first, on="base_order_id", suffixes=("", "_orig"))

    matched_mask = r_joined["status_orig"].notna()
    matched = r_joined[matched_mask].copy()
    if len(matched) > 0:
        matched["gmv_ratio"] = (-matched["gmv_num"]) / matched["gmv_num_orig"]
        matched["is_full_gmv_refund"] = np.isclose(-matched["gmv_num"], matched["gmv_num_orig"], atol=0.02)
        matched["lag_hours"] = (matched["created_at_ist"] - matched["created_at_ist_orig"]).dt.total_seconds() / 3600.0
        matched["refund_after_launch_orig_before"] = matched["since_launch_ist"] & (~matched["since_launch_ist_orig"])
        matched["refund_before_launch_orig_after"] = (~matched["since_launch_ist"]) & matched["since_launch_ist_orig"]
        matched["orig_night_refund_day"] = matched["is_night_ist_orig"] & (~matched["is_night_ist"])
        matched["orig_day_refund_night"] = (~matched["is_night_ist_orig"]) & matched["is_night_ist"]
        matched["orig_day_prelaunch_refund_night"] = (~matched["since_launch_ist_orig"]) & matched["is_night_ist"]
        matched["refund_on_nov23_orig_nov22"] = (matched["ist_date"] == "2026-11-23") & (matched["ist_date_orig"] == "2026-11-22")
        matched["test_flag_mismatch"] = matched["is_test_bool"] != matched["is_test_bool_orig"]
        matched["city_mismatch_norm"] = matched["city_norm"] != matched["city_norm_orig"]
        matched["store_mismatch"] = matched["store_id"] != matched["store_id_orig"]
        matched["customer_mismatch"] = matched["customer_id"] != matched["customer_id_orig"]
        matched["rider_mismatch"] = matched["rider_id"] != matched["rider_id_orig"]
        matched["orig_had_discount"] = matched["discount_num_orig"] > 0
        matched["orig_had_fee"] = matched["delivery_fee_num_orig"] > 0

        # Compare refund counts by attribution rule (original order timestamp vs refund row timestamp)
        refund_attribution_comparison = {
            "by_orig_order_timestamp": {
                "pre_launch_day_rows": int(((~matched["since_launch_ist_orig"]) & (~matched["is_night_ist_orig"])).sum()),
                "pre_launch_night_rows": int(((~matched["since_launch_ist_orig"]) & matched["is_night_ist_orig"]).sum()),
                "since_launch_day_rows": int((matched["since_launch_ist_orig"] & (~matched["is_night_ist_orig"])).sum()),
                "since_launch_night_rows": int((matched["since_launch_ist_orig"] & matched["is_night_ist_orig"]).sum()),
            },
            "by_refund_row_timestamp": {
                "pre_launch_day_rows": int(((~matched["since_launch_ist"]) & (~matched["is_night_ist"])).sum()),
                "pre_launch_night_rows": int(((~matched["since_launch_ist"]) & matched["is_night_ist"]).sum()),
                "since_launch_day_rows": int((matched["since_launch_ist"] & (~matched["is_night_ist"])).sum()),
                "since_launch_night_rows": int((matched["since_launch_ist"] & matched["is_night_ist"]).sum()),
            },
        }
    else:
        refund_attribution_comparison = {}

    # Also check any rows with negative gmv regardless of status
    neg_gmv_rows = orders[orders["gmv_num"] < 0]
    neg_gmv_by_status = {repr(k): int(v) for k, v in neg_gmv_rows["status"].value_counts().items()}
    neg_gmv_samples = neg_gmv_rows[["raw_row_num"] + raw_cols].head(10).to_dict(orient="records")

    refund_raw_oid_mult = refund_raw["order_id"].value_counts()
    refunds_report = {
        "status_x_gmv_sign": status_x_gmv_sign,
        "negative_gmv_by_status": neg_gmv_by_status,
        "negative_gmv_samples": neg_gmv_samples,
        "raw_refund_rows": int(len(refund_raw)),
        "distinct_refund_order_ids": int(len(refund_dedup)),
        "extra_duplicate_refund_rows": int(len(refund_raw) - len(refund_dedup)),
        "refund_rows_ending_in_dash_R": int(refund_ends_r.sum()),
        "refund_rows_not_ending_in_dash_R": int((~refund_ends_r).sum()),
        "refund_order_id_multiplicity": {str(k): int(v) for k, v in refund_raw_oid_mult.value_counts().sort_index().items()},
        "refund_rows_with_non_negative_gmv": int((refund_raw["gmv_num"] >= 0).sum()),
        "non_refund_rows_with_negative_gmv": int((non_refund_raw["gmv_num"] < 0).sum()),
        "refund_discount_nonzero_rows": int((refund_raw["discount_num"].fillna(0) != 0).sum()),
        "refund_delivery_fee_nonzero_rows": int((refund_raw["delivery_fee_num"].fillna(0) != 0).sum()),
        "refund_delivered_minutes_nonnull_rows": int(refund_raw["delivered_minutes_num"].notna().sum()),
        "refund_rider_id_nonempty_rows": int((refund_raw["rider_id"] != "").sum()),
        "refund_is_test_true_rows": int(refund_raw["is_test_bool"].sum()),
        "refund_linkage_exact_order_id": {
            str(k): int(v) for k, v in refund_dedup["orig_statuses_exact_oid"].value_counts().items()
        },
        "refund_linkage_after_stripping_dash_R": {
            str(k): int(v) for k, v in refund_dedup["orig_statuses_base_oid"].value_counts().items()
        },
        "matched_distinct_refunds_via_base_oid": int(matched_mask.sum()),
        "orphan_distinct_refunds_via_base_oid": int((~matched_mask).sum()),
        "full_gmv_refund_count": int(matched["is_full_gmv_refund"].sum()) if len(matched) else 0,
        "partial_gmv_refund_count": int((~matched["is_full_gmv_refund"]).sum()) if len(matched) else 0,
        "matched_refunds_where_orig_had_discount": int(matched["orig_had_discount"].sum()) if len(matched) else 0,
        "matched_refunds_where_orig_had_delivery_fee": int(matched["orig_had_fee"].sum()) if len(matched) else 0,
        "gmv_ratio_stats": {
            "min": float(matched["gmv_ratio"].min()),
            "p05": float(matched["gmv_ratio"].quantile(0.05)),
            "p25": float(matched["gmv_ratio"].quantile(0.25)),
            "p50": float(matched["gmv_ratio"].quantile(0.50)),
            "p75": float(matched["gmv_ratio"].quantile(0.75)),
            "p95": float(matched["gmv_ratio"].quantile(0.95)),
            "max": float(matched["gmv_ratio"].max()),
        } if len(matched) else {},
        "lag_hours_stats": {
            "min": float(matched["lag_hours"].min()),
            "p05": float(matched["lag_hours"].quantile(0.05)),
            "p25": float(matched["lag_hours"].quantile(0.25)),
            "p50": float(matched["lag_hours"].quantile(0.50)),
            "p75": float(matched["lag_hours"].quantile(0.75)),
            "p95": float(matched["lag_hours"].quantile(0.95)),
            "max": float(matched["lag_hours"].max()),
            "negative_lag_count": int((matched["lag_hours"] < 0).sum()),
            "zero_lag_count": int((matched["lag_hours"] == 0).sum()),
        } if len(matched) else {},
        "boundary_crossings": {
            "refund_since_launch_but_orig_pre_launch": int(matched["refund_after_launch_orig_before"].sum()),
            "refund_pre_launch_but_orig_since_launch": int(matched["refund_before_launch_orig_after"].sum()),
            "orig_night_but_refund_day": int(matched["orig_night_refund_day"].sum()),
            "orig_day_but_refund_night": int(matched["orig_day_refund_night"].sum()),
            "orig_prelaunch_but_refund_night_hour": int(matched["orig_day_prelaunch_refund_night"].sum()),
            "refund_on_2026_11_23_orig_on_2026_11_22": int(matched["refund_on_nov23_orig_nov22"].sum()),
            "orig_is_test_true_on_matched_refund": int(matched["is_test_bool_orig"].sum()),
            "refund_vs_orig_is_test_mismatch": int(matched["test_flag_mismatch"].sum()),
            "refund_vs_orig_city_mismatch": int(matched["city_mismatch_norm"].sum()),
            "refund_vs_orig_store_mismatch": int(matched["store_mismatch"].sum()),
            "refund_vs_orig_customer_mismatch": int(matched["customer_mismatch"].sum()),
            "refund_vs_orig_rider_mismatch": int(matched["rider_mismatch"].sum()),
        } if len(matched) else {},
        "refund_attribution_comparison": refund_attribution_comparison,
        "matched_samples": matched[
            [
                "raw_row_num", "order_id", "base_order_id", "status", "gmv", "discount", "delivery_fee", "created_at", "created_at_ist_str", "is_test",
                "status_orig", "gmv_orig", "discount_orig", "delivery_fee_orig", "created_at_orig", "created_at_ist_str_orig", "is_test_orig", "gmv_ratio", "lag_hours"
            ]
        ].head(5).to_dict(orient="records") if len(matched) else [],
        "partial_refund_samples": matched.loc[
            ~matched["is_full_gmv_refund"],
            [
                "raw_row_num", "order_id", "base_order_id", "gmv", "gmv_orig", "discount_orig", "delivery_fee_orig", "gmv_ratio", "created_at_ist_str", "created_at_ist_str_orig", "lag_hours"
            ]
        ].head(5).to_dict(orient="records") if len(matched) else [],
        "boundary_crossing_samples": matched.loc[
            matched["refund_after_launch_orig_before"] | matched["orig_day_refund_night"] | matched["orig_night_refund_day"],
            [
                "raw_row_num", "order_id", "base_order_id", "gmv", "created_at_ist_str", "created_at_ist_str_orig", "is_night_ist", "is_night_ist_orig", "since_launch_ist", "since_launch_ist_orig", "lag_hours"
            ]
        ].head(8).to_dict(orient="records") if len(matched) else [],
        "orphan_refund_samples": r_joined.loc[
            ~matched_mask, ["raw_row_num"] + raw_cols
        ].head(5).to_dict(orient="records"),
    }

    # =========================================================================
    # HUNT 5: TEST ORDERS
    # =========================================================================
    test_regex = re.compile(r"(?:test|qa|dummy|demo|fake|internal|debug|sample|sandbox)", re.IGNORECASE)
    non_test_df = orders[~orders["is_test_bool"]]
    implicit_test_hits = {}
    for col in ["order_id", "customer_id", "store_id", "rider_id", "city", "promo_code", "source_system", "status"]:
        hits = non_test_df[col].str.contains(test_regex, na=False)
        implicit_test_hits[col] = {
            "count": int(hits.sum()),
            "samples": non_test_df.loc[hits, col].unique().tolist()[:10],
        }

    # Also check unusual ID prefixes in orders / customers / stores / riders
    id_prefix_check = {
        "orders_order_id_prefixes": {
            str(k): int(v) for k, v in orders["order_id"].str.extract(r"^([A-Za-z]+)")[0].value_counts(dropna=False).items()
        },
        "orders_customer_id_prefixes": {
            str(k): int(v) for k, v in orders["customer_id"].str.extract(r"^([A-Za-z]+)")[0].value_counts(dropna=False).items()
        },
        "orders_is_test_true_order_id_prefixes": {
            str(k): int(v) for k, v in orders.loc[orders["is_test_bool"], "order_id"].str.extract(r"^([A-Za-z]+)")[0].value_counts(dropna=False).items()
        },
        "orders_is_test_true_customer_id_prefixes": {
            str(k): int(v) for k, v in orders.loc[orders["is_test_bool"], "customer_id"].str.extract(r"^([A-Za-z]+)")[0].value_counts(dropna=False).items()
        },
        "customers_id_prefixes": {
            str(k): int(v) for k, v in customers_raw["customer_id"].str.extract(r"^([A-Za-z]+)")[0].value_counts(dropna=False).items()
        },
    }

    test_orders_report = {
        "is_test_raw_value_counts": {repr(k): int(v) for k, v in orders["is_test"].value_counts(dropna=False).items()},
        "is_test_true_by_status": {str(k): int(v) for k, v in orders.loc[orders["is_test_bool"], "status"].value_counts().items()},
        "is_test_true_by_source_system": {str(k): int(v) for k, v in orders.loc[orders["is_test_bool"], "source_system"].value_counts().items()},
        "is_test_true_by_since_launch_and_night": (
            orders.loc[orders["is_test_bool"]]
            .groupby(["since_launch_ist", "is_night_ist"])
            .size()
            .reset_index(name="rows")
            .to_dict(orient="records")
        ),
        "is_test_true_distinct_order_ids": int(orders.loc[orders["is_test_bool"], "order_id"].nunique()),
        "is_test_true_distinct_customers": int(orders.loc[orders["is_test_bool"], "customer_id"].nunique()),
        "test_customers_also_having_non_test_orders": int(
            orders.loc[~orders["is_test_bool"], "customer_id"].isin(set(orders.loc[orders["is_test_bool"], "customer_id"])).sum()
        ),
        "implicit_test_regex_hits_where_is_test_false": implicit_test_hits,
        "id_prefix_check": id_prefix_check,
        "non_test_low_gmv_le_10_non_refund_count": int(
            ((~orders["is_test_bool"]) & (orders["status"] != "REFUNDED") & (orders["gmv_num"] <= 10)).sum()
        ),
        "test_order_samples": orders.loc[orders["is_test_bool"], ["raw_row_num"] + raw_cols].head(5).to_dict(orient="records"),
    }

    # =========================================================================
    # HUNT 6: IMPOSSIBLE VALUES, MISSING DELIVERY TIMES, ORPHANS, OUTLIERS, EXPERIMENT
    # =========================================================================
    # Work on BOTH raw orders and deduplicated non-test view (in-memory only!)
    # Check customer signup date vs order created_at_ist
    cust_signup_map = pd.to_datetime(customers_raw.set_index("customer_id")["signup_date"], errors="coerce")
    orders["cust_signup_date"] = orders["customer_id"].map(cust_signup_map)
    orders["before_signup"] = orders["cust_signup_date"].notna() & (orders["created_at_ist"].dt.normalize() < orders["cust_signup_date"])

    store_night_map = dict(zip(stores_raw["store_id"], stores_raw["night_enabled"].str.lower() == "true"))
    orders["store_night_enabled"] = orders["store_id"].map(store_night_map)

    non_ref = orders[orders["status"] != "REFUNDED"]
    deliv_all = orders[orders["status"] == "DELIVERED"]
    deliv_clean_mem = (
        orders[~orders["is_test_bool"]]
        .drop_duplicates(subset=["order_id", "status"], keep="first")
        .query("status == 'DELIVERED'")
        .copy()
    )

    # Breakdown of anomalies across ALL statuses & is_test
    disc_gt_gmv_by_test_status = (
        non_ref.loc[non_ref["discount_num"] > non_ref["gmv_num"]]
        .groupby(["is_test", "status"])
        .size()
        .reset_index(name="rows")
        .to_dict(orient="records")
    )
    pre_launch_night_by_test_status = (
        orders.loc[(~orders["since_launch_ist"]) & orders["is_night_ist"]]
        .groupby(["is_test", "status"])
        .size()
        .reset_index(name="rows")
        .to_dict(orient="records")
    )
    non_night_store_night_by_test_status = (
        orders.loc[orders["is_night_ist"] & (orders["store_night_enabled"] == False)]
        .groupby(["is_test", "status"])
        .size()
        .reset_index(name="rows")
        .to_dict(orient="records")
    )
    nov23_rows_by_test_status = (
        orders.loc[orders["created_at_ist"] >= pd.Timestamp("2026-11-23 00:00:00")]
        .groupby(["is_test", "status"])
        .size()
        .reset_index(name="rows")
        .to_dict(orient="records")
    )
    dup_by_is_test_and_status = (
        orders.loc[dup_oid_status]
        .groupby(["is_test", "status"])
        .size()
        .reset_index(name="rows")
        .to_dict(orient="records")
    )

    # Check discount formula on non-test delivered orders with promo_code
    promo_df = deliv_clean_mem[deliv_clean_mem["promo_code"] != ""]
    expected_disc = np.minimum(0.15 * promo_df["gmv_num"], 75.0).round(2)
    disc_formula_exact_match = int(np.isclose(promo_df["discount_num"], expected_disc, atol=0.02).sum())

    # Check promised_minutes vs night/day on delivered non-test orders
    promised_x_night = (
        deliv_clean_mem.groupby(["is_night_ist", "promised_minutes"])
        .size()
        .reset_index(name="rows")
        .to_dict(orient="records")
    )

    # Check experiment fee-waiver consistency on CANCELLED and is_test rows too
    non_deliv_non_test = (
        orders[(~orders["is_test_bool"]) & (orders["status"] == "CANCELLED")]
        .drop_duplicates(subset=["order_id", "status"], keep="first")
        .copy()
    )
    non_deliv_non_test["exp_group_clean"] = non_deliv_non_test["customer_id"].map(
        dict(zip(exp_raw["customer_id"], exp_raw["experiment_group"]))
    ).fillna("UNASSIGNED")
    cancelled_fee_vs_exp = (
        non_deliv_non_test.groupby(["since_launch_ist", "is_night_ist", "exp_group_clean", "delivery_fee"])
        .size()
        .reset_index(name="rows")
        .to_dict(orient="records")
    )

    # Check experiment balance by city
    exp_with_city = exp_raw.merge(customers_raw[["customer_id", "city"]], on="customer_id", how="left")
    exp_balance_by_city = (
        exp_with_city.groupby(["city", "experiment_group"])
        .size()
        .reset_index(name="customers")
        .to_dict(orient="records")
    )

    # Store-night order volume distribution across the 896 enabled store-nights
    enabled_store_ids = set(stores_raw.loc[stores_raw["night_enabled"].str.lower() == "true", "store_id"])
    sl_night_deliv = deliv_clean_mem[deliv_clean_mem["since_launch_ist"] & deliv_clean_mem["is_night_ist"]]
    sn_counts = (
        sl_night_deliv[sl_night_deliv["store_id"].isin(enabled_store_ids)]
        .groupby(["city_norm", "store_id", "ist_date"])
        .size()
        .reset_index(name="night_orders")
    )
    sn_volume_stats_overall = {
        "store_nights_observed": int(len(sn_counts)),
        "min_orders": int(sn_counts["night_orders"].min()),
        "p05_orders": float(sn_counts["night_orders"].quantile(0.05)),
        "p25_orders": float(sn_counts["night_orders"].quantile(0.25)),
        "p50_orders": float(sn_counts["night_orders"].quantile(0.50)),
        "mean_orders": float(sn_counts["night_orders"].mean()),
        "p75_orders": float(sn_counts["night_orders"].quantile(0.75)),
        "max_orders": int(sn_counts["night_orders"].max()),
        "store_nights_with_lt_10_orders": int((sn_counts["night_orders"] < 10).sum()),
        "store_nights_with_lt_20_orders": int((sn_counts["night_orders"] < 20).sum()),
    }
    sn_volume_stats_by_city = (
        sn_counts.groupby("city_norm")["night_orders"]
        .agg(["count", "min", "median", "mean", "max"])
        .reset_index()
        .to_dict(orient="records")
    )

    impossible_values = {
        "non_refund_gmv_le_0": int((non_ref["gmv_num"] <= 0).sum()),
        "non_refund_gmv_null": int(non_ref["gmv_num"].isna().sum()),
        "discount_lt_0_all": int((orders["discount_num"] < 0).sum()),
        "non_refund_discount_gt_gmv": int((non_ref["discount_num"] > non_ref["gmv_num"]).sum()),
        "non_refund_discount_gt_gmv_by_test_status": disc_gt_gmv_by_test_status,
        "delivery_fee_lt_0_all": int((orders["delivery_fee_num"] < 0).sum()),
        "promised_minutes_le_0_all": int((orders["promised_minutes_num"] <= 0).sum()),
        "promised_minutes_null_all": int(orders["promised_minutes_num"].isna().sum()),
        "delivered_minutes_le_0_all": int((orders["delivered_minutes_num"] <= 0).sum()),
        "delivered_minutes_le_0_delivered": int((deliv_all["delivered_minutes_num"] <= 0).sum()),
        "order_date_before_customer_signup_all": int(orders["before_signup"].sum()),
        "order_date_before_customer_signup_delivered_non_test_dedup": int(deliv_clean_mem["before_signup"].sum()),
        "pre_launch_night_orders_all": int(((~orders["since_launch_ist"]) & orders["is_night_ist"]).sum()),
        "pre_launch_night_by_test_status": pre_launch_night_by_test_status,
        "pre_launch_night_orders_delivered_non_test_dedup": int(
            ((~deliv_clean_mem["since_launch_ist"]) & deliv_clean_mem["is_night_ist"]).sum()
        ),
        "night_orders_at_non_night_enabled_store_all": int(
            (orders["is_night_ist"] & (orders["store_night_enabled"] == False)).sum()
        ),
        "night_orders_at_non_night_enabled_store_by_test_status": non_night_store_night_by_test_status,
        "night_orders_at_non_night_enabled_store_delivered_non_test_dedup": int(
            (deliv_clean_mem["is_night_ist"] & (deliv_clean_mem["store_night_enabled"] == False)).sum()
        ),
        "nov23_rows_by_test_status": nov23_rows_by_test_status,
        "dup_oid_status_by_is_test_and_status": dup_by_is_test_and_status,
        "discount_formula_min_15pct_75_matches": disc_formula_exact_match,
        "discount_formula_total_promo_delivered": int(len(promo_df)),
        "promised_minutes_x_night_delivered": promised_x_night,
        "cancelled_fee_vs_exp": cancelled_fee_vs_exp,
        "exp_balance_by_city": exp_balance_by_city,
        "store_night_volume_overall": sn_volume_stats_overall,
        "store_night_volume_by_city": sn_volume_stats_by_city,
        "discount_gt_0_without_promo_code_non_refund": int(
            ((non_ref["discount_num"] > 0) & (non_ref["promo_code"] == "")).sum()
        ),
        "promo_code_present_with_discount_eq_0_non_refund": int(
            ((non_ref["discount_num"] == 0) & (non_ref["promo_code"] != "")).sum()
        ),
        "promo_code_x_discount_and_fee_summary": (
            deliv_clean_mem.groupby("promo_code")
            .agg(
                rows=("order_id", "count"),
                discount_zero=("discount_num", lambda s: int((s == 0).sum())),
                discount_pos=("discount_num", lambda s: int((s > 0).sum())),
                discount_mean=("discount_num", "mean"),
                fee_zero=("delivery_fee_num", lambda s: int((s == 0).sum())),
                fee_pos=("delivery_fee_num", lambda s: int((s > 0).sum())),
                night_rows=("is_night_ist", "sum"),
                since_launch_rows=("since_launch_ist", "sum"),
            )
            .reset_index()
            .to_dict(orient="records")
        ),
        "before_signup_samples": deliv_clean_mem.loc[
            deliv_clean_mem["before_signup"],
            ["raw_row_num", "order_id", "customer_id", "created_at_ist_str", "cust_signup_date", "status", "is_test"],
        ].head(5).to_dict(orient="records"),
        "pre_launch_night_samples": deliv_clean_mem.loc[
            (~deliv_clean_mem["since_launch_ist"]) & deliv_clean_mem["is_night_ist"],
            ["raw_row_num", "order_id", "store_id", "store_night_enabled", "created_at", "created_at_ist_str", "source_system"],
        ].head(5).to_dict(orient="records"),
        "non_night_store_night_order_samples": deliv_clean_mem.loc[
            deliv_clean_mem["is_night_ist"] & (deliv_clean_mem["store_night_enabled"] == False),
            ["raw_row_num", "order_id", "store_id", "store_night_enabled", "created_at", "created_at_ist_str", "source_system"],
        ].head(5).to_dict(orient="records"),
    }

    # Missing delivery times breakdown
    missing_deliv_by_status = (
        orders.groupby("status")
        .agg(
            total_rows=("order_id", "count"),
            missing_delivered_minutes=("delivered_minutes_num", lambda s: int(s.isna().sum())),
            missing_promised_minutes=("promised_minutes_num", lambda s: int(s.isna().sum())),
            missing_rider_id=("rider_id", lambda s: int((s == "").sum())),
        )
        .reset_index()
        .to_dict(orient="records")
    )
    deliv_missing_dt = deliv_clean_mem[deliv_clean_mem["delivered_minutes_num"].isna()]
    missing_delivery_report = {
        "by_status_raw": missing_deliv_by_status,
        "delivered_non_test_dedup_missing_delivered_minutes": int(len(deliv_missing_dt)),
        "delivered_non_test_dedup_missing_by_launch_and_night": (
            deliv_missing_dt.groupby(["since_launch_ist", "is_night_ist"])
            .size()
            .reset_index(name="rows")
            .to_dict(orient="records")
        ),
        "delivered_non_test_dedup_missing_by_city": {
            str(k): int(v) for k, v in deliv_missing_dt["city_norm"].value_counts().items()
        },
        "delivered_non_test_dedup_missing_by_source": {
            str(k): int(v) for k, v in deliv_missing_dt["source_system"].value_counts().items()
        },
        "delivered_missing_samples": deliv_missing_dt[["raw_row_num"] + raw_cols].head(5).to_dict(orient="records"),
    }

    # Outliers on delivered non-test deduped orders
    outliers_report = {}
    for col in ["gmv_num", "discount_num", "delivery_fee_num", "promised_minutes_num", "delivered_minutes_num"]:
        v = deliv_clean_mem[col].dropna()
        q1, q3 = v.quantile(0.25), v.quantile(0.75)
        iqr = q3 - q1
        outliers_report[col.replace("_num", "")] = {
            "count": int(len(v)),
            "min": float(v.min()),
            "p01": float(v.quantile(0.01)),
            "p25": float(q1),
            "p50": float(v.quantile(0.50)),
            "p75": float(q3),
            "p95": float(v.quantile(0.95)),
            "p99": float(v.quantile(0.99)),
            "p999": float(v.quantile(0.999)),
            "max": float(v.max()),
            "iqr_upper_fence_3x": float(q3 + 3 * iqr),
            "count_above_3x_iqr": int((v > (q3 + 3 * iqr)).sum()),
        }
    outliers_report["domain_threshold_counts_delivered_non_test_dedup"] = {
        "gmv_gt_2000": int((deliv_clean_mem["gmv_num"] > 2000).sum()),
        "gmv_gt_5000": int((deliv_clean_mem["gmv_num"] > 5000).sum()),
        "gmv_gt_10000": int((deliv_clean_mem["gmv_num"] > 10000).sum()),
        "gmv_lt_50": int((deliv_clean_mem["gmv_num"] < 50).sum()),
        "delivered_minutes_lt_3": int((deliv_clean_mem["delivered_minutes_num"] < 3).sum()),
        "delivered_minutes_gt_60": int((deliv_clean_mem["delivered_minutes_num"] > 60).sum()),
        "delivered_minutes_gt_120": int((deliv_clean_mem["delivered_minutes_num"] > 120).sum()),
        "promised_minutes_distinct": {
            str(k): int(v) for k, v in deliv_clean_mem["promised_minutes"].value_counts().sort_index().items()
        },
        "delivery_fee_distinct": {
            str(k): int(v) for k, v in deliv_clean_mem["delivery_fee"].value_counts().sort_index().items()
        },
    }
    outliers_report["top_5_gmv_delivered"] = (
        deliv_clean_mem.nlargest(5, "gmv_num")[["raw_row_num"] + raw_cols].to_dict(orient="records")
    )
    outliers_report["bottom_5_gmv_delivered"] = (
        deliv_clean_mem.nsmallest(5, "gmv_num")[["raw_row_num"] + raw_cols].to_dict(orient="records")
    )
    outliers_report["top_5_delivered_minutes"] = (
        deliv_clean_mem.nlargest(5, "delivered_minutes_num")[["raw_row_num"] + raw_cols].to_dict(orient="records")
    )
    outliers_report["bottom_5_delivered_minutes"] = (
        deliv_clean_mem.nsmallest(5, "delivered_minutes_num")[["raw_row_num"] + raw_cols].to_dict(orient="records")
    )

    # Experiment integrity & fee waivers
    exp_grp_per_cust = exp_raw.groupby("customer_id")["experiment_group"].nunique()
    users_in_both_groups = sorted(exp_grp_per_cust[exp_grp_per_cust > 1].index.tolist())
    exp_rows_per_cust = exp_raw["customer_id"].value_counts()
    users_multi_rows = sorted(exp_rows_per_cust[exp_rows_per_cust > 1].index.tolist())
    users_same_group_dup = sorted(set(users_multi_rows) - set(users_in_both_groups))

    # Build customer -> experiment_status label
    cust_exp_label = {}
    for cid, grp in exp_raw.groupby("customer_id")["experiment_group"]:
        uniq = sorted(grp.unique().tolist())
        cust_exp_label[cid] = uniq[0] if len(uniq) == 1 else "BOTH:" + "+".join(uniq)

    deliv_clean_mem["exp_group_clean"] = deliv_clean_mem["customer_id"].map(cust_exp_label).fillna("UNASSIGNED")
    deliv_clean_mem["fee_bucket"] = np.where(
        deliv_clean_mem["delivery_fee_num"] == 0,
        "fee_eq_0",
        np.where(deliv_clean_mem["delivery_fee_num"] > 0, "fee_gt_0", "other"),
    )

    fee_vs_exp_all = (
        deliv_clean_mem.groupby(["since_launch_ist", "is_night_ist", "exp_group_clean", "fee_bucket"])
        .agg(rows=("order_id", "count"), unique_customers=("customer_id", "nunique"))
        .reset_index()
        .to_dict(orient="records")
    )

    # Detailed breakdown for night orders since launch by exp_group x fee x promo_code
    sl_night = deliv_clean_mem[deliv_clean_mem["since_launch_ist"] & deliv_clean_mem["is_night_ist"]]
    fee_vs_exp_night_sl_promo = (
        sl_night.groupby(["exp_group_clean", "delivery_fee", "promo_code"])
        .size()
        .reset_index(name="rows")
        .sort_values(["exp_group_clean", "rows"], ascending=[True, False])
        .to_dict(orient="records")
    )
    # Detailed breakdown for day orders since launch by exp_group x fee x promo_code
    sl_day = deliv_clean_mem[deliv_clean_mem["since_launch_ist"] & (~deliv_clean_mem["is_night_ist"])]
    fee_vs_exp_day_sl_promo = (
        sl_day.groupby(["exp_group_clean", "delivery_fee", "promo_code"])
        .size()
        .reset_index(name="rows")
        .sort_values(["exp_group_clean", "rows"], ascending=[True, False])
        .to_dict(orient="records")
    )

    # Fee waiver mismatch samples on night since launch
    ctrl_fee0_night = sl_night[(sl_night["exp_group_clean"] == "control") & (sl_night["delivery_fee_num"] == 0)]
    fd_feepos_night = sl_night[(sl_night["exp_group_clean"] == "free_delivery") & (sl_night["delivery_fee_num"] > 0)]

    # Check if control fee=0 correlates with GMV threshold!
    ctrl_fee0_gmv_stats = (
        {
            "count": int(len(ctrl_fee0_night)),
            "min_gmv": float(ctrl_fee0_night["gmv_num"].min()),
            "max_gmv": float(ctrl_fee0_night["gmv_num"].max()),
            "by_promo": {repr(k): int(v) for k, v in ctrl_fee0_night["promo_code"].value_counts().items()},
            "by_city": {str(k): int(v) for k, v in ctrl_fee0_night["city_norm"].value_counts().items()},
            "by_source": {str(k): int(v) for k, v in ctrl_fee0_night["source_system"].value_counts().items()},
        }
        if len(ctrl_fee0_night) > 0
        else {"count": 0}
    )
    fd_feepos_gmv_stats = (
        {
            "count": int(len(fd_feepos_night)),
            "min_gmv": float(fd_feepos_night["gmv_num"].min()),
            "max_gmv": float(fd_feepos_night["gmv_num"].max()),
            "by_fee": {str(k): int(v) for k, v in fd_feepos_night["delivery_fee"].value_counts().items()},
            "by_promo": {repr(k): int(v) for k, v in fd_feepos_night["promo_code"].value_counts().items()},
            "by_city": {str(k): int(v) for k, v in fd_feepos_night["city_norm"].value_counts().items()},
            "by_source": {str(k): int(v) for k, v in fd_feepos_night["source_system"].value_counts().items()},
            "by_date_range": [
                str(fd_feepos_night["created_at_ist"].min()),
                str(fd_feepos_night["created_at_ist"].max()),
            ],
        }
        if len(fd_feepos_night) > 0
        else {"count": 0}
    )

    # Check day delivery_fee == 0 vs GMV too (to understand normal free-delivery threshold!)
    day_fee0 = deliv_clean_mem[(~deliv_clean_mem["is_night_ist"]) & (deliv_clean_mem["delivery_fee_num"] == 0)]
    day_feepos = deliv_clean_mem[(~deliv_clean_mem["is_night_ist"]) & (deliv_clean_mem["delivery_fee_num"] > 0)]
    fee_structure_day = {
        "day_fee_eq_0_rows": int(len(day_fee0)),
        "day_fee_eq_0_gmv_min": float(day_fee0["gmv_num"].min()) if len(day_fee0) else None,
        "day_fee_eq_0_gmv_max": float(day_fee0["gmv_num"].max()) if len(day_fee0) else None,
        "day_fee_eq_0_by_promo": {repr(k): int(v) for k, v in day_fee0["promo_code"].value_counts().items()},
        "day_fee_gt_0_rows": int(len(day_feepos)),
        "day_fee_gt_0_gmv_min": float(day_feepos["gmv_num"].min()) if len(day_feepos) else None,
        "day_fee_gt_0_gmv_max": float(day_feepos["gmv_num"].max()) if len(day_feepos) else None,
        "day_fee_gt_0_by_fee": {str(k): int(v) for k, v in day_feepos["delivery_fee"].value_counts().items()},
    }

    experiment_report = {
        "rows": len(exp_raw),
        "distinct_customers": int(exp_raw["customer_id"].nunique()),
        "group_counts_raw": {repr(k): int(v) for k, v in exp_raw["experiment_group"].value_counts().items()},
        "assigned_at_counts_raw": {repr(k): int(v) for k, v in exp_raw["assigned_at"].value_counts().items()},
        "users_with_multiple_rows": len(users_multi_rows),
        "users_in_both_groups_count": len(users_in_both_groups),
        "users_in_both_groups_sample": exp_raw[exp_raw["customer_id"].isin(users_in_both_groups[:10])]
        .sort_values(["customer_id", "experiment_group"])
        .to_dict(orient="records"),
        "users_same_group_duplicate_count": len(users_same_group_dup),
        "users_in_both_groups_night_orders_since_launch": int(
            (sl_night["customer_id"].isin(set(users_in_both_groups))).sum()
        ),
        "fee_vs_exp_all": fee_vs_exp_all,
        "fee_vs_exp_night_since_launch_by_promo": fee_vs_exp_night_sl_promo,
        "fee_vs_exp_day_since_launch_by_promo": fee_vs_exp_day_sl_promo,
        "control_fee0_night_since_launch": ctrl_fee0_gmv_stats,
        "free_delivery_feepos_night_since_launch": fd_feepos_gmv_stats,
        "control_fee0_night_samples": ctrl_fee0_night[["raw_row_num"] + raw_cols].head(5).to_dict(orient="records"),
        "free_delivery_feepos_night_samples": fd_feepos_night[["raw_row_num"] + raw_cols].head(5).to_dict(orient="records"),
        "day_fee_structure_reference": fee_structure_day,
    }

    # =========================================================================
    # STORE-NIGHT OPERATIONS (USER ADDITION #3)
    # =========================================================================
    max_ist_date = deliv_clean_mem["created_at_ist"].max().normalize()
    all_sl_nights = pd.date_range(start=LAUNCH_IST.normalize(), end=max_ist_date, freq="D")
    n_sl_nights = len(all_sl_nights)
    sl_night_strs = [d.strftime("%Y-%m-%d") for d in all_sl_nights]

    # Also check raw max_ist_date across ALL orders
    max_ist_date_all_raw = orders["created_at_ist"].max().normalize()
    n_sl_nights_all_raw = len(pd.date_range(start=LAUNCH_IST.normalize(), end=max_ist_date_all_raw, freq="D"))

    store_night_rows = []
    zero_order_store_nights_detail = []
    for _, srow in stores_raw.iterrows():
        sid = srow["store_id"]
        scity = srow["city"]
        nen = srow["night_enabled"].lower() == "true"

        s_night_all = deliv_clean_mem[(deliv_clean_mem["store_id"] == sid) & deliv_clean_mem["is_night_ist"]]
        s_night_pre = s_night_all[~s_night_all["since_launch_ist"]]
        s_night_sl = s_night_all[s_night_all["since_launch_ist"]]
        s_night_raw_all_status = orders[(orders["store_id"] == sid) & orders["is_night_ist"] & orders["since_launch_ist"] & (~orders["is_test_bool"])]

        active_dates = set(s_night_sl["ist_date"].unique())
        active_dates_any_status = set(s_night_raw_all_status["ist_date"].unique())
        zero_dates = sorted(set(sl_night_strs) - active_dates)
        zero_dates_any_status = sorted(set(sl_night_strs) - active_dates_any_status)

        store_night_rows.append(
            {
                "store_id": sid,
                "city": scity,
                "night_enabled": nen,
                "pre_launch_night_delivered_orders": int(len(s_night_pre)),
                "since_launch_night_delivered_orders": int(len(s_night_sl)),
                "since_launch_night_any_status_non_test_rows": int(len(s_night_raw_all_status)),
                "first_night_order_ist": str(s_night_all["created_at_ist"].min()) if len(s_night_all) else None,
                "last_night_order_ist": str(s_night_all["created_at_ist"].max()) if len(s_night_all) else None,
                "active_nights_since_launch_delivered": len(active_dates),
                "zero_order_nights_since_launch_delivered": len(zero_dates),
                "zero_order_nights_since_launch_any_status": len(zero_dates_any_status),
                "total_calendar_nights_since_launch": n_sl_nights,
            }
        )
        if nen and zero_dates:
            zero_order_store_nights_detail.append(
                {"store_id": sid, "city": scity, "zero_order_count": len(zero_dates), "sample_zero_dates": zero_dates[:10]}
            )

    sn_df = pd.DataFrame(store_night_rows)
    enabled_sn = sn_df[sn_df["night_enabled"]]
    disabled_sn = sn_df[~sn_df["night_enabled"]]

    # City-level rollup for night-enabled stores
    city_sn_summary = (
        enabled_sn.groupby("city")
        .agg(
            night_enabled_stores=("store_id", "count"),
            total_store_nights=("total_calendar_nights_since_launch", "sum"),
            active_store_nights_delivered=("active_nights_since_launch_delivered", "sum"),
            zero_order_store_nights_delivered=("zero_order_nights_since_launch_delivered", "sum"),
            zero_order_store_nights_any_status=("zero_order_nights_since_launch_any_status", "sum"),
            since_launch_night_delivered_orders=("since_launch_night_delivered_orders", "sum"),
            first_night_order_ist=("first_night_order_ist", "min"),
            last_night_order_ist=("last_night_order_ist", "max"),
        )
        .reset_index()
        .to_dict(orient="records")
    )

    store_nights_report = {
        "launch_date_ist": "2026-09-28",
        "max_ist_date_delivered_non_test": max_ist_date.strftime("%Y-%m-%d"),
        "max_ist_date_all_raw": max_ist_date_all_raw.strftime("%Y-%m-%d"),
        "calendar_nights_since_launch_delivered_range": n_sl_nights,
        "calendar_nights_since_launch_all_raw_range": n_sl_nights_all_raw,
        "night_enabled_store_count": int(len(enabled_sn)),
        "night_disabled_store_count": int(len(disabled_sn)),
        "total_enabled_store_nights_since_launch": int(enabled_sn["total_calendar_nights_since_launch"].sum()),
        "active_enabled_store_nights_delivered": int(enabled_sn["active_nights_since_launch_delivered"].sum()),
        "zero_order_enabled_store_nights_delivered": int(enabled_sn["zero_order_nights_since_launch_delivered"].sum()),
        "zero_order_enabled_store_nights_any_status": int(enabled_sn["zero_order_nights_since_launch_any_status"].sum()),
        "disabled_stores_with_any_night_orders": int((disabled_sn["since_launch_night_delivered_orders"] > 0).sum()),
        "disabled_stores_pre_launch_night_orders": int(disabled_sn["pre_launch_night_delivered_orders"].sum()),
        "by_city_night_enabled": city_sn_summary,
        "per_store": store_night_rows,
        "zero_order_store_nights_samples": zero_order_store_nights_detail,
    }

    # =========================================================================
    # ROW-COUNT WATERFALL FOR DECISIONS
    # =========================================================================
    waterfall = {
        "0_raw_orders_rows": int(len(orders)),
        "1a_after_drop_raw_exact_duplicates": int(len(orders.drop_duplicates(subset=raw_cols, keep="first"))),
        "1b_after_drop_ist_city_norm_exact_duplicates": int(len(orders.drop_duplicates(subset=norm_cols_both, keep="first"))),
        "1c_after_drop_ist_city_ignore_source_duplicates": int(
            len(orders.drop_duplicates(subset=norm_cols_both_no_source, keep="first"))
        ),
        "1d_after_drop_same_order_id_status_duplicates": int(
            len(orders.drop_duplicates(subset=["order_id", "status"], keep="first"))
        ),
        "2_after_oid_status_dedup_and_drop_is_test": int(
            len(orders[~orders["is_test_bool"]].drop_duplicates(subset=["order_id", "status"], keep="first"))
        ),
        "3_after_oid_status_dedup_non_test_status_counts": {
            str(k): int(v)
            for k, v in orders[~orders["is_test_bool"]]
            .drop_duplicates(subset=["order_id", "status"], keep="first")["status"]
            .value_counts()
            .items()
        },
        "4_delivered_non_test_dedup_all_16_weeks": int(len(deliv_clean_mem)),
        "4a_delivered_non_test_dedup_since_launch": int(deliv_clean_mem["since_launch_ist"].sum()),
        "4b_delivered_non_test_dedup_since_launch_night": int(
            (deliv_clean_mem["since_launch_ist"] & deliv_clean_mem["is_night_ist"]).sum()
        ),
        "4c_delivered_non_test_dedup_since_launch_day": int(
            (deliv_clean_mem["since_launch_ist"] & (~deliv_clean_mem["is_night_ist"])).sum()
        ),
        "4d_delivered_non_test_dedup_missing_delivered_minutes": int(deliv_clean_mem["delivered_minutes_num"].isna().sum()),
        "4e_delivered_non_test_dedup_missing_delivered_minutes_since_launch": int(
            (deliv_clean_mem["since_launch_ist"] & deliv_clean_mem["delivered_minutes_num"].isna()).sum()
        ),
        "4f_delivered_non_test_dedup_before_signup": int(deliv_clean_mem["before_signup"].sum()),
        "4g_delivered_non_test_dedup_orphan_customer": int((~deliv_clean_mem["customer_id"].isin(cust_ids)).sum()),
        "4h_delivered_non_test_dedup_orphan_store": int((~deliv_clean_mem["store_id"].isin(store_ids)).sum()),
        "4i_delivered_non_test_dedup_orphan_rider": int(
            ((deliv_clean_mem["rider_id"] != "") & (~deliv_clean_mem["rider_id"].isin(rider_ids))).sum()
        ),
        "4j_delivered_non_test_dedup_empty_rider": int((deliv_clean_mem["rider_id"] == "").sum()),
    }

    # Check if dropping is_test BEFORE vs AFTER dedup makes any difference
    d_before = orders[~orders["is_test_bool"]].drop_duplicates(subset=["order_id", "status"], keep="first")
    d_after = orders.drop_duplicates(subset=["order_id", "status"], keep="first")
    d_after = d_after[~d_after["is_test_bool"]]
    waterfall["check_dedup_order_diff_rows"] = int(len(d_before) - len(d_after))

    # Check distinct order_ids that have BOTH is_test=True and is_test=False
    oid_test_nu = orders.groupby("order_id")["is_test_bool"].nunique()
    waterfall["order_ids_with_conflicting_is_test"] = int((oid_test_nu > 1).sum())

    # Additional exact decision-impact metrics
    canonical_cities = set(stores_raw["city"].unique())
    raw_non_canonical_city_rows = int((~orders["city"].isin(canonical_cities)).sum())
    deliv_non_canonical_city_rows = int((~deliv_clean_mem["city"].isin(canonical_cities)).sum())

    test_only = orders[orders["is_test_bool"]]
    test_dedup = test_only.drop_duplicates(subset=["order_id"], keep="first")
    test_integrity = {
        "raw_rows": int(len(test_only)),
        "distinct_order_ids": int(len(test_dedup)),
        "distinct_by_status": {str(k): int(v) for k, v in test_dedup["status"].value_counts().items()},
        "pct_gmv_eq_1": round(100.0 * (test_only["gmv_num"] == 1.0).mean(), 4),
        "count_gmv_eq_1": int((test_only["gmv_num"] == 1.0).sum()),
        "count_cust_eq_C_TEST_QA": int((test_only["customer_id"] == "C_TEST_QA").sum()),
        "count_oid_starts_T": int(test_only["order_id"].str.startswith("T").sum()),
    }

    sl_deliv = deliv_clean_mem[deliv_clean_mem["since_launch_ist"]]
    sl_day_d = sl_deliv[~sl_deliv["is_night_ist"]]
    sl_night_d = sl_deliv[sl_deliv["is_night_ist"]]
    ontime_boundary = {
        "since_launch_day_total": int(len(sl_day_d)),
        "since_launch_day_eq_promised": int((sl_day_d["delivered_minutes_num"] == sl_day_d["promised_minutes_num"]).sum()),
        "since_launch_day_lt_promised": int((sl_day_d["delivered_minutes_num"] < sl_day_d["promised_minutes_num"]).sum()),
        "since_launch_day_gt_promised": int((sl_day_d["delivered_minutes_num"] > sl_day_d["promised_minutes_num"]).sum()),
        "since_launch_night_total": int(len(sl_night_d)),
        "since_launch_night_eq_promised": int((sl_night_d["delivered_minutes_num"] == sl_night_d["promised_minutes_num"]).sum()),
        "since_launch_night_lt_promised": int((sl_night_d["delivered_minutes_num"] < sl_night_d["promised_minutes_num"]).sum()),
        "since_launch_night_gt_promised": int((sl_night_d["delivered_minutes_num"] > sl_night_d["promised_minutes_num"]).sum()),
    }

    # Experiment assigned users with 0 orders (overall and night since launch)
    ordered_any_custs = set(deliv_clean_mem["customer_id"].unique())
    ordered_sl_night_custs = set(sl_night_d["customer_id"].unique())
    exp_activity = []
    for grp_name, gdf in exp_raw.groupby("experiment_group"):
        cset = set(gdf["customer_id"])
        exp_activity.append(
            {
                "experiment_group": str(grp_name),
                "assigned_users": len(cset),
                "users_with_ge1_delivered_order_all_16w": len(cset & ordered_any_custs),
                "users_with_0_delivered_orders_all_16w": len(cset - ordered_any_custs),
                "users_with_ge1_night_delivered_order_since_launch": len(cset & ordered_sl_night_custs),
                "users_with_0_night_delivered_orders_since_launch": len(cset - ordered_sl_night_custs),
            }
        )

    # Check if any delivered non-test order has >1 refund
    refund_per_orig = refund_dedup["base_order_id"].value_counts()
    max_refunds_per_orig = int(refund_per_orig.max()) if len(refund_per_orig) else 0

    # Check 2026-11-23 rows timestamp range
    nov23_df = orders[orders["created_at_ist"] >= pd.Timestamp("2026-11-23 00:00:00")]
    nov23_detail = {
        "rows": int(len(nov23_df)),
        "min_ts_ist": str(nov23_df["created_at_ist"].min()) if len(nov23_df) else None,
        "max_ts_ist": str(nov23_df["created_at_ist"].max()) if len(nov23_df) else None,
        "distinct_statuses": {str(k): int(v) for k, v in nov23_df["status"].value_counts().items()},
    }

    # Check duplicate counts strictly within delivered non-test vs all raw
    extra_decision_metrics = {
        "raw_non_canonical_city_rows": raw_non_canonical_city_rows,
        "raw_non_canonical_city_pct": round(100.0 * raw_non_canonical_city_rows / len(orders), 2),
        "deliv_non_canonical_city_rows": deliv_non_canonical_city_rows,
        "test_integrity": test_integrity,
        "ontime_boundary": ontime_boundary,
        "exp_user_activity": exp_activity,
        "max_refunds_per_original_order": max_refunds_per_orig,
        "nov23_detail": nov23_detail,
        "unique_orders_by_status_all_incl_test": {
            str(k): int(v)
            for k, v in orders.drop_duplicates(subset=["order_id"], keep="first")["status"].value_counts().items()
        },
        "dup_count_if_drop_test_first": int(
            orders[~orders["is_test_bool"]].duplicated(subset=["order_id"], keep="first").sum()
        ),
        "dup_count_delivered_non_test_only": int(
            orders[(~orders["is_test_bool"]) & (orders["status"] == "DELIVERED")].duplicated(subset=["order_id"], keep="first").sum()
        ),
        "dup_count_delivered_incl_test": int(
            orders[orders["status"] == "DELIVERED"].duplicated(subset=["order_id"], keep="first").sum()
        ),
        "refund_gmv_stats_distinct": {
            "min": float(refund_dedup["gmv_num"].min()),
            "p50": float(refund_dedup["gmv_num"].median()),
            "max": float(refund_dedup["gmv_num"].max()),
        },
    }

    result = {
        "file_inventory": inventory,
        "cost_sheet": cost_sheet,
        "readme_line_count": len(readme_text.splitlines()),
        "questions_line_count": len(questions_text.splitlines()),
        "tables_profile": tables_profile,
        "candidate_keys": candidate_keys,
        "join_coverage": join_coverage,
        "city_variants": {
            "orders_raw_counts": raw_city_counts_orders,
            "orders_normalized_counts": city_norm_counts_orders,
            "orders_variant_mapping": city_variant_table,
            "customers_raw_counts": raw_city_counts_customers,
            "stores_raw_counts": raw_city_counts_stores,
            "riders_raw_counts": raw_city_counts_riders,
            "cross_table_city_consistency": city_consistency,
        },
        "hunt_1_duplicates": duplicates_report,
        "hunt_3_timestamps": timestamps_report,
        "hunt_4_refunds": refunds_report,
        "hunt_5_test_orders": test_orders_report,
        "hunt_6_impossible_values": impossible_values,
        "hunt_6_missing_delivery_times": missing_delivery_report,
        "hunt_6_outliers": outliers_report,
        "hunt_6_experiment": experiment_report,
        "store_nights": store_nights_report,
        "row_count_waterfall": waterfall,
        "extra_decision_metrics": extra_decision_metrics,
    }

    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_JSON.write_text(json.dumps(to_builtin(result), indent=2), encoding="utf-8")
    print(f"Wrote {OUTPUT_JSON} ({OUTPUT_JSON.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
