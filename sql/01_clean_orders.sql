-- Phase 2 Step 1: Stage, standardize timestamps/cities, deduplicate, and remove test orders.
-- Strictly read-only on data/raw/orders.csv.
-- Implements approved decisions D1, D2, D3, D4, D5 (base_order_id), and D6.

CREATE OR REPLACE VIEW raw_orders AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city AS city_raw,
    created_at AS created_at_raw,
    source_system,
    status,
    gmv AS gmv_raw,
    discount AS discount_raw,
    delivery_fee AS delivery_fee_raw,
    promo_code AS promo_code_raw,
    promised_minutes AS promised_minutes_raw,
    delivered_minutes AS delivered_minutes_raw,
    is_test AS is_test_raw
FROM read_csv(
    'data/raw/orders.csv',
    header = true,
    all_varchar = true
);

CREATE OR REPLACE TABLE stg_orders AS
SELECT
    TRIM(order_id) AS order_id,
    TRIM(customer_id) AS customer_id,
    TRIM(store_id) AS store_id,
    TRIM(rider_id) AS rider_id,
    city_raw,
    CASE LOWER(TRIM(city_raw))
        WHEN 'bengaluru' THEN 'Bengaluru'
        WHEN 'bangalore' THEN 'Bengaluru'
        WHEN 'blr' THEN 'Bengaluru'
        WHEN 'mumbai' THEN 'Mumbai'
        WHEN 'bombay' THEN 'Mumbai'
        WHEN 'gurugram' THEN 'Gurugram'
        WHEN 'gurgaon' THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad'
        WHEN 'hyd' THEN 'Hyderabad'
        ELSE NULL
    END AS city,
    created_at_raw,
    (RIGHT(created_at_raw, 1) = 'Z') AS is_utc_raw,
    CASE
        WHEN source_system = 'legacy_pos' AND RIGHT(created_at_raw, 1) = 'Z' THEN
            strptime(REPLACE(REPLACE(created_at_raw, 'T', ' '), 'Z', ''), '%Y-%m-%d %H:%M:%S')
            + INTERVAL '5 hours 30 minutes'
        WHEN source_system = 'app' AND RIGHT(created_at_raw, 1) <> 'Z' THEN
            strptime(created_at_raw, '%Y-%m-%d %H:%M:%S')
        ELSE NULL
    END AS created_at_ist,
    source_system,
    TRIM(status) AS status,
    CAST(gmv_raw AS DOUBLE) AS gmv,
    CAST(discount_raw AS DOUBLE) AS discount,
    CAST(delivery_fee_raw AS DOUBLE) AS delivery_fee,
    NULLIF(TRIM(COALESCE(promo_code_raw, '')), '') AS promo_code,
    CAST(promised_minutes_raw AS INTEGER) AS promised_minutes,
    CAST(NULLIF(TRIM(COALESCE(delivered_minutes_raw, '')), '') AS DOUBLE) AS delivered_minutes,
    (LOWER(TRIM(is_test_raw)) = 'true') AS is_test
FROM raw_orders;

-- D1: Deduplicate all raw rows on order_id after IST + city normalization,
-- ignoring source_system (deterministic tie-break: prefer 'app' over 'legacy_pos',
-- then canonical raw city spelling).
CREATE OR REPLACE TABLE dedup_orders AS
WITH ranked AS (
    SELECT
        *,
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
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city,
    created_at_ist,
    CAST(created_at_ist AS DATE) AS order_date_ist,
    CAST(EXTRACT(HOUR FROM created_at_ist) AS INTEGER) AS order_hour_ist,
    CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', CAST(created_at_ist AS DATE)) / 7.0) AS INTEGER) + 1 AS week_num,
    (EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3) AS is_night,
    (created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS is_since_launch,
    source_system,
    is_utc_raw,
    status,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    is_test,
    CASE
        WHEN status = 'REFUNDED' AND RIGHT(order_id, 2) = '-R'
            THEN LEFT(order_id, LENGTH(order_id) - 2)
        ELSE order_id
    END AS base_order_id
FROM ranked
WHERE rn = 1;

-- D2: Remove all test orders (is_test = TRUE) across all statuses.
CREATE OR REPLACE TABLE orders_all_cleaned AS
SELECT
    order_id,
    base_order_id,
    customer_id,
    store_id,
    rider_id,
    city,
    created_at_ist,
    order_date_ist,
    order_hour_ist,
    week_num,
    is_night,
    is_since_launch,
    source_system,
    status,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes
FROM dedup_orders
WHERE NOT is_test;
