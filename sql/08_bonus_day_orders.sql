-- Phase 8 (Bonus) Analysis 1: Do night users also order more in the day?
-- Strictly processed-only (reads exclusively from data/processed/*.parquet).
-- Night = 00:00:00 to 03:59:59 IST (is_night); Day = everything else.
-- Pre-launch = Weeks 1-8 (created_at_ist < 2026-09-28 00:00:00 IST); Post-launch = Weeks 9-16 (is_since_launch).
-- Scope: cleaned, delivered orders only. One row per customer (all 42,000 assigned customers, zero-order users kept).

CREATE OR REPLACE VIEW v_bonus_user_panel AS
WITH cust AS (
    SELECT
        c.customer_id,
        c.city,
        c.signup_date,
        e.experiment_group
    FROM read_parquet('data/processed/customers.parquet') AS c
    JOIN read_parquet('data/processed/experiment_assignment.parquet') AS e
        USING (customer_id)
),
ord AS (
    SELECT
        customer_id,
        COUNT(*) FILTER (WHERE NOT is_night AND NOT is_since_launch) AS day_orders_pre,
        COUNT(*) FILTER (WHERE NOT is_night AND is_since_launch)     AS day_orders_post,
        COUNT(*) FILTER (WHERE is_night AND is_since_launch)         AS night_orders_post
    FROM read_parquet('data/processed/orders_delivered.parquet')
    GROUP BY customer_id
)
SELECT
    cust.customer_id,
    cust.city,
    cust.signup_date,
    cust.experiment_group,
    COALESCE(ord.day_orders_pre, 0)    AS day_orders_pre,
    COALESCE(ord.day_orders_post, 0)   AS day_orders_post,
    COALESCE(ord.night_orders_post, 0) AS night_orders_post,
    -- Approved definition: night user = >= 1 cleaned delivered night order since launch
    (COALESCE(ord.night_orders_post, 0) >= 1) AS is_night_user,
    -- Per-week rates (8 pre-launch weeks, 8 post-launch weeks)
    COALESCE(ord.day_orders_pre, 0) / 8.0  AS day_orders_pre_per_week,
    COALESCE(ord.day_orders_post, 0) / 8.0 AS day_orders_post_per_week,
    (COALESCE(ord.day_orders_post, 0) - COALESCE(ord.day_orders_pre, 0)) / 8.0 AS day_change_per_week
FROM cust
LEFT JOIN ord USING (customer_id);
