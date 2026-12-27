-- Q9: What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?
-- D5: Refunds linked via -R and attributed to the parent delivered order's IST timestamp.
-- Also reports order-level refund incidence (% of orders with a refund) for context.

SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) AS orders,
    COUNT(*) FILTER (WHERE is_refunded) AS refunded_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_refunded) / COUNT(*), 2) AS refunded_order_incidence_pct,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_gmv_abs), 2) AS refunded_gmv_inr,
    ROUND(100.0 * SUM(refund_gmv_abs) / SUM(gmv), 4) AS refund_rate_gmv_pct
FROM read_parquet('data/processed/orders_delivered.parquet')
WHERE is_since_launch
GROUP BY is_night
ORDER BY is_night DESC;
