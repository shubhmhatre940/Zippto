-- Q3: What share of orders since launch are night orders (%)?
-- Night = 00:00:00 to 03:59:59 IST; Since launch >= 2026-09-28 00:00:00 IST.

SELECT
    COUNT(*) FILTER (WHERE is_night) AS night_orders,
    COUNT(*) FILTER (WHERE NOT is_night) AS day_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*), 4) AS night_order_share_pct
FROM read_parquet('data/processed/orders_delivered.parquet')
WHERE is_since_launch;
