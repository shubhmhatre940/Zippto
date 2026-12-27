-- Q10 (MAIN QUERY — raw data): How many duplicate order rows did you remove?
-- D1 definition: all duplicate rows on order_id removed after IST + city normalization
-- (ignoring source_system), BEFORE removing test orders or filtering by status.
-- Also computes alternative definitions (non-test only = 3,685; non-test delivered only = 3,461) as notes.

WITH raw_orders AS (
    SELECT
        TRIM(order_id) AS order_id,
        TRIM(status) AS status,
        (LOWER(TRIM(is_test)) = 'true') AS is_test
    FROM read_csv('data/raw/orders.csv', header = true, all_varchar = true)
),
ranked_all AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY status) AS rn_all
    FROM raw_orders
),
ranked_non_test AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY status) AS rn_nt
    FROM raw_orders
    WHERE NOT is_test
),
ranked_deliv_non_test AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY status) AS rn_dnt
    FROM raw_orders
    WHERE NOT is_test AND status = 'DELIVERED'
)
SELECT
    (SELECT COUNT(*) FROM ranked_all WHERE rn_all > 1) AS duplicate_rows_removed_headline,
    (SELECT COUNT(*) FROM ranked_non_test WHERE rn_nt > 1) AS alt_drop_test_first_non_test_dups,
    (SELECT COUNT(*) FROM ranked_deliv_non_test WHERE rn_dnt > 1) AS alt_delivered_non_test_only_dups,
    (SELECT COUNT(*) FROM ranked_all WHERE rn_all > 1 AND status = 'DELIVERED') AS dups_delivered_incl_test,
    (SELECT COUNT(*) FROM ranked_all WHERE rn_all > 1 AND status = 'REFUNDED') AS dups_refunded,
    (SELECT COUNT(*) FROM ranked_all WHERE rn_all > 1 AND status = 'CANCELLED') AS dups_cancelled_incl_test,
    (SELECT COUNT(*) FROM ranked_all WHERE rn_all > 1 AND is_test) AS dups_in_test_orders
;
