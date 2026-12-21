{{ config(enabled=not var('curated', false)) }}

-- Resolve current assignments before joining append-only Links and Satellites.
with orders as (
    select order_hk, customer_hk, customer_id, channel, financial_status, is_cancelled
    from {{ ref('int_orders') }}
    qualify row_number() over (partition by order_hk order by _load_id desc) = 1
),
lines as (
    select order_line_product_hk, order_line_id, order_id, sku, dc_code, net_quantity,
           net_merchandise_sales_ex_gst, is_gift_card
    from {{ ref('int_order_lines') }}
    qualify row_number() over (partition by _record_source, order_line_id order by _load_id desc) = 1
),
costs as (
    select sku, dc_code, landed_unit_cogs_aud
    from {{ ref('int_costs') }}
    qualify row_number() over (
        partition by product_hk, dc_code order by snapshot_timestamp desc, _load_id desc
    ) = 1
),
cohorts as (
    select r.customer_hk, r.loyalty_tier
    from {{ ref('int_customer_references') }} as r
    join {{ ref('lnk_customer_same_as') }} as identity_link
        on identity_link.golden_customer_hk = r.golden_customer_hk
        and identity_link.customer_hk = r.customer_hk
    where r.version_rank = 1
),
margin as (
    select
        l.order_line_id, l.order_id, o.order_hk, o.customer_id,
        l.sku, l.dc_code, l.net_quantity, o.channel,
        coalesce(c.loyalty_tier, 'Unmatched') as loyalty_tier,
        l.net_merchandise_sales_ex_gst, s.landed_unit_cogs_aud,
        l.net_merchandise_sales_ex_gst - l.net_quantity * s.landed_unit_cogs_aud as gross_margin_aud
    from lines as l
    join {{ ref('lnk_order_line_product') }} as p on p.order_line_product_hk = l.order_line_product_hk
    join orders as o on o.order_hk = p.order_hk
    join {{ ref('lnk_order_customer') }} as a
        on a.order_hk = o.order_hk and a.customer_hk = o.customer_hk
    left join cohorts as c on c.customer_hk = o.customer_hk
    -- Preserve unmatched merchandise with NULL costs so the consumer gate can reject it.
    left join costs as s on s.sku = trim(l.sku) and s.dc_code = l.dc_code
    where not l.is_gift_card and not o.is_cancelled
        and o.financial_status in ('paid', 'partially_refunded')
)
-- Retain the original measure only as a compatibility alias.
select margin.*, gross_margin_aud as net_margin_aud from margin
