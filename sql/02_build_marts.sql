-- Phase 2 Step 2: Build clean dimensions, store-nights spine, refund linkage,
-- and unit-economics delivered fact mart.
-- Reads cost parameters dynamically from data/processed/cost_sheet.json (no hardcoded cost constants).
-- Implements approved decisions D5, D6, D7, D8, D9 (Option A headline + B & C sensitivities), D10, D11.

CREATE OR REPLACE TABLE cost_params AS
SELECT
    CAST(gross_margin_on_goods AS DOUBLE) AS gross_margin_on_goods,
    CAST(packaging_cost_per_order AS DOUBLE) AS packaging_cost_per_order,
    CAST(night_store_cost_per_store_per_night_inr AS DOUBLE) AS night_store_cost_per_store_per_night_inr
FROM read_json_auto('data/processed/cost_sheet.json');

CREATE OR REPLACE TABLE dim_customers AS
SELECT
    TRIM(customer_id) AS customer_id,
    TRIM(city) AS city,
    CAST(signup_date AS DATE) AS signup_date
FROM read_csv_auto('data/raw/customers.csv', header = true);

CREATE OR REPLACE TABLE dim_stores AS
SELECT
    TRIM(store_id) AS store_id,
    TRIM(city) AS city,
    CAST(night_enabled AS BOOLEAN) AS night_enabled
FROM read_csv_auto('data/raw/stores.csv', header = true);

CREATE OR REPLACE TABLE dim_riders AS
SELECT
    TRIM(rider_id) AS rider_id,
    TRIM(city) AS city
FROM read_csv_auto('data/raw/riders.csv', header = true);

CREATE OR REPLACE TABLE dim_experiment AS
SELECT
    TRIM(customer_id) AS customer_id,
    TRIM(experiment_group) AS experiment_group,
    CAST(assigned_at AS DATE) AS assigned_at
FROM read_csv_auto('data/raw/experiment_assignment.csv', header = true);

CREATE OR REPLACE TABLE dim_cost_rider_by_hour AS
SELECT
    CAST(hour AS INTEGER) AS hour,
    CAST(rider_cost_per_order AS DOUBLE) AS rider_cost_per_order
FROM read_csv_auto('data/raw/cost_rider_by_hour.csv', header = true);

-- D5: Deduplicated refunds keyed by parent base_order_id (stripping '-R').
CREATE OR REPLACE TABLE refunds_linked AS
SELECT
    base_order_id,
    order_id AS refund_order_id,
    ABS(gmv) AS refund_gmv_abs,
    gmv AS refund_gmv_signed,
    created_at_ist AS refund_created_at_ist
FROM orders_all_cleaned
WHERE status = 'REFUNDED';

-- D10: Explicit night-enabled store-night calendar spine from launch (2026-09-28)
-- through last delivered order date (2026-11-22 = 56 nights; excludes 2026-11-23 refund-only spillover).
-- Structurally handles zero-order store-nights cleanly.
CREATE OR REPLACE TABLE store_nights AS
WITH bounds AS (
    SELECT
        DATE '2026-09-28' AS launch_date,
        MAX(order_date_ist) AS max_delivered_date
    FROM orders_all_cleaned
    WHERE status = 'DELIVERED'
),
calendar_dates AS (
    SELECT CAST(gs.d AS DATE) AS night_date
    FROM bounds b,
    LATERAL generate_series(b.launch_date, b.max_delivered_date, INTERVAL 1 DAY) AS gs(d)
),
night_orders_agg AS (
    SELECT
        o.store_id,
        o.order_date_ist AS night_date,
        COUNT(*) AS delivered_night_orders,
        SUM(o.gmv) AS gross_gmv,
        SUM(COALESCE(r.refund_gmv_abs, 0.0)) AS refund_gmv_abs
    FROM orders_all_cleaned o
    LEFT JOIN refunds_linked r
        ON o.order_id = r.base_order_id
    WHERE o.status = 'DELIVERED'
      AND o.is_since_launch
      AND o.is_night
    GROUP BY o.store_id, o.order_date_ist
)
SELECT
    s.store_id,
    s.city,
    cal.night_date,
    s.night_enabled,
    COALESCE(n.delivered_night_orders, 0)::BIGINT AS delivered_night_orders,
    (COALESCE(n.delivered_night_orders, 0) = 0) AS is_zero_order_night,
    COALESCE(n.gross_gmv, 0.0) AS gross_gmv,
    COALESCE(n.refund_gmv_abs, 0.0) AS refund_gmv_abs,
    cp.night_store_cost_per_store_per_night_inr AS fixed_night_store_cost,
    CASE
        WHEN COALESCE(n.delivered_night_orders, 0) > 0
            THEN cp.night_store_cost_per_store_per_night_inr / n.delivered_night_orders
        ELSE NULL
    END AS allocated_cost_per_order
FROM dim_stores s
CROSS JOIN calendar_dates cal
CROSS JOIN cost_params cp
LEFT JOIN night_orders_agg n
    ON s.store_id = n.store_id
   AND cal.night_date = n.night_date
WHERE s.night_enabled = TRUE
ORDER BY s.store_id, cal.night_date;

-- D6-D11: Primary cleaned delivered orders fact mart (1 row per unique non-test DELIVERED order).
CREATE OR REPLACE TABLE orders_delivered AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city,
    o.created_at_ist,
    o.order_date_ist,
    o.order_hour_ist,
    o.week_num,
    o.is_night,
    o.is_since_launch,
    o.source_system,
    o.status,
    s.night_enabled AS store_night_enabled,
    c.signup_date AS customer_signup_date,
    e.experiment_group,
    e.assigned_at AS experiment_assigned_at,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    (o.delivered_minutes <= o.promised_minutes) AS is_on_time,
    (r.refund_order_id IS NOT NULL) AS is_refunded,
    r.refund_order_id,
    COALESCE(r.refund_gmv_abs, 0.0) AS refund_gmv_abs,
    COALESCE(r.refund_gmv_signed, 0.0) AS refund_gmv_signed,
    r.refund_created_at_ist,
    (o.gmv - COALESCE(r.refund_gmv_abs, 0.0)) AS net_gmv,
    cp.gross_margin_on_goods AS gross_margin_rate,
    (cp.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
    rc.rider_cost_per_order AS rider_cost,
    cp.packaging_cost_per_order AS packaging_cost,
    CASE
        WHEN o.is_since_launch AND o.is_night
            THEN COALESCE(sn.allocated_cost_per_order, 0.0)
        ELSE 0.0
    END AS night_store_cost_allocated,
    -- D9 Option A (Headline): literal cost_sheet.json, refunds excluded from CM
    (
        cp.gross_margin_on_goods * (o.gmv - o.discount)
        + o.delivery_fee
        - rc.rider_cost_per_order
        - cp.packaging_cost_per_order
        - CASE WHEN o.is_since_launch AND o.is_night THEN COALESCE(sn.allocated_cost_per_order, 0.0) ELSE 0.0 END
    ) AS cm_headline,
    -- D9 Option B (Sensitivity): subtract 100% of refunded GMV (unresellable perishable cash loss)
    (
        cp.gross_margin_on_goods * (o.gmv - o.discount)
        + o.delivery_fee
        - COALESCE(r.refund_gmv_abs, 0.0)
        - rc.rider_cost_per_order
        - cp.packaging_cost_per_order
        - CASE WHEN o.is_since_launch AND o.is_night THEN COALESCE(sn.allocated_cost_per_order, 0.0) ELSE 0.0 END
    ) AS cm_sens_b,
    -- D9 Option C (Sensitivity): apply gross margin rate to (GMV - refund_gmv_abs - discount)
    (
        cp.gross_margin_on_goods * (o.gmv - COALESCE(r.refund_gmv_abs, 0.0) - o.discount)
        + o.delivery_fee
        - rc.rider_cost_per_order
        - cp.packaging_cost_per_order
        - CASE WHEN o.is_since_launch AND o.is_night THEN COALESCE(sn.allocated_cost_per_order, 0.0) ELSE 0.0 END
    ) AS cm_sens_c
FROM orders_all_cleaned o
LEFT JOIN refunds_linked r
    ON o.order_id = r.base_order_id
LEFT JOIN dim_stores s
    ON o.store_id = s.store_id
LEFT JOIN dim_customers c
    ON o.customer_id = c.customer_id
LEFT JOIN dim_riders ri
    ON o.rider_id = ri.rider_id
LEFT JOIN dim_experiment e
    ON o.customer_id = e.customer_id
LEFT JOIN dim_cost_rider_by_hour rc
    ON o.order_hour_ist = rc.hour
LEFT JOIN store_nights sn
    ON o.store_id = sn.store_id
   AND o.order_date_ist = sn.night_date
   AND o.is_night
   AND o.is_since_launch
CROSS JOIN cost_params cp
WHERE o.status = 'DELIVERED'
ORDER BY o.created_at_ist, o.order_id;
