CREATE SCHEMA IF NOT EXISTS retail;

CREATE TABLE retail.customers (
    customer_id INTEGER PRIMARY KEY,
    email TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE retail.orders (
    order_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES retail.customers(customer_id),
    order_status TEXT NOT NULL,
    order_total NUMERIC(12, 2) NOT NULL CHECK (order_total >= 0),
    updated_at TIMESTAMPTZ NOT NULL
);
