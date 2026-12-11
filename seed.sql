-- Run once against an empty schema. All names are fictional.
BEGIN;
INSERT INTO customers (name) VALUES ('Avery Demo'), ('Blair Demo'), ('Casey Demo');
INSERT INTO recipients (customer_id, name)
VALUES (1, 'Drew Demo'), (1, 'Ellis Demo'), (2, 'Finley Demo'), (3, 'Gray Demo');

WITH samples (customer_id, recipient_id, amount, status, created_at) AS (
    VALUES
        (1, 1, 10.00, 'PENDING', now() - interval '2 hours'),
        (1, 2, 50.00, 'PENDING', now() - interval '15 minutes'),
        (1, 1, 66.67, 'PAID', date_trunc('month', now(), 'UTC')),
        (1, 2, 100.00, 'FAILED', now() - interval '3 days'),
        (1, 2, 125.50, 'CANCELLED', now() - interval '5 days'),
        (2, 3, 1000.00, 'PAID', date_trunc('month', now(), 'UTC')),
        (2, 3, 80.50, 'PAID', now() - interval '8 days'),
        (2, 3, 90.00, 'FAILED', now() - interval '15 days'),
        (2, 3, 250.00, 'PENDING', now() - interval '4 hours'),
        (2, 3, 75.00, 'CANCELLED', now() - interval '40 days')
), priced AS (
    SELECT *, greatest(2.00, round(amount * 0.03, 2)) AS fee FROM samples
)
INSERT INTO transfers (customer_id, recipient_id, amount, fee, total, status, created_at)
SELECT customer_id, recipient_id, amount, fee, amount + fee, status, created_at
FROM priced;
COMMIT;
