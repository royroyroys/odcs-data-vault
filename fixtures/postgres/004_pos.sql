-- The same in-store snapshot as the zero-Docker fallback, independent of online checkout.
CREATE TABLE retail.pos_orders (
    order_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    channel TEXT NOT NULL,
    financial_status TEXT NOT NULL,
    is_cancelled BOOLEAN NOT NULL,
    gross_order_total_aud NUMERIC(12, 2) NOT NULL,
    shipping_aud NUMERIC(12, 2) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    customer_segment TEXT NOT NULL,
    register_extension TEXT
);

CREATE TABLE retail.pos_order_lines (
    order_line_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES retail.pos_orders(order_id),
    sku TEXT NOT NULL,
    dc_code TEXT NOT NULL,
    net_quantity INTEGER NOT NULL,
    gross_line_total_aud NUMERIC(12, 2) NOT NULL,
    discount_amount_aud NUMERIC(12, 2) NOT NULL,
    refund_amount_aud NUMERIC(12, 2) NOT NULL,
    net_merchandise_sales_ex_gst NUMERIC(12, 2) NOT NULL,
    is_gift_card BOOLEAN NOT NULL,
    product_name TEXT NOT NULL
);

INSERT INTO retail.pos_orders VALUES
    (5001, 1001, 'pos', 'paid', false, 55, 0, '2026-06-02T02:15:00Z', 'member', 'self-service'),
    (5003, 1002, 'pos', 'partially_refunded', false, 110, 0, '2026-06-02T03:15:00Z', 'member', 'self-service'),
    (5006, 1001, 'pos', 'refunded', false, 55, 0, '2026-06-02T06:15:00Z', 'member', 'self-service');

INSERT INTO retail.pos_order_lines VALUES
    (104, 5001, '104829', 'DC_SYD', 1, 55, 0, 0, 50, false, 'Merino knit'),
    (105, 5003, '207001', 'DC_MEL', 1, 110, 0, 55, 50, false, 'Canvas tote'),
    (108, 5006, '104829', 'DC_SYD', 0, 55, 0, 55, 0, false, 'Merino knit');
