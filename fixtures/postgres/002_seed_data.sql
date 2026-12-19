INSERT INTO retail.customers (customer_id, email, updated_at)
VALUES
    (1001, 'alex@example.test', NOW()),
    (1002, 'sam@example.test', NOW()),
    (1003, 'taylor@example.test', NOW());

INSERT INTO retail.orders (order_id, customer_id, order_status, order_total, updated_at)
VALUES
    (5001, 1001, 'processing', 125.50, NOW()),
    (5002, 1001, 'shipped', 80.00, NOW()),
    (5003, 1002, 'pending', 42.75, NOW()),
    (5004, 1003, 'cancelled', 19.99, NOW()),
    (5005, 1003, 'shipped', 240.00, NOW());
