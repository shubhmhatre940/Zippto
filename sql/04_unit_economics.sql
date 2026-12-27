-- Phase 4: Unit Economics Deep-Dive Views (strictly on data/processed/, zero data/raw/ dependency).
-- Reuses Phase 2 pre-computed margin columns (net_revenue, rider_cost, packaging_cost,
-- night_store_cost_allocated, cm_headline, cm_sens_b, cm_sens_c, refund_gmv_abs) and
-- spreads night store cost strictly via data/processed/store_nights.parquet and cost_sheet.json.

CREATE OR REPLACE VIEW cost_params AS
SELECT
    CAST(gross_margin_on_goods AS DOUBLE) AS gross_margin_on_goods,
    CAST(packaging_cost_per_order AS DOUBLE) AS packaging_cost_per_order,
    CAST(night_store_cost_per_store_per_night_inr AS DOUBLE) AS night_store_cost_per_store_per_night_inr
FROM read_json_auto('data/processed/cost_sheet.json');

CREATE OR REPLACE VIEW ue_base AS
SELECT
    o.*,
    -- Margin BEFORE store cost derived directly by reusing Phase 2 margin columns
    (o.cm_headline + o.night_store_cost_allocated) AS cm_before_store_a,
    (o.cm_sens_b + o.night_store_cost_allocated) AS cm_before_store_b,
    (o.cm_sens_c + o.night_store_cost_allocated) AS cm_before_store_c,
    (o.gross_margin_rate * (o.gmv - o.discount)) AS goods_margin_after_discount,
    CASE
        WHEN o.order_hour_ist BETWEEN 0 AND 3 THEN '00-04'
        WHEN o.order_hour_ist BETWEEN 4 AND 7 THEN '04-08'
        WHEN o.order_hour_ist BETWEEN 8 AND 11 THEN '08-12'
        WHEN o.order_hour_ist BETWEEN 12 AND 15 THEN '12-16'
        WHEN o.order_hour_ist BETWEEN 16 AND 19 THEN '16-20'
        ELSE '20-24'
    END AS hour_band,
    CASE
        WHEN o.order_hour_ist BETWEEN 0 AND 3 THEN 1
        WHEN o.order_hour_ist BETWEEN 4 AND 7 THEN 2
        WHEN o.order_hour_ist BETWEEN 8 AND 11 THEN 3
        WHEN o.order_hour_ist BETWEEN 12 AND 15 THEN 4
        WHEN o.order_hour_ist BETWEEN 16 AND 19 THEN 5
        ELSE 6
    END AS hour_band_sort,
    CAST(EXTRACT(ISODOW FROM o.created_at_ist) AS INTEGER) AS iso_dow,
    strftime(o.created_at_ist, '%a') AS day_of_week,
    CASE
        WHEN o.gmv < 300 THEN '<300'
        WHEN o.gmv < 450 THEN '300-449'
        WHEN o.gmv < 600 THEN '450-599'
        WHEN o.gmv < 800 THEN '600-799'
        ELSE '800+'
    END AS gmv_bucket,
    CASE
        WHEN o.gmv < 300 THEN 1
        WHEN o.gmv < 450 THEN 2
        WHEN o.gmv < 600 THEN 3
        WHEN o.gmv < 800 THEN 4
        ELSE 5
    END AS gmv_bucket_sort
FROM read_parquet('data/processed/orders_delivered.parquet') o
WHERE o.is_since_launch;

-- 1. Night vs Day Waterfall (since launch)
CREATE OR REPLACE VIEW ue_waterfall_daypart AS
SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS gmv_per_order,
    ROUND(AVG(discount), 2) AS discount_per_order,
    ROUND(AVG(goods_margin_after_discount), 2) AS gross_margin_22pct_per_order,
    ROUND(AVG(delivery_fee), 2) AS delivery_fee_per_order,
    ROUND(AVG(net_revenue), 2) AS net_revenue_per_order,
    ROUND(AVG(rider_cost), 2) AS rider_cost_per_order,
    ROUND(AVG(packaging_cost), 2) AS packaging_cost_per_order,
    ROUND(AVG(cm_before_store_a), 2) AS cm_before_store_a_per_order,
    ROUND(AVG(night_store_cost_allocated), 2) AS night_store_cost_per_order,
    ROUND(AVG(cm_headline), 2) AS cm_after_store_a_per_order,
    ROUND(AVG(refund_gmv_abs), 2) AS refund_gmv_per_order,
    ROUND(AVG(cm_before_store_b), 2) AS cm_before_store_b_per_order,
    ROUND(AVG(cm_sens_b), 2) AS cm_after_store_b_per_order,
    ROUND(AVG(cm_before_store_c), 2) AS cm_before_store_c_per_order,
    ROUND(AVG(cm_sens_c), 2) AS cm_after_store_c_per_order,
    ROUND(SUM(cm_before_store_a), 2) AS total_cm_before_store_a,
    ROUND(SUM(night_store_cost_allocated), 2) AS total_night_store_cost,
    ROUND(SUM(cm_headline), 2) AS total_cm_after_store_a,
    ROUND(SUM(cm_sens_b), 2) AS total_cm_after_store_b,
    ROUND(SUM(cm_sens_c), 2) AS total_cm_after_store_c
FROM ue_base
GROUP BY is_night
ORDER BY is_night DESC;

-- 2. Hour Band (00-04, 04-08, 08-12, 12-16, 16-20, 20-24) x City since launch (plus ALL cities)
CREATE OR REPLACE VIEW ue_hour_band_city AS
WITH bands AS (
    SELECT * FROM (VALUES
        (1, '00-04', TRUE),
        (2, '04-08', FALSE),
        (3, '08-12', FALSE),
        (4, '12-16', FALSE),
        (5, '16-20', FALSE),
        (6, '20-24', FALSE)
    ) AS t(band_sort, hour_band, is_night_band)
),
cities AS (
    SELECT DISTINCT city FROM read_parquet('data/processed/stores.parquet')
    UNION ALL
    SELECT 'ALL' AS city
),
agg_city AS (
    SELECT
        hour_band,
        city,
        COUNT(*) AS orders,
        AVG(gmv) AS aov,
        AVG(net_revenue) AS net_rev_per_ord,
        AVG(rider_cost) AS rider_cost_per_ord,
        AVG(packaging_cost) AS pkg_cost_per_ord,
        AVG(cm_before_store_a) AS cm_before_a,
        AVG(night_store_cost_allocated) AS store_cost_per_ord,
        AVG(cm_headline) AS cm_after_a,
        AVG(cm_before_store_b) AS cm_before_b,
        AVG(cm_sens_b) AS cm_after_b,
        AVG(cm_before_store_c) AS cm_before_c,
        AVG(cm_sens_c) AS cm_after_c,
        SUM(cm_headline) AS total_cm_a
    FROM ue_base
    GROUP BY hour_band, city
    UNION ALL
    SELECT
        hour_band,
        'ALL' AS city,
        COUNT(*) AS orders,
        AVG(gmv) AS aov,
        AVG(net_revenue) AS net_rev_per_ord,
        AVG(rider_cost) AS rider_cost_per_ord,
        AVG(packaging_cost) AS pkg_cost_per_ord,
        AVG(cm_before_store_a) AS cm_before_a,
        AVG(night_store_cost_allocated) AS store_cost_per_ord,
        AVG(cm_headline) AS cm_after_a,
        AVG(cm_before_store_b) AS cm_before_b,
        AVG(cm_sens_b) AS cm_after_b,
        AVG(cm_before_store_c) AS cm_before_c,
        AVG(cm_sens_c) AS cm_after_c,
        SUM(cm_headline) AS total_cm_a
    FROM ue_base
    GROUP BY hour_band
)
SELECT
    b.band_sort,
    b.hour_band,
    b.is_night_band,
    c.city,
    COALESCE(a.orders, 0) AS orders,
    ROUND(a.aov, 2) AS aov_inr,
    ROUND(a.net_rev_per_ord, 2) AS net_revenue_per_order,
    ROUND(a.rider_cost_per_ord, 2) AS rider_cost_per_order,
    ROUND(a.cm_before_a, 2) AS cm_before_store_a,
    ROUND(a.store_cost_per_ord, 2) AS night_store_cost_per_order,
    ROUND(a.cm_after_a, 2) AS cm_after_store_a,
    ROUND(a.cm_before_b, 2) AS cm_before_store_b,
    ROUND(a.cm_after_b, 2) AS cm_after_store_b,
    ROUND(a.cm_before_c, 2) AS cm_before_store_c,
    ROUND(a.cm_after_c, 2) AS cm_after_store_c,
    ROUND(a.total_cm_a, 2) AS total_cm_after_store_a,
    CASE WHEN a.cm_after_a > 0 THEN 'Yes' ELSE 'No' END AS is_margin_positive_opt_a,
    CASE WHEN a.cm_after_b > 0 THEN 'Yes' ELSE 'No' END AS is_margin_positive_opt_b,
    CASE WHEN a.cm_after_c > 0 THEN 'Yes' ELSE 'No' END AS is_margin_positive_opt_c
FROM bands b
CROSS JOIN cities c
LEFT JOIN agg_city a
    ON b.hour_band = a.hour_band
   AND c.city = a.city
ORDER BY b.band_sort, CASE WHEN c.city = 'ALL' THEN 'ZZZZ' ELSE c.city END;

-- 3. Night Unit Economics by City (joined with store_nights spine)
CREATE OR REPLACE VIEW ue_by_city_night AS
WITH sn_city AS (
    SELECT
        city,
        COUNT(DISTINCT store_id) AS night_stores,
        COUNT(*) AS store_nights,
        COUNT(*) FILTER (WHERE is_zero_order_night) AS zero_order_store_nights,
        SUM(fixed_night_store_cost) AS fixed_store_cost_total
    FROM read_parquet('data/processed/store_nights.parquet')
    GROUP BY city
),
ord_city AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        AVG(gmv) AS aov,
        AVG(discount) AS avg_discount,
        AVG(delivery_fee) AS avg_delivery_fee,
        AVG(net_revenue) AS avg_net_revenue,
        AVG(rider_cost) AS avg_rider_cost,
        AVG(packaging_cost) AS avg_packaging_cost,
        AVG(refund_gmv_abs) AS avg_refund_gmv,
        100.0 * SUM(refund_gmv_abs) / SUM(gmv) AS refund_rate_pct,
        100.0 * AVG(CAST(is_on_time AS DOUBLE)) AS on_time_pct,
        AVG(cm_before_store_a) AS cm_before_a,
        AVG(cm_before_store_b) AS cm_before_b,
        AVG(cm_before_store_c) AS cm_before_c,
        AVG(night_store_cost_allocated) AS store_cost_per_order,
        AVG(cm_headline) AS cm_after_a,
        AVG(cm_sens_b) AS cm_after_b,
        AVG(cm_sens_c) AS cm_after_c,
        SUM(cm_before_store_a) AS total_cm_before_a,
        SUM(cm_before_store_b) AS total_cm_before_b,
        SUM(cm_before_store_c) AS total_cm_before_c,
        SUM(cm_headline) AS total_cm_after_a,
        SUM(cm_sens_b) AS total_cm_after_b,
        SUM(cm_sens_c) AS total_cm_after_c
    FROM ue_base
    WHERE is_night
    GROUP BY city
)
SELECT
    o.city,
    s.night_stores,
    s.store_nights,
    s.zero_order_store_nights,
    o.night_orders,
    ROUND(o.night_orders * 1.0 / s.store_nights, 2) AS orders_per_store_night,
    ROUND(o.aov, 2) AS aov_inr,
    ROUND(o.avg_discount, 2) AS discount_per_order,
    ROUND(o.avg_delivery_fee, 2) AS delivery_fee_per_order,
    ROUND(o.avg_net_revenue, 2) AS net_revenue_per_order,
    ROUND(o.avg_rider_cost, 2) AS rider_cost_per_order,
    ROUND(o.avg_packaging_cost, 2) AS packaging_cost_per_order,
    ROUND(o.avg_refund_gmv, 2) AS refund_gmv_per_order,
    ROUND(o.refund_rate_pct, 2) AS refund_rate_pct,
    ROUND(o.on_time_pct, 2) AS on_time_pct,
    ROUND(o.cm_before_a, 2) AS cm_before_store_a,
    ROUND(o.cm_before_b, 2) AS cm_before_store_b,
    ROUND(o.cm_before_c, 2) AS cm_before_store_c,
    ROUND(o.store_cost_per_order, 2) AS night_store_cost_per_order,
    ROUND(o.cm_after_a, 2) AS cm_after_store_a,
    ROUND(o.cm_after_b, 2) AS cm_after_store_b,
    ROUND(o.cm_after_c, 2) AS cm_after_store_c,
    ROUND(s.fixed_store_cost_total, 2) AS fixed_store_cost_total,
    ROUND(o.total_cm_before_a, 2) AS total_cm_before_store_a,
    ROUND(o.total_cm_before_b, 2) AS total_cm_before_store_b,
    ROUND(o.total_cm_before_c, 2) AS total_cm_before_store_c,
    ROUND(o.total_cm_after_a, 2) AS total_cm_after_store_a,
    ROUND(o.total_cm_after_b, 2) AS total_cm_after_store_b,
    ROUND(o.total_cm_after_c, 2) AS total_cm_after_store_c
FROM ord_city o
JOIN sn_city s ON o.city = s.city
ORDER BY cm_after_store_a ASC;

-- 4. Night Unit Economics by Individual Store (all 16 night-enabled stores)
CREATE OR REPLACE VIEW ue_by_store_night AS
WITH sn_store AS (
    SELECT
        store_id,
        city,
        COUNT(*) AS store_nights,
        COUNT(*) FILTER (WHERE is_zero_order_night) AS zero_order_store_nights,
        MIN(delivered_night_orders) AS min_orders_per_night,
        MEDIAN(delivered_night_orders) AS median_orders_per_night,
        MAX(delivered_night_orders) AS max_orders_per_night,
        SUM(fixed_night_store_cost) AS fixed_store_cost_total
    FROM read_parquet('data/processed/store_nights.parquet')
    GROUP BY store_id, city
),
ord_store AS (
    SELECT
        store_id,
        COUNT(*) AS night_orders,
        AVG(gmv) AS aov,
        AVG(net_revenue) AS avg_net_revenue,
        AVG(cm_before_store_a) AS cm_before_a,
        AVG(cm_before_store_b) AS cm_before_b,
        AVG(cm_before_store_c) AS cm_before_c,
        AVG(night_store_cost_allocated) AS store_cost_per_order,
        AVG(cm_headline) AS cm_after_a,
        AVG(cm_sens_b) AS cm_after_b,
        AVG(cm_sens_c) AS cm_after_c,
        SUM(cm_before_store_a) AS total_cm_before_a,
        SUM(cm_headline) AS total_cm_after_a,
        SUM(cm_sens_b) AS total_cm_after_b,
        SUM(cm_sens_c) AS total_cm_after_c,
        100.0 * SUM(refund_gmv_abs) / SUM(gmv) AS refund_rate_pct
    FROM ue_base
    WHERE is_night
    GROUP BY store_id
)
SELECT
    s.store_id,
    s.city,
    s.store_nights,
    o.night_orders,
    ROUND(o.night_orders * 1.0 / s.store_nights, 2) AS avg_orders_per_store_night,
    s.min_orders_per_night,
    ROUND(s.median_orders_per_night, 1) AS median_orders_per_night,
    s.max_orders_per_night,
    ROUND(o.aov, 2) AS aov_inr,
    ROUND(o.refund_rate_pct, 2) AS refund_rate_pct,
    ROUND(o.cm_before_a, 2) AS cm_before_store_a,
    ROUND(o.store_cost_per_order, 2) AS night_store_cost_per_order,
    ROUND(o.cm_after_a, 2) AS cm_after_store_a,
    ROUND(o.cm_after_b, 2) AS cm_after_store_b,
    ROUND(o.cm_after_c, 2) AS cm_after_store_c,
    ROUND(s.fixed_store_cost_total, 2) AS fixed_store_cost_total,
    ROUND(o.total_cm_before_a, 2) AS total_cm_before_store_a,
    ROUND(o.total_cm_after_a, 2) AS total_cm_after_store_a,
    ROUND(o.total_cm_after_b, 2) AS total_cm_after_store_b,
    ROUND(o.total_cm_after_c, 2) AS total_cm_after_store_c
FROM sn_store s
JOIN ord_store o ON s.store_id = o.store_id
ORDER BY cm_after_store_a ASC;

-- 5. Night Unit Economics by Individual Night Hour (00, 01, 02, 03 IST)
CREATE OR REPLACE VIEW ue_by_night_hour AS
SELECT
    order_hour_ist AS hour_ist,
    printf('%02d:00-%02d:59', order_hour_ist, order_hour_ist) AS hour_label,
    COUNT(*) AS night_orders,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS share_of_night_orders_pct,
    ROUND(AVG(gmv), 2) AS aov_inr,
    ROUND(100.0 * AVG(CAST(is_on_time AS DOUBLE)), 2) AS on_time_pct,
    ROUND(100.0 * SUM(refund_gmv_abs) / SUM(gmv), 2) AS refund_rate_pct,
    ROUND(AVG(net_revenue), 2) AS net_revenue_per_order,
    ROUND(AVG(rider_cost), 2) AS rider_cost_per_order,
    ROUND(AVG(packaging_cost), 2) AS packaging_cost_per_order,
    ROUND(AVG(cm_before_store_a), 2) AS cm_before_store_a,
    ROUND(AVG(cm_before_store_b), 2) AS cm_before_store_b,
    ROUND(AVG(cm_before_store_c), 2) AS cm_before_store_c,
    ROUND(AVG(night_store_cost_allocated), 2) AS night_store_cost_per_order,
    ROUND(AVG(cm_headline), 2) AS cm_after_store_a,
    ROUND(AVG(cm_sens_b), 2) AS cm_after_store_b,
    ROUND(AVG(cm_sens_c), 2) AS cm_after_store_c,
    ROUND(SUM(cm_before_store_a), 2) AS total_cm_before_store_a,
    ROUND(SUM(cm_before_store_b), 2) AS total_cm_before_store_b,
    ROUND(SUM(cm_before_store_c), 2) AS total_cm_before_store_c,
    ROUND(SUM(cm_headline), 2) AS total_cm_after_store_a,
    ROUND(SUM(cm_sens_b), 2) AS total_cm_after_store_b,
    ROUND(SUM(cm_sens_c), 2) AS total_cm_after_store_c
FROM ue_base
WHERE is_night
GROUP BY order_hour_ist
ORDER BY order_hour_ist;

-- 6. Night Unit Economics by Week (Weeks 9-16 since launch)
CREATE OR REPLACE VIEW ue_by_week_night AS
WITH sn_wk AS (
    SELECT
        CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', night_date) / 7.0) AS INTEGER) + 1 AS week_num,
        MIN(night_date) AS week_start,
        MAX(night_date) AS week_end,
        COUNT(*) AS store_nights,
        SUM(fixed_night_store_cost) AS fixed_store_cost_total
    FROM read_parquet('data/processed/store_nights.parquet')
    GROUP BY 1
)
SELECT
    o.week_num,
    s.week_start,
    s.week_end,
    s.store_nights,
    COUNT(*) AS night_orders,
    ROUND(COUNT(*) * 1.0 / s.store_nights, 2) AS orders_per_store_night,
    ROUND(AVG(o.gmv), 2) AS aov_inr,
    ROUND(AVG(o.cm_before_store_a), 2) AS cm_before_store_a,
    ROUND(AVG(o.night_store_cost_allocated), 2) AS night_store_cost_per_order,
    ROUND(AVG(o.cm_headline), 2) AS cm_after_store_a,
    ROUND(AVG(o.cm_sens_b), 2) AS cm_after_store_b,
    ROUND(AVG(o.cm_sens_c), 2) AS cm_after_store_c,
    ROUND(SUM(o.cm_headline), 2) AS total_cm_after_store_a
FROM ue_base o
JOIN sn_wk s ON o.week_num = s.week_num
WHERE o.is_night
GROUP BY o.week_num, s.week_start, s.week_end, s.store_nights
ORDER BY o.week_num;

-- 7. Night Unit Economics by Day of Week (Mon-Sun since launch)
CREATE OR REPLACE VIEW ue_by_dow_night AS
WITH sn_dow AS (
    SELECT
        CAST(EXTRACT(ISODOW FROM night_date) AS INTEGER) AS iso_dow,
        COUNT(*) AS store_nights,
        SUM(fixed_night_store_cost) AS fixed_store_cost_total
    FROM read_parquet('data/processed/store_nights.parquet')
    GROUP BY 1
)
SELECT
    o.iso_dow,
    MIN(o.day_of_week) AS day_of_week,
    s.store_nights,
    COUNT(*) AS night_orders,
    ROUND(COUNT(*) * 1.0 / s.store_nights, 2) AS orders_per_store_night,
    ROUND(AVG(o.gmv), 2) AS aov_inr,
    ROUND(AVG(o.cm_before_store_a), 2) AS cm_before_store_a,
    ROUND(AVG(o.night_store_cost_allocated), 2) AS night_store_cost_per_order,
    ROUND(AVG(o.cm_headline), 2) AS cm_after_store_a,
    ROUND(AVG(o.cm_sens_b), 2) AS cm_after_store_b,
    ROUND(AVG(o.cm_sens_c), 2) AS cm_after_store_c,
    ROUND(SUM(o.cm_headline), 2) AS total_cm_after_store_a
FROM ue_base o
JOIN sn_dow s ON o.iso_dow = s.iso_dow
WHERE o.is_night
GROUP BY o.iso_dow, s.store_nights
ORDER BY o.iso_dow;

-- 8. Night Unit Economics by City x Experiment Group (control ₹25 fee vs free_delivery ₹0 fee)
CREATE OR REPLACE VIEW ue_by_city_experiment AS
SELECT
    city,
    experiment_group,
    COUNT(*) AS night_orders,
    ROUND(AVG(gmv), 2) AS aov_inr,
    ROUND(AVG(discount), 2) AS discount_per_order,
    ROUND(AVG(delivery_fee), 2) AS delivery_fee_per_order,
    ROUND(AVG(net_revenue), 2) AS net_revenue_per_order,
    ROUND(AVG(cm_before_store_a), 2) AS cm_before_store_a,
    ROUND(AVG(cm_before_store_b), 2) AS cm_before_store_b,
    ROUND(AVG(cm_before_store_c), 2) AS cm_before_store_c,
    ROUND(AVG(night_store_cost_allocated), 2) AS night_store_cost_per_order,
    ROUND(AVG(cm_headline), 2) AS cm_after_store_a,
    ROUND(AVG(cm_sens_b), 2) AS cm_after_store_b,
    ROUND(AVG(cm_sens_c), 2) AS cm_after_store_c,
    ROUND(SUM(cm_headline), 2) AS total_cm_after_store_a
FROM ue_base
WHERE is_night
GROUP BY city, experiment_group
ORDER BY city, experiment_group;

-- 9. Night Unit Economics by GMV Basket Bucket & Promo Code
CREATE OR REPLACE VIEW ue_by_gmv_bucket_night AS
SELECT
    gmv_bucket_sort,
    gmv_bucket,
    COUNT(*) AS night_orders,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS share_pct,
    ROUND(AVG(gmv), 2) AS avg_gmv,
    ROUND(AVG(cm_before_store_a), 2) AS cm_before_store_a,
    ROUND(AVG(cm_before_store_b), 2) AS cm_before_store_b,
    ROUND(AVG(night_store_cost_allocated), 2) AS night_store_cost_per_order,
    ROUND(AVG(cm_headline), 2) AS cm_after_store_a,
    ROUND(AVG(cm_sens_b), 2) AS cm_after_store_b,
    ROUND(SUM(cm_headline), 2) AS total_cm_after_store_a
FROM ue_base
WHERE is_night
GROUP BY gmv_bucket_sort, gmv_bucket
ORDER BY gmv_bucket_sort;

CREATE OR REPLACE VIEW ue_by_promo_night AS
SELECT
    COALESCE(promo_code, 'NONE') AS promo_code,
    COUNT(*) AS night_orders,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS share_pct,
    ROUND(AVG(gmv), 2) AS avg_gmv,
    ROUND(AVG(discount), 2) AS avg_discount,
    ROUND(AVG(cm_before_store_a), 2) AS cm_before_store_a,
    ROUND(AVG(night_store_cost_allocated), 2) AS night_store_cost_per_order,
    ROUND(AVG(cm_headline), 2) AS cm_after_store_a,
    ROUND(AVG(cm_sens_b), 2) AS cm_after_store_b,
    ROUND(SUM(cm_headline), 2) AS total_cm_after_store_a
FROM ue_base
WHERE is_night
GROUP BY 1
ORDER BY night_orders DESC;
