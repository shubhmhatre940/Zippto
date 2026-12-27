-- Phase 8 (Bonus) Analysis 2: Daily delivered night orders by city (forecast input).
-- Strictly processed-only (reads exclusively from data/processed/*.parquet).
-- Night = 00:00:00 to 03:59:59 IST; the night's date is the IST calendar date of the order
-- (identical to store_nights.night_date). Since launch = created_at_ist >= 2026-09-28 00:00:00 IST.
-- The grid is every enabled store-night, so days with zero orders would still appear.

CREATE OR REPLACE VIEW v_bonus_night_daily AS
WITH grid AS (
    SELECT
        city,
        night_date                   AS order_date,
        COUNT(*)                     AS store_nights,
        SUM(delivered_night_orders)  AS store_night_orders
    FROM read_parquet('data/processed/store_nights.parquet')
    WHERE night_enabled
    GROUP BY city, night_date
),
o AS (
    SELECT
        city,
        order_date_ist AS order_date,
        COUNT(*) AS night_orders,
        COUNT(*) FILTER (WHERE experiment_group = 'control')       AS night_orders_control,
        COUNT(*) FILTER (WHERE experiment_group = 'free_delivery') AS night_orders_free_delivery
    FROM read_parquet('data/processed/orders_delivered.parquet')
    WHERE is_night AND is_since_launch
    GROUP BY city, order_date_ist
)
SELECT
    g.city,
    g.order_date,
    9 + CAST(FLOOR(DATE_DIFF('day', DATE '2026-09-28', g.order_date) / 7) AS INTEGER) AS week_num,
    g.store_nights,
    g.store_night_orders,
    COALESCE(o.night_orders, 0)               AS night_orders,
    COALESCE(o.night_orders_control, 0)       AS night_orders_control,
    COALESCE(o.night_orders_free_delivery, 0) AS night_orders_free_delivery
FROM grid AS g
LEFT JOIN o USING (city, order_date)
ORDER BY g.city, g.order_date;

-- Assigned users by city and arm (used to scale control-arm night orders to 100% of users
-- in the fee-restored ASSUMPTION scenario, mirroring Phase 4 S7 logic).
CREATE OR REPLACE VIEW v_bonus_city_users AS
SELECT
    c.city,
    COUNT(*)                                                 AS total_users,
    COUNT(*) FILTER (WHERE e.experiment_group = 'control')   AS control_users
FROM read_parquet('data/processed/customers.parquet') AS c
JOIN read_parquet('data/processed/experiment_assignment.parquet') AS e
    USING (customer_id)
GROUP BY c.city;
