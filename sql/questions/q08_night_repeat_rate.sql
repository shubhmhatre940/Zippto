-- Q8: What is the night repeat rate: of customers with at least one night order since launch,
-- what % placed 2 or more?

WITH customer_night_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM read_parquet('data/processed/orders_delivered.parquet')
    WHERE is_since_launch
      AND is_night
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS customers_with_ge1_night_order,
    COUNT(*) FILTER (WHERE night_orders >= 2) AS customers_with_ge2_night_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / COUNT(*), 2) AS night_repeat_rate_pct,
    ROUND(AVG(night_orders), 2) AS avg_night_orders_per_night_customer,
    MAX(night_orders) AS max_night_orders_single_customer
FROM customer_night_orders;
