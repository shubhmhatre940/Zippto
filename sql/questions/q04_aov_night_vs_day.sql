-- Q4: What is the average order value (GMV) of night orders and of day orders since launch?
-- D11: Headline AOV uses gross GMV on delivered orders (before discounts and refunds).
-- Also reports net-of-refund AOV and net-of-discount AOV for transparency.

SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_gross_gmv_inr,
    ROUND(MEDIAN(gmv), 2) AS median_gmv_inr,
    ROUND(AVG(net_gmv), 2) AS aov_net_of_refunds_inr,
    ROUND(AVG(gmv - discount), 2) AS aov_net_of_discounts_inr
FROM read_parquet('data/processed/orders_delivered.parquet')
WHERE is_since_launch
GROUP BY is_night
ORDER BY is_night DESC;
