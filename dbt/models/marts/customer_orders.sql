{{ config(enabled=var('curated', false)) }}
-- The order Satellite identifies the current customer even after a reassignment.
with current_customer as (
    select customer_hk, email
    from {{ ref('sat_customer_details') }}
    qualify row_number() over (partition by customer_hk order by _load_id desc) = 1
),
current_order as (
    select order_hk, customer_id, order_status, order_total, updated_at
    from {{ ref('sat_order_details') }}
    qualify row_number() over (partition by order_hk order by _load_id desc) = 1
)
select
    orders.order_id,
    customers.customer_id,
    current_customer.email,
    current_order.order_status,
    current_order.order_total,
    current_order.updated_at
from {{ ref('link_customer_order') }} as links
join {{ ref('hub_order') }} as orders on orders.order_hk = links.order_hk
join {{ ref('hub_customer') }} as customers on customers.customer_hk = links.customer_hk
join current_customer on current_customer.customer_hk = links.customer_hk
join current_order on current_order.order_hk = links.order_hk
    and current_order.customer_id = customers.customer_id
