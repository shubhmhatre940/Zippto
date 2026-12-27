-- Q7: Which city has the most negative contribution margin per night order?
-- Reads cost parameters dynamically from data/processed/cost_sheet.json and joins the full
-- data/processed/store_nights.parquet spine by city (including any zero-order store-nights).
-- D9: Reports Option A (headline), Option B (full refund loss), and Option C (margin-adjusted refund).

WITH cost_params AS (
    SELECT
        CAST(gross_margin_on_goods AS DOUBLE) AS gm_rate,
        CAST(packaging_cost_per_order AS DOUBLE) AS pkg_cost
    FROM read_json_auto('data/processed/cost_sheet.json')
),
city_store_nights AS (
    SELECT
        city,
        COUNT(*) AS store_nights_count,
        COUNT(*) FILTER (WHERE is_zero_order_night) AS zero_order_store_nights,
        SUM(fixed_night_store_cost) AS total_night_store_cost
    FROM read_parquet('data/processed/store_nights.parquet')
    GROUP BY city
),
city_orders AS (
    SELECT
        o.city,
        COUNT(*) AS night_orders,
        SUM(o.gmv) AS gross_gmv,
        SUM(o.discount) AS total_discount,
        SUM(o.delivery_fee) AS total_delivery_fee,
        SUM(o.refund_gmv_abs) AS total_refund_gmv,
        SUM(cp.gm_rate * (o.gmv - o.discount) + o.delivery_fee) AS total_net_revenue,
        SUM(cp.gm_rate * (o.gmv - o.refund_gmv_abs - o.discount) + o.delivery_fee) AS total_net_revenue_opt_c,
        SUM(rc.rider_cost_per_order) AS total_rider_cost,
        SUM(cp.pkg_cost) AS total_packaging_cost
    FROM read_parquet('data/processed/orders_delivered.parquet') o
    JOIN read_parquet('data/processed/cost_rider_by_hour.parquet') rc
        ON o.order_hour_ist = rc.hour
    CROSS JOIN cost_params cp
    WHERE o.is_since_launch
      AND o.is_night
    GROUP BY o.city
)
SELECT
    ROW_NUMBER() OVER (
        ORDER BY (co.total_net_revenue - co.total_rider_cost - co.total_packaging_cost - sn.total_night_store_cost) / co.night_orders ASC
    ) AS worst_rank_opt_a,
    co.city,
    co.night_orders,
    sn.store_nights_count,
    ROUND(co.night_orders * 1.0 / sn.store_nights_count, 2) AS avg_orders_per_store_night,
    ROUND(co.gross_gmv / co.night_orders, 2) AS aov_inr,
    ROUND(co.total_net_revenue / co.night_orders, 2) AS net_revenue_per_order,
    ROUND(co.total_rider_cost / co.night_orders, 2) AS rider_cost_per_order,
    ROUND(co.total_packaging_cost / co.night_orders, 2) AS packaging_cost_per_order,
    ROUND(sn.total_night_store_cost / co.night_orders, 2) AS night_store_cost_per_order,
    ROUND(co.total_refund_gmv / co.night_orders, 2) AS refund_gmv_per_order,
    -- D9 Option A (Headline)
    ROUND((co.total_net_revenue - co.total_rider_cost - co.total_packaging_cost - sn.total_night_store_cost) / co.night_orders, 2) AS cm_per_order_headline_opt_a,
    ROUND(co.total_net_revenue - co.total_rider_cost - co.total_packaging_cost - sn.total_night_store_cost, 2) AS total_cm_headline_opt_a,
    -- D9 Option B (Sensitivity: subtract 100% refund GMV)
    ROUND((co.total_net_revenue - co.total_refund_gmv - co.total_rider_cost - co.total_packaging_cost - sn.total_night_store_cost) / co.night_orders, 2) AS cm_per_order_sens_b,
    ROUND(co.total_net_revenue - co.total_refund_gmv - co.total_rider_cost - co.total_packaging_cost - sn.total_night_store_cost, 2) AS total_cm_sens_b,
    -- D9 Option C (Sensitivity: 22% margin on GMV - refund - discount)
    ROUND((co.total_net_revenue_opt_c - co.total_rider_cost - co.total_packaging_cost - sn.total_night_store_cost) / co.night_orders, 2) AS cm_per_order_sens_c,
    ROUND(co.total_net_revenue_opt_c - co.total_rider_cost - co.total_packaging_cost - sn.total_night_store_cost, 2) AS total_cm_sens_c
FROM city_orders co
JOIN city_store_nights sn
    ON co.city = sn.city
ORDER BY cm_per_order_headline_opt_a ASC;
