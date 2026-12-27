-- Q5: What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?
-- D8: Inclusive SLA (delivered_minutes <= promised_minutes); also shows strict < and avg minutes for context.

SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) AS orders,
    MIN(promised_minutes) AS promised_minutes,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_minutes,
    ROUND(MEDIAN(delivered_minutes), 2) AS median_delivered_minutes,
    COUNT(*) FILTER (WHERE delivered_minutes <= promised_minutes) AS on_time_orders_inclusive,
    ROUND(100.0 * COUNT(*) FILTER (WHERE delivered_minutes <= promised_minutes) / COUNT(*), 2) AS on_time_pct,
    COUNT(*) FILTER (WHERE delivered_minutes = promised_minutes) AS boundary_tie_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE delivered_minutes < promised_minutes) / COUNT(*), 2) AS strict_lt_on_time_pct
FROM read_parquet('data/processed/orders_delivered.parquet')
WHERE is_since_launch
GROUP BY is_night
ORDER BY is_night DESC;
