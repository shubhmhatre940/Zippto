-- Phase 5: Experiment Deep-Dive, Randomisation Balance, Novelty & 24-Hour Cannibalisation
-- Strictly processed-only (reads exclusively from data/processed/*.parquet and cost_sheet.json).
-- Reuses Phase 2 margin columns (cm_headline, cm_sens_b, cm_sens_c, night_store_cost_allocated).
-- Night = 00:00:00 to 03:59:59 IST; Since launch = created_at_ist >= 2026-09-28 00:00:00 IST.

-- 1. Order-level since-launch delivered night orders (for conditional-on-ordering metrics with user-clustered SEs)
CREATE OR REPLACE VIEW v_exp_night_orders AS
SELECT
    order_id,
    customer_id,
    store_id,
    city,
    experiment_group,
    CASE WHEN experiment_group = 'free_delivery' THEN 1 ELSE 0 END AS is_treated,
    week_num,
    (week_num - 9) AS week_idx,
    order_date_ist,
    order_hour_ist,
    gmv,
    discount,
    delivery_fee,
    COALESCE(promo_code, 'NONE') AS promo_code,
    (promo_code = 'NIGHT15') AS has_night15,
    (gmv < 300.0) AS is_small_basket_lt300,
    is_on_time,
    is_refunded,
    refund_gmv_abs,
    net_revenue,
    rider_cost,
    packaging_cost,
    night_store_cost_allocated,
    -- Variable margin per order BEFORE fixed store cost (reusing Phase 2 columns)
    (cm_headline + night_store_cost_allocated) AS cm_before_store_a,
    (cm_sens_b + night_store_cost_allocated) AS cm_before_store_b,
    (cm_sens_c + night_store_cost_allocated) AS cm_before_store_c,
    -- Allocation-dependent margin per order AFTER fixed store cost
    cm_headline AS cm_after_store_a,
    cm_sens_b AS cm_after_store_b,
    cm_sens_c AS cm_after_store_c
FROM read_parquet('data/processed/orders_delivered.parquet')
WHERE is_since_launch
  AND is_night;

-- 2. Master user-level ITT table across ALL 42,000 assigned users (includes all zero-order users)
CREATE OR REPLACE VIEW v_exp_users_master AS
WITH pre_launch AS (
    SELECT
        customer_id,
        COUNT(*) AS pre_orders,
        SUM(gmv) AS pre_gmv,
        SUM(net_gmv) AS pre_net_gmv,
        SUM(cm_headline) AS pre_var_cm_a,
        SUM(cm_sens_b) AS pre_var_cm_b,
        SUM(cm_sens_c) AS pre_var_cm_c,
        COUNT(*) FILTER (WHERE order_hour_ist BETWEEN 20 AND 23) AS pre_late_evening_orders,
        COUNT(*) FILTER (WHERE promo_code IS NOT NULL) AS pre_promo_orders,
        COUNT(*) FILTER (WHERE is_refunded) AS pre_refund_orders,
        SUM(refund_gmv_abs) AS pre_refund_gmv
    FROM read_parquet('data/processed/orders_delivered.parquet')
    WHERE NOT is_since_launch
    GROUP BY customer_id
),
post_orders AS (
    SELECT
        customer_id,
        -- Night (00:00-03:59 IST)
        COUNT(*) FILTER (WHERE is_night) AS night_orders,
        SUM(gmv) FILTER (WHERE is_night) AS night_gmv,
        SUM(net_gmv) FILTER (WHERE is_night) AS night_net_gmv,
        SUM(cm_headline + night_store_cost_allocated) FILTER (WHERE is_night) AS night_var_cm_a,
        SUM(cm_sens_b + night_store_cost_allocated) FILTER (WHERE is_night) AS night_var_cm_b,
        SUM(cm_sens_c + night_store_cost_allocated) FILTER (WHERE is_night) AS night_var_cm_c,
        SUM(cm_headline) FILTER (WHERE is_night) AS night_alloc_cm_a,
        SUM(cm_sens_b) FILTER (WHERE is_night) AS night_alloc_cm_b,
        SUM(cm_sens_c) FILTER (WHERE is_night) AS night_alloc_cm_c,
        COUNT(*) FILTER (WHERE is_night AND gmv < 300.0) AS night_small_basket_orders,
        COUNT(*) FILTER (WHERE is_night AND promo_code = 'NIGHT15') AS night_promo_orders,
        COUNT(*) FILTER (WHERE is_night AND is_refunded) AS night_refund_orders,
        SUM(refund_gmv_abs) FILTER (WHERE is_night) AS night_refund_gmv,
        -- First 2 weeks (Weeks 9-10) vs Last 2 weeks (Weeks 15-16) Night
        COUNT(*) FILTER (WHERE is_night AND week_num IN (9, 10)) AS night_orders_w9_10,
        SUM(cm_headline + night_store_cost_allocated) FILTER (WHERE is_night AND week_num IN (9, 10)) AS night_var_cm_a_w9_10,
        SUM(cm_sens_b + night_store_cost_allocated) FILTER (WHERE is_night AND week_num IN (9, 10)) AS night_var_cm_b_w9_10,
        SUM(cm_sens_c + night_store_cost_allocated) FILTER (WHERE is_night AND week_num IN (9, 10)) AS night_var_cm_c_w9_10,
        COUNT(*) FILTER (WHERE is_night AND week_num IN (15, 16)) AS night_orders_w15_16,
        SUM(cm_headline + night_store_cost_allocated) FILTER (WHERE is_night AND week_num IN (15, 16)) AS night_var_cm_a_w15_16,
        SUM(cm_sens_b + night_store_cost_allocated) FILTER (WHERE is_night AND week_num IN (15, 16)) AS night_var_cm_b_w15_16,
        SUM(cm_sens_c + night_store_cost_allocated) FILTER (WHERE is_night AND week_num IN (15, 16)) AS night_var_cm_c_w15_16,
        -- Day (06:00-23:59 IST; band 04-08 has 0 orders in 04-05)
        COUNT(*) FILTER (WHERE NOT is_night) AS day_orders,
        SUM(gmv) FILTER (WHERE NOT is_night) AS day_gmv,
        SUM(net_gmv) FILTER (WHERE NOT is_night) AS day_net_gmv,
        SUM(cm_headline) FILTER (WHERE NOT is_night) AS day_var_cm_a,
        SUM(cm_sens_b) FILTER (WHERE NOT is_night) AS day_var_cm_b,
        SUM(cm_sens_c) FILTER (WHERE NOT is_night) AS day_var_cm_c,
        -- Day hour bands (cannibalisation granularity)
        COUNT(*) FILTER (WHERE NOT is_night AND order_hour_ist BETWEEN 4 AND 7) AS day_orders_04_08,
        COUNT(*) FILTER (WHERE NOT is_night AND order_hour_ist BETWEEN 8 AND 11) AS day_orders_08_12,
        COUNT(*) FILTER (WHERE NOT is_night AND order_hour_ist BETWEEN 12 AND 15) AS day_orders_12_16,
        COUNT(*) FILTER (WHERE NOT is_night AND order_hour_ist BETWEEN 16 AND 19) AS day_orders_16_20,
        COUNT(*) FILTER (WHERE NOT is_night AND order_hour_ist BETWEEN 20 AND 23) AS day_orders_20_24,
        -- Total 24-hour (Night + Day)
        COUNT(*) AS total_orders,
        SUM(gmv) AS total_gmv,
        SUM(net_gmv) AS total_net_gmv,
        SUM(cm_headline + night_store_cost_allocated) AS total_var_cm_a,
        SUM(cm_sens_b + night_store_cost_allocated) AS total_var_cm_b,
        SUM(cm_sens_c + night_store_cost_allocated) AS total_var_cm_c
    FROM read_parquet('data/processed/orders_delivered.parquet')
    WHERE is_since_launch
    GROUP BY customer_id
),
post_cancellations AS (
    SELECT
        customer_id,
        COUNT(*) FILTER (WHERE is_night AND status = 'CANCELLED') AS night_cancelled_orders,
        COUNT(*) FILTER (WHERE NOT is_night AND status = 'CANCELLED') AS day_cancelled_orders
    FROM read_parquet('data/processed/orders_all_cleaned.parquet')
    WHERE is_since_launch
    GROUP BY customer_id
)
SELECT
    e.customer_id,
    e.experiment_group,
    CASE WHEN e.experiment_group = 'free_delivery' THEN 1 ELSE 0 END AS is_treated,
    e.assigned_at,
    c.city,
    c.signup_date,
    DATEDIFF('day', c.signup_date, DATE '2026-09-28') AS tenure_days_at_launch,
    CASE
        WHEN c.signup_date < DATE '2025-10-01' THEN '2025-Q3 (Oldest)'
        WHEN c.signup_date < DATE '2026-01-01' THEN '2025-Q4'
        WHEN c.signup_date < DATE '2026-04-01' THEN '2026-Q1'
        ELSE '2026-Q2/Q3 (Newest)'
    END AS signup_cohort,
    -- Pre-launch covariates (Weeks 1-8)
    COALESCE(pr.pre_orders, 0)::BIGINT AS pre_orders,
    CASE WHEN COALESCE(pr.pre_orders, 0) > 0 THEN 1 ELSE 0 END AS pre_active,
    CASE
        WHEN COALESCE(pr.pre_orders, 0) = 0 THEN '0 pre orders'
        WHEN pr.pre_orders BETWEEN 1 AND 2 THEN '1-2 pre orders'
        WHEN pr.pre_orders BETWEEN 3 AND 5 THEN '3-5 pre orders'
        ELSE '6+ pre orders'
    END AS pre_activity_tier,
    COALESCE(pr.pre_gmv, 0.0) AS pre_gmv,
    COALESCE(pr.pre_net_gmv, 0.0) AS pre_net_gmv,
    COALESCE(pr.pre_var_cm_a, 0.0) AS pre_var_cm_a,
    COALESCE(pr.pre_var_cm_b, 0.0) AS pre_var_cm_b,
    COALESCE(pr.pre_var_cm_c, 0.0) AS pre_var_cm_c,
    COALESCE(pr.pre_late_evening_orders, 0)::BIGINT AS pre_late_evening_orders,
    COALESCE(pr.pre_promo_orders, 0)::BIGINT AS pre_promo_orders,
    COALESCE(pr.pre_refund_orders, 0)::BIGINT AS pre_refund_orders,
    COALESCE(pr.pre_refund_gmv, 0.0) AS pre_refund_gmv,
    -- Post-launch Night (Weeks 9-16)
    COALESCE(po.night_orders, 0)::BIGINT AS night_orders,
    CASE WHEN COALESCE(po.night_orders, 0) > 0 THEN 1 ELSE 0 END AS night_converted,
    COALESCE(po.night_gmv, 0.0) AS night_gmv,
    COALESCE(po.night_net_gmv, 0.0) AS night_net_gmv,
    COALESCE(po.night_var_cm_a, 0.0) AS night_var_cm_a,
    COALESCE(po.night_var_cm_b, 0.0) AS night_var_cm_b,
    COALESCE(po.night_var_cm_c, 0.0) AS night_var_cm_c,
    COALESCE(po.night_alloc_cm_a, 0.0) AS night_alloc_cm_a,
    COALESCE(po.night_alloc_cm_b, 0.0) AS night_alloc_cm_b,
    COALESCE(po.night_alloc_cm_c, 0.0) AS night_alloc_cm_c,
    COALESCE(po.night_small_basket_orders, 0)::BIGINT AS night_small_basket_orders,
    COALESCE(po.night_promo_orders, 0)::BIGINT AS night_promo_orders,
    COALESCE(po.night_refund_orders, 0)::BIGINT AS night_refund_orders,
    COALESCE(po.night_refund_gmv, 0.0) AS night_refund_gmv,
    -- First 2w vs Last 2w Night
    COALESCE(po.night_orders_w9_10, 0)::BIGINT AS night_orders_w9_10,
    CASE WHEN COALESCE(po.night_orders_w9_10, 0) > 0 THEN 1 ELSE 0 END AS night_converted_w9_10,
    COALESCE(po.night_var_cm_a_w9_10, 0.0) AS night_var_cm_a_w9_10,
    COALESCE(po.night_var_cm_b_w9_10, 0.0) AS night_var_cm_b_w9_10,
    COALESCE(po.night_var_cm_c_w9_10, 0.0) AS night_var_cm_c_w9_10,
    COALESCE(po.night_orders_w15_16, 0)::BIGINT AS night_orders_w15_16,
    CASE WHEN COALESCE(po.night_orders_w15_16, 0) > 0 THEN 1 ELSE 0 END AS night_converted_w15_16,
    COALESCE(po.night_var_cm_a_w15_16, 0.0) AS night_var_cm_a_w15_16,
    COALESCE(po.night_var_cm_b_w15_16, 0.0) AS night_var_cm_b_w15_16,
    COALESCE(po.night_var_cm_c_w15_16, 0.0) AS night_var_cm_c_w15_16,
    -- Post-launch Day (Weeks 9-16)
    COALESCE(po.day_orders, 0)::BIGINT AS day_orders,
    CASE WHEN COALESCE(po.day_orders, 0) > 0 THEN 1 ELSE 0 END AS day_converted,
    COALESCE(po.day_gmv, 0.0) AS day_gmv,
    COALESCE(po.day_net_gmv, 0.0) AS day_net_gmv,
    COALESCE(po.day_var_cm_a, 0.0) AS day_var_cm_a,
    COALESCE(po.day_var_cm_b, 0.0) AS day_var_cm_b,
    COALESCE(po.day_var_cm_c, 0.0) AS day_var_cm_c,
    COALESCE(po.day_orders_04_08, 0)::BIGINT AS day_orders_04_08,
    COALESCE(po.day_orders_08_12, 0)::BIGINT AS day_orders_08_12,
    COALESCE(po.day_orders_12_16, 0)::BIGINT AS day_orders_12_16,
    COALESCE(po.day_orders_16_20, 0)::BIGINT AS day_orders_16_20,
    COALESCE(po.day_orders_20_24, 0)::BIGINT AS day_orders_20_24,
    -- Post-launch Total 24-Hour (Night + Day)
    COALESCE(po.total_orders, 0)::BIGINT AS total_orders,
    COALESCE(po.total_gmv, 0.0) AS total_gmv,
    COALESCE(po.total_net_gmv, 0.0) AS total_net_gmv,
    COALESCE(po.total_var_cm_a, 0.0) AS total_var_cm_a,
    COALESCE(po.total_var_cm_b, 0.0) AS total_var_cm_b,
    COALESCE(po.total_var_cm_c, 0.0) AS total_var_cm_c,
    -- Cancellations (post-launch)
    COALESCE(pc.night_cancelled_orders, 0)::BIGINT AS night_cancelled_orders,
    COALESCE(pc.day_cancelled_orders, 0)::BIGINT AS day_cancelled_orders
FROM read_parquet('data/processed/experiment_assignment.parquet') e
INNER JOIN read_parquet('data/processed/customers.parquet') c
    ON e.customer_id = c.customer_id
LEFT JOIN pre_launch pr
    ON e.customer_id = pr.customer_id
LEFT JOIN post_orders po
    ON e.customer_id = po.customer_id
LEFT JOIN post_cancellations pc
    ON e.customer_id = pc.customer_id;

-- 3. Balanced User x Week panel (42,000 users x 8 post-launch weeks = 336,000 rows)
-- Used for weekly lift with CIs and treatment x week interaction tests clustered by customer_id.
CREATE OR REPLACE VIEW v_exp_user_week_panel AS
WITH weeks AS (
    SELECT UNNEST([9, 10, 11, 12, 13, 14, 15, 16]) AS week_num
),
wk_agg AS (
    SELECT
        customer_id,
        week_num,
        COUNT(*) FILTER (WHERE is_night) AS night_orders,
        SUM(gmv) FILTER (WHERE is_night) AS night_gmv,
        SUM(cm_headline + night_store_cost_allocated) FILTER (WHERE is_night) AS night_var_cm_a,
        SUM(cm_sens_b + night_store_cost_allocated) FILTER (WHERE is_night) AS night_var_cm_b,
        SUM(cm_sens_c + night_store_cost_allocated) FILTER (WHERE is_night) AS night_var_cm_c,
        COUNT(*) FILTER (WHERE NOT is_night) AS day_orders,
        SUM(cm_headline) FILTER (WHERE NOT is_night) AS day_var_cm_a
    FROM read_parquet('data/processed/orders_delivered.parquet')
    WHERE is_since_launch
    GROUP BY customer_id, week_num
)
SELECT
    e.customer_id,
    e.experiment_group,
    CASE WHEN e.experiment_group = 'free_delivery' THEN 1 ELSE 0 END AS is_treated,
    w.week_num,
    (w.week_num - 9) AS week_idx,
    COALESCE(a.night_orders, 0)::BIGINT AS night_orders,
    CASE WHEN COALESCE(a.night_orders, 0) > 0 THEN 1 ELSE 0 END AS night_converted,
    COALESCE(a.night_gmv, 0.0) AS night_gmv,
    COALESCE(a.night_var_cm_a, 0.0) AS night_var_cm_a,
    COALESCE(a.night_var_cm_b, 0.0) AS night_var_cm_b,
    COALESCE(a.night_var_cm_c, 0.0) AS night_var_cm_c,
    COALESCE(a.day_orders, 0)::BIGINT AS day_orders,
    COALESCE(a.day_var_cm_a, 0.0) AS day_var_cm_a,
    (COALESCE(a.night_orders, 0) + COALESCE(a.day_orders, 0))::BIGINT AS total_orders,
    (COALESCE(a.night_var_cm_a, 0.0) + COALESCE(a.day_var_cm_a, 0.0)) AS total_var_cm_a
FROM read_parquet('data/processed/experiment_assignment.parquet') e
CROSS JOIN weeks w
LEFT JOIN wk_agg a
    ON e.customer_id = a.customer_id
   AND w.week_num = a.week_num;

-- 4. Delivery fee compliance audit (since-launch delivered orders)
CREATE OR REPLACE VIEW v_exp_compliance AS
SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
    experiment_group,
    delivery_fee,
    COUNT(*) AS orders
FROM read_parquet('data/processed/orders_delivered.parquet')
WHERE is_since_launch
GROUP BY 1, 2, 3
ORDER BY 1 DESC, 2, 3;
