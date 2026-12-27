-- Q12: Experiment: how many night orders per assigned user did the free-delivery group
-- and the control group place since launch, and what is the % lift?
-- D11 & ITT rule: includes ALL assigned users in experiment_assignment.parquet
-- (including users with 0 night orders since launch).

WITH user_night_orders AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COALESCE(o.night_orders, 0) AS night_orders
    FROM read_parquet('data/processed/experiment_assignment.parquet') e
    LEFT JOIN (
        SELECT
            customer_id,
            COUNT(*) AS night_orders
        FROM read_parquet('data/processed/orders_delivered.parquet')
        WHERE is_since_launch
          AND is_night
        GROUP BY customer_id
    ) o
        ON e.customer_id = o.customer_id
),
grp AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        COUNT(*) FILTER (WHERE night_orders > 0) AS users_with_ge1_night_order,
        COUNT(*) FILTER (WHERE night_orders = 0) AS users_with_0_night_orders,
        SUM(night_orders) AS total_night_orders,
        AVG(night_orders) AS night_orders_per_assigned_user,
        100.0 * COUNT(*) FILTER (WHERE night_orders > 0) / COUNT(*) AS night_buyer_conversion_pct,
        SUM(night_orders) * 1.0 / NULLIF(COUNT(*) FILTER (WHERE night_orders > 0), 0) AS night_orders_per_active_night_buyer
    FROM user_night_orders
    GROUP BY experiment_group
)
SELECT
    g.experiment_group,
    g.assigned_users,
    g.users_with_ge1_night_order,
    g.users_with_0_night_orders,
    g.total_night_orders,
    ROUND(g.night_orders_per_assigned_user, 4) AS night_orders_per_assigned_user,
    ROUND(g.night_buyer_conversion_pct, 2) AS night_buyer_conversion_pct,
    ROUND(g.night_orders_per_active_night_buyer, 4) AS night_orders_per_active_night_buyer,
    ROUND(
        (SELECT night_orders_per_assigned_user FROM grp WHERE experiment_group = 'free_delivery')
        - (SELECT night_orders_per_assigned_user FROM grp WHERE experiment_group = 'control'),
        4
    ) AS abs_lift_orders_per_user,
    ROUND(
        100.0 * (
            (SELECT night_orders_per_assigned_user FROM grp WHERE experiment_group = 'free_delivery')
            / (SELECT night_orders_per_assigned_user FROM grp WHERE experiment_group = 'control')
            - 1.0
        ),
        2
    ) AS pct_lift
FROM grp g
ORDER BY CASE WHEN g.experiment_group = 'free_delivery' THEN 0 ELSE 1 END;
