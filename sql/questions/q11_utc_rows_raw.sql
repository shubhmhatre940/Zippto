-- Q11 (MAIN QUERY — raw data): How many raw rows have timestamps stamped in UTC?
-- Verifies 100% agreement between trailing 'Z' timestamp format and source_system = 'legacy_pos' (D4).

SELECT
    COUNT(*) AS total_raw_rows,
    COUNT(*) FILTER (WHERE RIGHT(created_at, 1) = 'Z') AS raw_utc_rows_by_z_suffix,
    COUNT(*) FILTER (WHERE source_system = 'legacy_pos') AS raw_utc_rows_by_legacy_pos,
    COUNT(*) FILTER (WHERE (RIGHT(created_at, 1) = 'Z') <> (source_system = 'legacy_pos')) AS signal_mismatches,
    ROUND(100.0 * COUNT(*) FILTER (WHERE RIGHT(created_at, 1) = 'Z') / COUNT(*), 2) AS utc_share_of_raw_rows_pct
FROM read_csv('data/raw/orders.csv', header = true, all_varchar = true);
