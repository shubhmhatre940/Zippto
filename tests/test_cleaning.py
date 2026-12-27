"""Automated verification suite for Phase 2 cleaned datasets (Zippto Night Owl).

Design requirements:
- All processed-data tests run and pass strictly from data/processed/ alone
  (no dependency on data/raw/).
- All tests that inspect data/raw/ (including SHA-256 immutability and raw-to-clean
  reconciliation) skip cleanly with a clear message when data/raw/ is absent.
- All cost parameters are loaded dynamically from data/processed/cost_sheet.json.
- Explicitly verifies no join adds or drops delivered rows.
- Compares all monetary totals with a tolerance of ₹0.01.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import duckdb
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
RAW_DIR = Path(os.environ.get("ZIPPTO_RAW_DIR", str(REPO_ROOT / "data" / "raw")))
PROFILE_METRICS_JSON = REPO_ROOT / "outputs" / "data_profile_metrics.json"

MONEY_TOL = 0.01

REQUIRED_PROCESSED_FILES = [
    "cost_sheet.json",
    "orders_delivered.parquet",
    "orders_all_cleaned.parquet",
    "store_nights.parquet",
    "customers.parquet",
    "stores.parquet",
    "riders.parquet",
    "experiment_assignment.parquet",
    "cost_rider_by_hour.parquet",
]


def _raw_available() -> bool:
    return RAW_DIR.exists() and (RAW_DIR / "orders.csv").exists()


requires_raw = pytest.mark.skipif(
    not _raw_available(),
    reason=f"Raw data directory is absent ({RAW_DIR}); skipping raw-source verification test.",
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@pytest.fixture(scope="module")
def cost_sheet() -> dict:
    path = PROCESSED_DIR / "cost_sheet.json"
    assert path.exists(), f"Missing {path}"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def con() -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(":memory:")
    for fname in REQUIRED_PROCESSED_FILES:
        if fname.endswith(".parquet"):
            view_name = fname.removesuffix(".parquet")
            fpath = (PROCESSED_DIR / fname).as_posix()
            conn.execute(f"CREATE VIEW {view_name} AS SELECT * FROM read_parquet('{fpath}')")
    yield conn
    conn.close()


# =============================================================================
# PROCESSED-ONLY TESTS (MUST PASS USING data/processed/ ALONE)
# =============================================================================


def test_required_processed_files_exist() -> None:
    missing = [f for f in REQUIRED_PROCESSED_FILES if not (PROCESSED_DIR / f).exists()]
    assert not missing, f"Missing files in data/processed/: {missing}"


def test_cost_sheet_schema_and_positive_rates(cost_sheet: dict) -> None:
    for key in (
        "gross_margin_on_goods",
        "packaging_cost_per_order",
        "night_store_cost_per_store_per_night_inr",
    ):
        assert key in cost_sheet, f"Missing key {key} in data/processed/cost_sheet.json"
        assert float(cost_sheet[key]) > 0, f"Expected positive rate for {key}"


def test_exact_row_count_contracts(con: duckdb.DuckDBPyConnection) -> None:
    assert con.execute("SELECT COUNT(*) FROM orders_all_cleaned").fetchone()[0] == 335_647
    assert con.execute("SELECT COUNT(*) FROM orders_delivered").fetchone()[0] == 316_981
    assert con.execute("SELECT COUNT(*) FROM store_nights").fetchone()[0] == 896
    assert con.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 42_000
    assert con.execute("SELECT COUNT(*) FROM stores").fetchone()[0] == 28
    assert con.execute("SELECT COUNT(*) FROM riders").fetchone()[0] == 240
    assert con.execute("SELECT COUNT(*) FROM experiment_assignment").fetchone()[0] == 42_000
    assert con.execute("SELECT COUNT(*) FROM cost_rider_by_hour").fetchone()[0] == 24

    status_counts = dict(
        con.execute("SELECT status, COUNT(*) FROM orders_all_cleaned GROUP BY status").fetchall()
    )
    assert status_counts == {"DELIVERED": 316_981, "REFUNDED": 10_005, "CANCELLED": 8_661}

    sl_total, sl_night, sl_day = con.execute(
        """
        SELECT
            COUNT(*) FILTER (WHERE is_since_launch),
            COUNT(*) FILTER (WHERE is_since_launch AND is_night),
            COUNT(*) FILTER (WHERE is_since_launch AND NOT is_night)
        FROM orders_delivered
        """
    ).fetchone()
    assert sl_total == 173_726
    assert sl_night == 29_343
    assert sl_day == 144_383
    assert sl_night + sl_day == sl_total


def test_no_join_adds_or_drops_delivered_rows(con: duckdb.DuckDBPyConnection) -> None:
    base_count = con.execute(
        "SELECT COUNT(*) FROM orders_all_cleaned WHERE status = 'DELIVERED'"
    ).fetchone()[0]
    delivered_count = con.execute("SELECT COUNT(*) FROM orders_delivered").fetchone()[0]
    assert delivered_count == base_count == 316_981

    join_queries = {
        "refunds": """
            SELECT COUNT(*) FROM orders_all_cleaned o
            LEFT JOIN (SELECT * FROM orders_all_cleaned WHERE status = 'REFUNDED') r
                ON o.order_id = r.base_order_id
            WHERE o.status = 'DELIVERED'
        """,
        "stores": """
            SELECT COUNT(*) FROM orders_all_cleaned o
            INNER JOIN stores s ON o.store_id = s.store_id
            WHERE o.status = 'DELIVERED'
        """,
        "customers": """
            SELECT COUNT(*) FROM orders_all_cleaned o
            INNER JOIN customers c ON o.customer_id = c.customer_id
            WHERE o.status = 'DELIVERED'
        """,
        "riders": """
            SELECT COUNT(*) FROM orders_all_cleaned o
            INNER JOIN riders ri ON o.rider_id = ri.rider_id
            WHERE o.status = 'DELIVERED'
        """,
        "experiment_assignment": """
            SELECT COUNT(*) FROM orders_all_cleaned o
            INNER JOIN experiment_assignment e ON o.customer_id = e.customer_id
            WHERE o.status = 'DELIVERED'
        """,
        "cost_rider_by_hour": """
            SELECT COUNT(*) FROM orders_all_cleaned o
            INNER JOIN cost_rider_by_hour rc ON o.order_hour_ist = rc.hour
            WHERE o.status = 'DELIVERED'
        """,
        "store_nights_left": """
            SELECT COUNT(*) FROM orders_all_cleaned o
            LEFT JOIN store_nights sn
                ON o.store_id = sn.store_id
               AND o.order_date_ist = sn.night_date
               AND o.is_night
               AND o.is_since_launch
            WHERE o.status = 'DELIVERED'
        """,
    }
    for label, sql in join_queries.items():
        cnt = con.execute(sql).fetchone()[0]
        assert cnt == base_count, f"Join '{label}' changed delivered row count: {cnt} != {base_count}"

    # Every since-launch night delivered order must match store_nights 1-to-1
    sl_night_matched = con.execute(
        """
        SELECT COUNT(*) FROM orders_all_cleaned o
        INNER JOIN store_nights sn
            ON o.store_id = sn.store_id
           AND o.order_date_ist = sn.night_date
        WHERE o.status = 'DELIVERED' AND o.is_since_launch AND o.is_night
        """
    ).fetchone()[0]
    assert sl_night_matched == 29_343


def test_keys_nulls_cities_and_time_invariants(con: duckdb.DuckDBPyConnection) -> None:
    # Unique order_id in both cleaned tables
    assert con.execute("SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM orders_all_cleaned").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM orders_delivered").fetchone()[0] == 0

    # Zero nulls on required delivered columns
    required_not_null = [
        "order_id",
        "customer_id",
        "store_id",
        "rider_id",
        "city",
        "created_at_ist",
        "order_date_ist",
        "order_hour_ist",
        "week_num",
        "is_night",
        "is_since_launch",
        "experiment_group",
        "gmv",
        "discount",
        "delivery_fee",
        "promised_minutes",
        "delivered_minutes",
        "is_on_time",
        "net_revenue",
        "rider_cost",
        "packaging_cost",
        "night_store_cost_allocated",
        "cm_headline",
        "cm_sens_b",
        "cm_sens_c",
    ]
    for col in required_not_null:
        nulls = con.execute(f"SELECT COUNT(*) FROM orders_delivered WHERE {col} IS NULL").fetchone()[0]
        assert nulls == 0, f"Unexpected NULLs in orders_delivered.{col}: {nulls}"

    # No test orders or C_TEST_QA remaining
    assert con.execute("SELECT COUNT(*) FROM orders_all_cleaned WHERE order_id LIKE 'T%' OR customer_id = 'C_TEST_QA'").fetchone()[0] == 0

    # Exactly 4 canonical cities matching stores.city 100%
    cities = {r[0] for r in con.execute("SELECT DISTINCT city FROM orders_delivered").fetchall()}
    store_cities = {r[0] for r in con.execute("SELECT DISTINCT city FROM stores").fetchall()}
    assert cities == store_cities == {"Bengaluru", "Gurugram", "Hyderabad", "Mumbai"}
    assert con.execute(
        "SELECT COUNT(*) FROM orders_delivered o JOIN stores s ON o.store_id = s.store_id WHERE o.city <> s.city"
    ).fetchone()[0] == 0

    # Time & operating invariants
    assert con.execute("SELECT COUNT(*) FROM orders_delivered WHERE order_hour_ist IN (4, 5)").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM orders_delivered WHERE NOT is_since_launch AND is_night").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM orders_delivered WHERE is_night AND NOT store_night_enabled").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM orders_delivered WHERE order_date_ist >= DATE '2026-11-23'").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM orders_delivered WHERE order_date_ist < customer_signup_date").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM orders_delivered WHERE week_num < 1 OR week_num > 16").fetchone()[0] == 0

    # Domain value checks
    assert con.execute("SELECT COUNT(*) FROM orders_delivered WHERE gmv <= 0 OR discount < 0 OR discount > gmv OR delivery_fee < 0").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM orders_delivered WHERE delivered_minutes <= 0 OR promised_minutes <= 0").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM orders_delivered WHERE is_on_time <> (delivered_minutes <= promised_minutes)").fetchone()[0] == 0


def test_refund_linkage_and_money_conservation(con: duckdb.DuckDBPyConnection) -> None:
    # 100% 1-to-1 refund linkage to delivered orders
    ref_in_all = con.execute("SELECT COUNT(*) FROM orders_all_cleaned WHERE status = 'REFUNDED'").fetchone()[0]
    ref_in_deliv = con.execute("SELECT COUNT(*) FROM orders_delivered WHERE is_refunded").fetchone()[0]
    orphans = con.execute(
        """
        SELECT COUNT(*) FROM orders_all_cleaned
        WHERE status = 'REFUNDED'
          AND base_order_id NOT IN (SELECT order_id FROM orders_delivered)
        """
    ).fetchone()[0]
    assert ref_in_all == ref_in_deliv == 10_005
    assert orphans == 0

    # Since-launch parent-timestamp attribution counts (D5)
    sl_day_ref, sl_night_ref, pre_ref = con.execute(
        """
        SELECT
            COUNT(*) FILTER (WHERE is_refunded AND is_since_launch AND NOT is_night),
            COUNT(*) FILTER (WHERE is_refunded AND is_since_launch AND is_night),
            COUNT(*) FILTER (WHERE is_refunded AND NOT is_since_launch)
        FROM orders_delivered
        """
    ).fetchone()
    assert sl_day_ref == 4_320
    assert sl_night_ref == 1_357
    assert pre_ref == 4_328

    # Refunded GMV conservation within ₹0.01
    ref_sum_all = con.execute(
        "SELECT -SUM(gmv) FROM orders_all_cleaned WHERE status = 'REFUNDED'"
    ).fetchone()[0]
    ref_sum_deliv = con.execute("SELECT SUM(refund_gmv_abs) FROM orders_delivered").fetchone()[0]
    assert ref_sum_deliv == pytest.approx(ref_sum_all, abs=MONEY_TOL)

    # Net GMV identity within ₹0.01
    gross_gmv, net_gmv = con.execute(
        "SELECT SUM(gmv), SUM(net_gmv) FROM orders_delivered"
    ).fetchone()
    assert net_gmv == pytest.approx(gross_gmv - ref_sum_deliv, abs=MONEY_TOL)

    # Pre-join vs post-join delivered GMV, discount, delivery fee conservation within ₹0.01
    pre_gmv, pre_disc, pre_fee = con.execute(
        "SELECT SUM(gmv), SUM(discount), SUM(delivery_fee) FROM orders_all_cleaned WHERE status = 'DELIVERED'"
    ).fetchone()
    post_gmv, post_disc, post_fee = con.execute(
        "SELECT SUM(gmv), SUM(discount), SUM(delivery_fee) FROM orders_delivered"
    ).fetchone()
    assert post_gmv == pytest.approx(pre_gmv, abs=MONEY_TOL)
    assert post_disc == pytest.approx(pre_disc, abs=MONEY_TOL)
    assert post_fee == pytest.approx(pre_fee, abs=MONEY_TOL)


def test_cost_sheet_formulas_and_store_nights_conservation(
    con: duckdb.DuckDBPyConnection, cost_sheet: dict
) -> None:
    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    pkg_rate = float(cost_sheet["packaging_cost_per_order"])
    sn_rate = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    # Store-nights spine checks (D10)
    sn_rows, zero_nights, min_d, max_d, spine_cost = con.execute(
        """
        SELECT
            COUNT(*),
            COUNT(*) FILTER (WHERE is_zero_order_night),
            MIN(night_date),
            MAX(night_date),
            SUM(fixed_night_store_cost)
        FROM store_nights
        """
    ).fetchone()
    assert sn_rows == 896
    assert zero_nights == 0
    assert str(min_d) == "2026-09-28"
    assert str(max_d) == "2026-11-22"
    assert spine_cost == pytest.approx(sn_rows * sn_rate, abs=MONEY_TOL)

    # Allocated night store cost conservation: overall, zero on day/pre-launch, and per store-night within ₹0.01
    alloc_sl_night, alloc_other = con.execute(
        """
        SELECT
            SUM(night_store_cost_allocated) FILTER (WHERE is_since_launch AND is_night),
            SUM(night_store_cost_allocated) FILTER (WHERE NOT (is_since_launch AND is_night))
        FROM orders_delivered
        """
    ).fetchone()
    assert alloc_sl_night == pytest.approx(spine_cost, abs=MONEY_TOL)
    assert alloc_other == pytest.approx(0.0, abs=MONEY_TOL)

    per_sn_max_err = con.execute(
        """
        SELECT MAX(ABS(sum_alloc - ?))
        FROM (
            SELECT store_id, order_date_ist, SUM(night_store_cost_allocated) AS sum_alloc
            FROM orders_delivered
            WHERE is_since_launch AND is_night
            GROUP BY store_id, order_date_ist
        )
        """,
        [sn_rate],
    ).fetchone()[0]
    assert per_sn_max_err <= MONEY_TOL

    # Independent recomputation of net_revenue, packaging, rider_cost, and D9 CM A/B/C within ₹0.01
    sums = con.execute(
        """
        SELECT
            COUNT(*),
            SUM(gmv),
            SUM(discount),
            SUM(delivery_fee),
            SUM(refund_gmv_abs),
            SUM(net_revenue),
            SUM(packaging_cost),
            SUM(rider_cost),
            SUM(night_store_cost_allocated),
            SUM(cm_headline),
            SUM(cm_sens_b),
            SUM(cm_sens_c)
        FROM orders_delivered
        """
    ).fetchone()
    (
        n_ord,
        s_gmv,
        s_disc,
        s_fee,
        s_ref,
        s_net_rev,
        s_pkg,
        s_rider,
        s_sn,
        s_cm_a,
        s_cm_b,
        s_cm_c,
    ) = sums

    expected_net_rev = gm_rate * (s_gmv - s_disc) + s_fee
    expected_pkg = n_ord * pkg_rate
    expected_rider = con.execute(
        """
        SELECT SUM(rc.rider_cost_per_order)
        FROM orders_delivered o
        JOIN cost_rider_by_hour rc ON o.order_hour_ist = rc.hour
        """
    ).fetchone()[0]

    assert s_net_rev == pytest.approx(expected_net_rev, abs=MONEY_TOL)
    assert s_pkg == pytest.approx(expected_pkg, abs=MONEY_TOL)
    assert s_rider == pytest.approx(expected_rider, abs=MONEY_TOL)
    assert s_cm_a == pytest.approx(expected_net_rev - expected_rider - expected_pkg - s_sn, abs=MONEY_TOL)
    assert s_cm_b == pytest.approx(s_cm_a - s_ref, abs=MONEY_TOL)
    assert s_cm_c == pytest.approx(
        gm_rate * (s_gmv - s_ref - s_disc) + s_fee - expected_rider - expected_pkg - s_sn,
        abs=MONEY_TOL,
    )


def test_experiment_integrity(con: duckdb.DuckDBPyConnection) -> None:
    # 0 duplicate assignments or users in both groups
    assert con.execute(
        "SELECT COUNT(*) - COUNT(DISTINCT customer_id) FROM experiment_assignment"
    ).fetchone()[0] == 0
    grp_counts = dict(
        con.execute("SELECT experiment_group, COUNT(*) FROM experiment_assignment GROUP BY experiment_group").fetchall()
    )
    assert grp_counts == {"free_delivery": 21_098, "control": 20_902}

    # 0 fee-waiver mismatches on night orders since launch, and ₹15 on all day orders
    mismatches = con.execute(
        """
        SELECT COUNT(*) FROM orders_delivered
        WHERE (is_since_launch AND is_night AND experiment_group = 'control' AND delivery_fee <> 25.0)
           OR (is_since_launch AND is_night AND experiment_group = 'free_delivery' AND delivery_fee <> 0.0)
           OR (NOT is_night AND delivery_fee <> 15.0)
        """
    ).fetchone()[0]
    assert mismatches == 0


# =============================================================================
# RAW-DEPENDENT TESTS (SKIP CLEANLY WHEN data/raw/ IS ABSENT)
# =============================================================================


@requires_raw
def test_raw_files_unmodified_sha256() -> None:
    assert PROFILE_METRICS_JSON.exists(), "Phase 1 profile metrics JSON missing for SHA-256 baseline"
    baseline = json.loads(PROFILE_METRICS_JSON.read_text(encoding="utf-8"))["file_inventory"]
    for item in baseline:
        raw_path = RAW_DIR / item["file"]
        assert raw_path.exists(), f"Expected raw file missing: {raw_path}"
        assert raw_path.stat().st_size == item["size_bytes"], f"Size changed for {item['file']}"
        assert _sha256(raw_path) == item["sha256"], f"SHA-256 changed for {item['file']}!"

    # Copied cost_sheet.json matches data/raw/cost_sheet.json byte-for-byte
    assert _sha256(PROCESSED_DIR / "cost_sheet.json") == _sha256(RAW_DIR / "cost_sheet.json")


@requires_raw
def test_raw_to_processed_counts_and_money_reconciliation(con: duckdb.DuckDBPyConnection) -> None:
    raw_orders_path = (RAW_DIR / "orders.csv").as_posix()
    raw_stats = con.execute(
        f"""
        WITH raw_o AS (
            SELECT
                TRIM(order_id) AS order_id,
                source_system,
                TRIM(status) AS status,
                created_at,
                CAST(gmv AS DOUBLE) AS gmv,
                CAST(discount AS DOUBLE) AS discount,
                CAST(delivery_fee AS DOUBLE) AS delivery_fee,
                (LOWER(TRIM(is_test)) = 'true') AS is_test
            FROM read_csv('{raw_orders_path}', header = true, all_varchar = true)
        ),
        dedup AS (
            SELECT *, ROW_NUMBER() OVER (
                PARTITION BY order_id
                ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END, created_at
            ) AS rn
            FROM raw_o
        )
        SELECT
            (SELECT COUNT(*) FROM raw_o) AS raw_rows,
            (SELECT COUNT(*) FROM raw_o WHERE RIGHT(created_at, 1) = 'Z') AS raw_utc_z,
            (SELECT COUNT(*) FROM raw_o WHERE source_system = 'legacy_pos') AS raw_legacy_pos,
            (SELECT COUNT(*) FROM dedup WHERE rn > 1) AS dup_removed,
            (SELECT COUNT(*) FROM dedup WHERE rn = 1 AND is_test) AS test_removed,
            (SELECT SUM(gmv) FROM dedup WHERE rn = 1 AND NOT is_test AND status = 'DELIVERED') AS deliv_gmv,
            (SELECT SUM(discount) FROM dedup WHERE rn = 1 AND NOT is_test AND status = 'DELIVERED') AS deliv_disc,
            (SELECT SUM(delivery_fee) FROM dedup WHERE rn = 1 AND NOT is_test AND status = 'DELIVERED') AS deliv_fee,
            (SELECT -SUM(gmv) FROM dedup WHERE rn = 1 AND NOT is_test AND status = 'REFUNDED') AS ref_gmv
        """
    ).fetchone()

    raw_rows, raw_utc_z, raw_legacy_pos, dup_removed, test_removed, r_gmv, r_disc, r_fee, r_ref = raw_stats
    assert raw_rows == 340_249
    assert raw_utc_z == raw_legacy_pos == 102_224
    assert dup_removed == 3_702
    assert test_removed == 900

    p_gmv, p_disc, p_fee, p_ref = con.execute(
        "SELECT SUM(gmv), SUM(discount), SUM(delivery_fee), SUM(refund_gmv_abs) FROM orders_delivered"
    ).fetchone()
    assert p_gmv == pytest.approx(r_gmv, abs=MONEY_TOL)
    assert p_disc == pytest.approx(r_disc, abs=MONEY_TOL)
    assert p_fee == pytest.approx(r_fee, abs=MONEY_TOL)
    assert p_ref == pytest.approx(r_ref, abs=MONEY_TOL)
