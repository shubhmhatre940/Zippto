-- Q11 (FALLBACK QUERY — used only when data/raw/orders.csv is absent):
-- Reads Phase 2 cleaning audit generated directly from data/raw/orders.csv.

SELECT
    issues_audit.raw_total_rows AS total_raw_rows,
    issues_audit.raw_utc_rows AS raw_utc_rows_by_z_suffix,
    issues_audit.raw_utc_rows AS raw_utc_rows_by_legacy_pos,
    issues_audit.raw_utc_legacy_pos_mismatches AS signal_mismatches,
    ROUND(100.0 * issues_audit.raw_utc_rows / issues_audit.raw_total_rows, 2) AS utc_share_of_raw_rows_pct
FROM read_json_auto('outputs/cleaning_audit.json');
