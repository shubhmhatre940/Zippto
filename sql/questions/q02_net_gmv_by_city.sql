-- Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
-- Source: data/processed/orders_delivered.parquet (refunds linked via -R and attributed to original order IST timestamp, D5)

SELECT
    ROW_NUMBER() OVER (ORDER BY SUM(gmv) - SUM(refund_gmv_abs) DESC) AS city_rank,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_gmv_abs), 2) AS refunded_gmv_inr,
    ROUND(SUM(gmv) - SUM(refund_gmv_abs), 2) AS net_gmv_inr,
    ROUND(100.0 * (SUM(gmv) - SUM(refund_gmv_abs)) / SUM(SUM(gmv) - SUM(refund_gmv_abs)) OVER (), 2) AS share_of_net_gmv_pct
FROM read_parquet('data/processed/orders_delivered.parquet')
WHERE is_since_launch
GROUP BY city
ORDER BY net_gmv_inr DESC;
