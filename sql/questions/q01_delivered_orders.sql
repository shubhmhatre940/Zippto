-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
-- Source: data/processed/orders_delivered.parquet (no data/raw dependency)

SELECT
    COUNT(*) AS delivered_orders_all_16_weeks,
    COUNT(*) FILTER (WHERE NOT is_since_launch) AS pre_launch_delivered_orders,
    COUNT(*) FILTER (WHERE is_since_launch) AS since_launch_delivered_orders,
    MIN(created_at_ist) AS min_created_at_ist,
    MAX(created_at_ist) AS max_created_at_ist
FROM read_parquet('data/processed/orders_delivered.parquet');
