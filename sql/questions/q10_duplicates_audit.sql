-- Q10 (FALLBACK QUERY — used only when data/raw/orders.csv is absent):
-- Reads Phase 2 cleaning audit generated directly from data/raw/orders.csv.

WITH audit AS (
    SELECT issues_audit AS ia
    FROM read_json_auto('outputs/cleaning_audit.json')
),
brk AS (
    SELECT UNNEST(ia.duplicates_removed_breakdown) AS b
    FROM audit
)
SELECT
    (SELECT ia.duplicates_removed_total FROM audit) AS duplicate_rows_removed_headline,
    (SELECT SUM(b.removed_rows) FROM brk WHERE NOT b.is_test) AS alt_drop_test_first_non_test_dups,
    (SELECT SUM(b.removed_rows) FROM brk WHERE NOT b.is_test AND b.status = 'DELIVERED') AS alt_delivered_non_test_only_dups,
    (SELECT SUM(b.removed_rows) FROM brk WHERE b.status = 'DELIVERED') AS dups_delivered_incl_test,
    (SELECT SUM(b.removed_rows) FROM brk WHERE b.status = 'REFUNDED') AS dups_refunded,
    (SELECT SUM(b.removed_rows) FROM brk WHERE b.status = 'CANCELLED') AS dups_cancelled_incl_test,
    (SELECT SUM(b.removed_rows) FROM brk WHERE b.is_test) AS dups_in_test_orders
;
