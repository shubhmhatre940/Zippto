-- Q6: What is the contribution margin per order for night and for day orders since launch
-- (net revenue after discounts, minus rider cost, packaging and night store cost,
-- including store-nights with no orders)?
-- Reads cost parameters dynamically from data/processed/cost_sheet.json and joins the full
-- data/processed/store_nights.parquet spine (896 store-nights across 16 night-enabled stores x 56 nights).
-- D9: Option A = headline (literal cost_sheet.json, excludes refunds);
--     Option B = sensitivity (subtract 100% of refund_gmv_abs);
--     Option C = sensitivity (apply gross margin rate to GMV - refund_gmv_abs - discount).

WITH cost_params AS (
    SELECT
        CAST(gross_margin_on_goods AS DOUBLE) AS gm_rate,
        CAST(packaging_cost_per_order AS DOUBLE) AS pkg_cost
    FROM read_json_auto('data/processed/cost_sheet.json')
),
store_night_total AS (
    SELECT
        COUNT(*) AS store_nights_count,
        COUNT(*) FILTER (WHERE is_zero_order_night) AS zero_order_store_nights,
        SUM(fixed_night_store_cost) AS total_night_store_cost
    FROM read_parquet('data/processed/store_nights.parquet')
),
order_agg AS (
    SELECT
        o.is_night,
        COUNT(*) AS orders,
        SUM(o.gmv) AS gross_gmv,
        SUM(o.discount) AS total_discount,
        SUM(o.delivery_fee) AS total_delivery_fee,
        SUM(o.refund_gmv_abs) AS total_refund_gmv,
        SUM(cp.gm_rate * (o.gmv - o.discount)) AS goods_margin_after_disc,
        SUM(cp.gm_rate * (o.gmv - o.discount) + o.delivery_fee) AS total_net_revenue,
        SUM(rc.rider_cost_per_order) AS total_rider_cost,
        SUM(cp.pkg_cost) AS total_packaging_cost,
        SUM(cp.gm_rate * (o.gmv - o.refund_gmv_abs - o.discount) + o.delivery_fee) AS total_net_revenue_opt_c
    FROM read_parquet('data/processed/orders_delivered.parquet') o
    JOIN read_parquet('data/processed/cost_rider_by_hour.parquet') rc
        ON o.order_hour_ist = rc.hour
    CROSS JOIN cost_params cp
    WHERE o.is_since_launch
    GROUP BY o.is_night
)
SELECT
    CASE WHEN a.is_night THEN 'Night' ELSE 'Day' END AS daypart,
    a.orders,
    CASE WHEN a.is_night THEN sn.store_nights_count ELSE 0 END AS store_nights_included,
    CASE WHEN a.is_night THEN sn.zero_order_store_nights ELSE 0 END AS zero_order_store_nights,
    ROUND(a.gross_gmv / a.orders, 2) AS gmv_per_order,
    ROUND(a.total_discount / a.orders, 2) AS discount_per_order,
    ROUND(a.goods_margin_after_disc / a.orders, 2) AS goods_margin_per_order,
    ROUND(a.total_delivery_fee / a.orders, 2) AS delivery_fee_per_order,
    ROUND(a.total_net_revenue / a.orders, 2) AS net_revenue_per_order,
    ROUND(a.total_rider_cost / a.orders, 2) AS rider_cost_per_order,
    ROUND(a.total_packaging_cost / a.orders, 2) AS packaging_cost_per_order,
    ROUND((CASE WHEN a.is_night THEN sn.total_night_store_cost ELSE 0.0 END) / a.orders, 2) AS night_store_cost_per_order,
    ROUND(a.total_refund_gmv / a.orders, 2) AS refund_gmv_per_order,
    -- D9 Option A (Headline)
    ROUND((a.total_net_revenue - a.total_rider_cost - a.total_packaging_cost - CASE WHEN a.is_night THEN sn.total_night_store_cost ELSE 0.0 END) / a.orders, 2) AS cm_per_order_headline_opt_a,
    ROUND(a.total_net_revenue - a.total_rider_cost - a.total_packaging_cost - CASE WHEN a.is_night THEN sn.total_night_store_cost ELSE 0.0 END, 2) AS total_cm_headline_opt_a,
    -- D9 Option B (Sensitivity: subtract 100% of refunded GMV)
    ROUND((a.total_net_revenue - a.total_refund_gmv - a.total_rider_cost - a.total_packaging_cost - CASE WHEN a.is_night THEN sn.total_night_store_cost ELSE 0.0 END) / a.orders, 2) AS cm_per_order_sens_b,
    ROUND(a.total_net_revenue - a.total_refund_gmv - a.total_rider_cost - a.total_packaging_cost - CASE WHEN a.is_night THEN sn.total_night_store_cost ELSE 0.0 END, 2) AS total_cm_sens_b,
    -- D9 Option C (Sensitivity: 22% margin on GMV - refund - discount)
    ROUND((a.total_net_revenue_opt_c - a.total_rider_cost - a.total_packaging_cost - CASE WHEN a.is_night THEN sn.total_night_store_cost ELSE 0.0 END) / a.orders, 2) AS cm_per_order_sens_c,
    ROUND(a.total_net_revenue_opt_c - a.total_rider_cost - a.total_packaging_cost - CASE WHEN a.is_night THEN sn.total_night_store_cost ELSE 0.0 END, 2) AS total_cm_sens_c
FROM order_agg a
CROSS JOIN store_night_total sn
ORDER BY a.is_night DESC;
