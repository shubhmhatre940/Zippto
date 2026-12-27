"""Phase 2 Cleaning & Mart Build Pipeline for Zippto Night Owl.

- Never modifies data/raw/.
- Copies data/raw/cost_sheet.json -> data/processed/cost_sheet.json so downstream
  SQL, tests, analysis, and dashboard work without data/raw/.
- Runs sql/01_clean_orders.sql and sql/02_build_marts.sql in an in-memory DuckDB
  connection (leaves no *.duckdb files on disk).
- Exports clean Parquet tables to data/processed/ and writes outputs/cleaning_audit.json.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any

import duckdb

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "data" / "raw"
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
SQL_DIR = REPO_ROOT / "sql"
AUDIT_JSON = REPO_ROOT / "outputs" / "cleaning_audit.json"

PARQUET_EXPORTS = [
    ("orders_delivered", "orders_delivered.parquet"),
    ("orders_all_cleaned", "orders_all_cleaned.parquet"),
    ("store_nights", "store_nights.parquet"),
    ("dim_customers", "customers.parquet"),
    ("dim_stores", "stores.parquet"),
    ("dim_riders", "riders.parquet"),
    ("dim_experiment", "experiment_assignment.parquet"),
    ("dim_cost_rider_by_hour", "cost_rider_by_hour.parquet"),
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def q1(con: duckdb.DuckDBPyConnection, sql: str) -> Any:
    return con.execute(sql).fetchone()[0]


def q_dict(con: duckdb.DuckDBPyConnection, sql: str) -> dict[str, Any]:
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    row = cur.fetchone()
    return dict(zip(cols, row))


def q_rows(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict[str, Any]]:
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def run_pipeline() -> dict[str, Any]:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    AUDIT_JSON.parent.mkdir(parents=True, exist_ok=True)

    # 1. Copy cost_sheet.json (read-only on data/raw/) so SQL & downstream tools work without data/raw/
    raw_cost_sheet = RAW_DIR / "cost_sheet.json"
    processed_cost_sheet = PROCESSED_DIR / "cost_sheet.json"
    shutil.copyfile(raw_cost_sheet, processed_cost_sheet)
    cost_sheet = json.loads(processed_cost_sheet.read_text(encoding="utf-8"))

    # Run DuckDB from REPO_ROOT so relative SQL paths ('data/raw/...', 'data/processed/...') resolve cleanly
    prev_cwd = Path.cwd()
    os.chdir(REPO_ROOT)
    try:
        con = duckdb.connect(":memory:")
        con.execute((SQL_DIR / "01_clean_orders.sql").read_text(encoding="utf-8"))
        con.execute((SQL_DIR / "02_build_marts.sql").read_text(encoding="utf-8"))

        # Hard fail-loud pipeline assertions
        assert q1(con, "SELECT COUNT(*) FROM stg_orders WHERE created_at_ist IS NULL") == 0, "Timestamp parse failure!"
        assert q1(con, "SELECT COUNT(*) FROM stg_orders WHERE city IS NULL") == 0, "Unmapped city variant!"
        assert q1(
            con,
            "SELECT COUNT(*) FROM stg_orders WHERE (source_system = 'legacy_pos') <> is_utc_raw",
        ) == 0, "legacy_pos vs Z mismatch!"

        pre_join_deliv = int(q1(con, "SELECT COUNT(*) FROM orders_all_cleaned WHERE status = 'DELIVERED'"))
        post_join_deliv = int(q1(con, "SELECT COUNT(*) FROM orders_delivered"))
        assert pre_join_deliv == post_join_deliv, (
            f"Join altered delivered row count: pre={pre_join_deliv}, post={post_join_deliv}"
        )

        # Export all Parquet tables with ZSTD compression for compact Git-friendly storage
        for table_name, filename in PARQUET_EXPORTS:
            out_path = (PROCESSED_DIR / filename).as_posix()
            con.execute(
                f"COPY {table_name} TO '{out_path}' (FORMAT PARQUET, COMPRESSION ZSTD)"
            )

        # Collect comprehensive audit metrics for docs/data_quality.md and verification
        raw_status_counts = {
            r["status"]: int(r["cnt"])
            for r in q_rows(con, "SELECT status, COUNT(*) AS cnt FROM stg_orders GROUP BY status ORDER BY status")
        }
        dedup_status_counts = {
            r["status"]: int(r["cnt"])
            for r in q_rows(con, "SELECT status, COUNT(*) AS cnt FROM dedup_orders GROUP BY status ORDER BY status")
        }
        clean_status_counts = {
            r["status"]: int(r["cnt"])
            for r in q_rows(con, "SELECT status, COUNT(*) AS cnt FROM orders_all_cleaned GROUP BY status ORDER BY status")
        }

        dup_breakdown = q_rows(
            con,
            """
            WITH ranked AS (
                SELECT
                    order_id, status, is_test,
                    ROW_NUMBER() OVER (
                        PARTITION BY order_id
                        ORDER BY
                            CASE WHEN source_system = 'app' THEN 0 ELSE 1 END,
                            CASE WHEN city_raw = city THEN 0 ELSE 1 END,
                            created_at_raw,
                            city_raw
                    ) AS rn
                FROM stg_orders
            )
            SELECT is_test, status, COUNT(*) AS removed_rows
            FROM ranked
            WHERE rn > 1
            GROUP BY is_test, status
            ORDER BY is_test, status
            """,
        )

        test_removed_breakdown = q_rows(
            con,
            """
            SELECT status, COUNT(*) AS removed_rows
            FROM dedup_orders
            WHERE is_test
            GROUP BY status
            ORDER BY status
            """,
        )

        # Individual join row-count preservation checks on delivered orders
        join_preservation = {
            "base_delivered_in_orders_all_cleaned": pre_join_deliv,
            "after_left_join_refunds_linked": int(
                q1(
                    con,
                    """
                    SELECT COUNT(*) FROM orders_all_cleaned o
                    LEFT JOIN refunds_linked r ON o.order_id = r.base_order_id
                    WHERE o.status = 'DELIVERED'
                    """,
                )
            ),
            "after_left_join_dim_stores": int(
                q1(
                    con,
                    """
                    SELECT COUNT(*) FROM orders_all_cleaned o
                    LEFT JOIN dim_stores s ON o.store_id = s.store_id
                    WHERE o.status = 'DELIVERED'
                    """,
                )
            ),
            "after_left_join_dim_customers": int(
                q1(
                    con,
                    """
                    SELECT COUNT(*) FROM orders_all_cleaned o
                    LEFT JOIN dim_customers c ON o.customer_id = c.customer_id
                    WHERE o.status = 'DELIVERED'
                    """,
                )
            ),
            "after_left_join_dim_riders": int(
                q1(
                    con,
                    """
                    SELECT COUNT(*) FROM orders_all_cleaned o
                    LEFT JOIN dim_riders ri ON o.rider_id = ri.rider_id
                    WHERE o.status = 'DELIVERED'
                    """,
                )
            ),
            "after_left_join_dim_experiment": int(
                q1(
                    con,
                    """
                    SELECT COUNT(*) FROM orders_all_cleaned o
                    LEFT JOIN dim_experiment e ON o.customer_id = e.customer_id
                    WHERE o.status = 'DELIVERED'
                    """,
                )
            ),
            "after_left_join_dim_cost_rider_by_hour": int(
                q1(
                    con,
                    """
                    SELECT COUNT(*) FROM orders_all_cleaned o
                    LEFT JOIN dim_cost_rider_by_hour rc ON o.order_hour_ist = rc.hour
                    WHERE o.status = 'DELIVERED'
                    """,
                )
            ),
            "after_left_join_store_nights": int(
                q1(
                    con,
                    """
                    SELECT COUNT(*) FROM orders_all_cleaned o
                    LEFT JOIN store_nights sn
                        ON o.store_id = sn.store_id
                       AND o.order_date_ist = sn.night_date
                       AND o.is_night
                       AND o.is_since_launch
                    WHERE o.status = 'DELIVERED'
                    """,
                )
            ),
            "final_orders_delivered": post_join_deliv,
        }

        issues_audit = {
            "raw_total_rows": int(q1(con, "SELECT COUNT(*) FROM stg_orders")),
            "raw_utc_rows": int(q1(con, "SELECT COUNT(*) FROM stg_orders WHERE is_utc_raw")),
            "raw_ist_rows": int(q1(con, "SELECT COUNT(*) FROM stg_orders WHERE NOT is_utc_raw")),
            "raw_utc_legacy_pos_mismatches": int(
                q1(con, "SELECT COUNT(*) FROM stg_orders WHERE (source_system = 'legacy_pos') <> is_utc_raw")
            ),
            "raw_non_canonical_city_rows": int(q1(con, "SELECT COUNT(*) FROM stg_orders WHERE city_raw <> city")),
            "raw_city_edge_whitespace_rows": int(
                q1(con, "SELECT COUNT(*) FROM stg_orders WHERE city_raw <> TRIM(city_raw)")
            ),
            "raw_distinct_city_strings": int(q1(con, "SELECT COUNT(DISTINCT city_raw) FROM stg_orders")),
            "clean_distinct_city_strings": int(q1(con, "SELECT COUNT(DISTINCT city) FROM orders_all_cleaned")),
            "clean_city_vs_store_mismatches": int(
                q1(
                    con,
                    """
                    SELECT COUNT(*) FROM orders_delivered o
                    JOIN dim_stores s ON o.store_id = s.store_id
                    WHERE o.city <> s.city
                    """,
                )
            ),
            "raw_exact_full_row_duplicates": int(
                q1(
                    con,
                    """
                    SELECT COUNT(*) - COUNT(DISTINCT (
                        order_id, customer_id, store_id, rider_id, city_raw, created_at_raw,
                        source_system, status, gmv, discount, delivery_fee, promo_code,
                        promised_minutes, delivered_minutes, is_test
                    )) FROM stg_orders
                    """,
                )
            ),
            "ist_and_city_norm_duplicates_with_source": int(
                q1(
                    con,
                    """
                    SELECT COUNT(*) - COUNT(DISTINCT (
                        order_id, customer_id, store_id, rider_id, city, created_at_ist,
                        source_system, status, gmv, discount, delivery_fee, promo_code,
                        promised_minutes, delivered_minutes, is_test
                    )) FROM stg_orders
                    """,
                )
            ),
            "duplicates_removed_total": int(
                q1(con, "SELECT COUNT(*) FROM stg_orders") - q1(con, "SELECT COUNT(*) FROM dedup_orders")
            ),
            "duplicates_removed_breakdown": dup_breakdown,
            "dedup_total_rows": int(q1(con, "SELECT COUNT(*) FROM dedup_orders")),
            "raw_test_rows": int(q1(con, "SELECT COUNT(*) FROM stg_orders WHERE is_test")),
            "unique_test_orders_removed": int(q1(con, "SELECT COUNT(*) FROM dedup_orders WHERE is_test")),
            "unique_test_removed_breakdown": test_removed_breakdown,
            "raw_discount_gt_gmv_rows": int(
                q1(con, "SELECT COUNT(*) FROM stg_orders WHERE status <> 'REFUNDED' AND discount > gmv")
            ),
            "clean_discount_gt_gmv_rows": int(
                q1(con, "SELECT COUNT(*) FROM orders_all_cleaned WHERE status <> 'REFUNDED' AND discount > gmv")
            ),
            "raw_orphan_customer_rows": int(
                q1(
                    con,
                    "SELECT COUNT(*) FROM stg_orders WHERE customer_id NOT IN (SELECT customer_id FROM dim_customers)",
                )
            ),
            "clean_orphan_customer_rows": int(
                q1(
                    con,
                    "SELECT COUNT(*) FROM orders_all_cleaned WHERE customer_id NOT IN (SELECT customer_id FROM dim_customers)",
                )
            ),
            "orders_all_cleaned_total_rows": int(q1(con, "SELECT COUNT(*) FROM orders_all_cleaned")),
            "raw_status_counts": raw_status_counts,
            "dedup_status_counts": dedup_status_counts,
            "clean_status_counts": clean_status_counts,
            "refund_unique_rows": int(q1(con, "SELECT COUNT(*) FROM refunds_linked")),
            "refund_matched_to_delivered": int(
                q1(con, "SELECT COUNT(*) FROM orders_delivered WHERE is_refunded")
            ),
            "refund_orphan_count": int(
                q1(
                    con,
                    """
                    SELECT COUNT(*) FROM refunds_linked
                    WHERE base_order_id NOT IN (SELECT order_id FROM orders_delivered)
                    """,
                )
            ),
            "refund_since_launch_day": int(
                q1(con, "SELECT COUNT(*) FROM orders_delivered WHERE is_refunded AND is_since_launch AND NOT is_night")
            ),
            "refund_since_launch_night": int(
                q1(con, "SELECT COUNT(*) FROM orders_delivered WHERE is_refunded AND is_since_launch AND is_night")
            ),
            "refund_pre_launch": int(
                q1(con, "SELECT COUNT(*) FROM orders_delivered WHERE is_refunded AND NOT is_since_launch")
            ),
            "raw_nov23_lagged_refund_rows": int(
                q1(con, "SELECT COUNT(*) FROM stg_orders WHERE created_at_ist >= TIMESTAMP '2026-11-23 00:00:00'")
            ),
            "delivered_nov23_rows": int(
                q1(con, "SELECT COUNT(*) FROM orders_delivered WHERE created_at_ist >= TIMESTAMP '2026-11-23 00:00:00'")
            ),
            "delivered_total_rows": post_join_deliv,
            "delivered_pre_launch_rows": int(
                q1(con, "SELECT COUNT(*) FROM orders_delivered WHERE NOT is_since_launch")
            ),
            "delivered_since_launch_rows": int(
                q1(con, "SELECT COUNT(*) FROM orders_delivered WHERE is_since_launch")
            ),
            "delivered_since_launch_day_rows": int(
                q1(con, "SELECT COUNT(*) FROM orders_delivered WHERE is_since_launch AND NOT is_night")
            ),
            "delivered_since_launch_night_rows": int(
                q1(con, "SELECT COUNT(*) FROM orders_delivered WHERE is_since_launch AND is_night")
            ),
            "delivered_hours_4_5_rows": int(
                q1(con, "SELECT COUNT(*) FROM orders_delivered WHERE order_hour_ist IN (4, 5)")
            ),
            "delivered_missing_delivered_minutes": int(
                q1(con, "SELECT COUNT(*) FROM orders_delivered WHERE delivered_minutes IS NULL")
            ),
            "store_nights_total_rows": int(q1(con, "SELECT COUNT(*) FROM store_nights")),
            "store_nights_zero_order_rows": int(
                q1(con, "SELECT COUNT(*) FROM store_nights WHERE is_zero_order_night")
            ),
            "store_nights_min_date": str(q1(con, "SELECT MIN(night_date) FROM store_nights")),
            "store_nights_max_date": str(q1(con, "SELECT MAX(night_date) FROM store_nights")),
        }

        money_conservation = {
            "delivered_gmv_pre_join": float(
                q1(con, "SELECT SUM(gmv) FROM orders_all_cleaned WHERE status = 'DELIVERED'")
            ),
            "delivered_gmv_post_join": float(q1(con, "SELECT SUM(gmv) FROM orders_delivered")),
            "delivered_discount_pre_join": float(
                q1(con, "SELECT SUM(discount) FROM orders_all_cleaned WHERE status = 'DELIVERED'")
            ),
            "delivered_discount_post_join": float(q1(con, "SELECT SUM(discount) FROM orders_delivered")),
            "delivered_fee_pre_join": float(
                q1(con, "SELECT SUM(delivery_fee) FROM orders_all_cleaned WHERE status = 'DELIVERED'")
            ),
            "delivered_fee_post_join": float(q1(con, "SELECT SUM(delivery_fee) FROM orders_delivered")),
            "refund_gmv_all_cleaned_abs": float(
                q1(con, "SELECT -SUM(gmv) FROM orders_all_cleaned WHERE status = 'REFUNDED'")
            ),
            "refund_gmv_orders_delivered_abs": float(
                q1(con, "SELECT SUM(refund_gmv_abs) FROM orders_delivered")
            ),
            "net_gmv_orders_delivered": float(q1(con, "SELECT SUM(net_gmv) FROM orders_delivered")),
            "night_store_cost_spine_total": float(
                q1(con, "SELECT SUM(fixed_night_store_cost) FROM store_nights")
            ),
            "night_store_cost_allocated_delivered": float(
                q1(con, "SELECT SUM(night_store_cost_allocated) FROM orders_delivered")
            ),
            "net_revenue_delivered_all_16w": float(q1(con, "SELECT SUM(net_revenue) FROM orders_delivered")),
            "rider_cost_delivered_all_16w": float(q1(con, "SELECT SUM(rider_cost) FROM orders_delivered")),
            "packaging_cost_delivered_all_16w": float(q1(con, "SELECT SUM(packaging_cost) FROM orders_delivered")),
            "cm_headline_delivered_all_16w": float(q1(con, "SELECT SUM(cm_headline) FROM orders_delivered")),
            "cm_sens_b_delivered_all_16w": float(q1(con, "SELECT SUM(cm_sens_b) FROM orders_delivered")),
            "cm_sens_c_delivered_all_16w": float(q1(con, "SELECT SUM(cm_sens_c) FROM orders_delivered")),
            "since_launch_day_money": q_dict(
                con,
                """
                SELECT
                    COUNT(*) AS orders,
                    SUM(gmv) AS gross_gmv,
                    SUM(refund_gmv_abs) AS refund_gmv,
                    SUM(net_gmv) AS net_gmv,
                    SUM(discount) AS discount,
                    SUM(delivery_fee) AS delivery_fee,
                    SUM(net_revenue) AS net_revenue,
                    SUM(rider_cost) AS rider_cost,
                    SUM(packaging_cost) AS packaging_cost,
                    SUM(night_store_cost_allocated) AS night_store_cost,
                    SUM(cm_headline) AS cm_headline,
                    SUM(cm_sens_b) AS cm_sens_b,
                    SUM(cm_sens_c) AS cm_sens_c
                FROM orders_delivered
                WHERE is_since_launch AND NOT is_night
                """,
            ),
            "since_launch_night_money": q_dict(
                con,
                """
                SELECT
                    COUNT(*) AS orders,
                    SUM(gmv) AS gross_gmv,
                    SUM(refund_gmv_abs) AS refund_gmv,
                    SUM(net_gmv) AS net_gmv,
                    SUM(discount) AS discount,
                    SUM(delivery_fee) AS delivery_fee,
                    SUM(net_revenue) AS net_revenue,
                    SUM(rider_cost) AS rider_cost,
                    SUM(packaging_cost) AS packaging_cost,
                    SUM(night_store_cost_allocated) AS night_store_cost,
                    SUM(cm_headline) AS cm_headline,
                    SUM(cm_sens_b) AS cm_sens_b,
                    SUM(cm_sens_c) AS cm_sens_c
                FROM orders_delivered
                WHERE is_since_launch AND is_night
                """,
            ),
        }

        con.close()
    finally:
        os.chdir(prev_cwd)

    # Record processed output sizes & raw file SHA-256 hashes (proving data/raw untouched)
    processed_files = []
    for p in sorted(PROCESSED_DIR.iterdir()):
        if p.is_file() and p.name != ".gitkeep":
            processed_files.append(
                {
                    "file": p.name,
                    "size_bytes": p.stat().st_size,
                    "size_mb": round(p.stat().st_size / (1024 * 1024), 4),
                    "sha256": sha256_file(p),
                }
            )

    raw_hashes = {
        p.name: {"size_bytes": p.stat().st_size, "sha256": sha256_file(p)}
        for p in sorted(RAW_DIR.iterdir())
        if p.is_file()
    }

    audit = {
        "cost_sheet": cost_sheet,
        "issues_audit": issues_audit,
        "join_preservation": join_preservation,
        "money_conservation": money_conservation,
        "processed_files": processed_files,
        "raw_files_sha256": raw_hashes,
    }

    AUDIT_JSON.write_text(json.dumps(audit, indent=2), encoding="utf-8")
    total_bytes = sum(f["size_bytes"] for f in processed_files)
    print(f"Cleaning pipeline complete. Wrote {len(processed_files)} files to data/processed/ ({total_bytes / (1024*1024):.2f} MB total).")
    print(f"Audit written to {AUDIT_JSON} ({AUDIT_JSON.stat().st_size:,} bytes).")
    return audit


if __name__ == "__main__":
    run_pipeline()
