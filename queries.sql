-- A. PENDING transfers older than one hour.
SELECT t.id, c.name AS customer_name, r.name AS recipient_name, t.amount, t.created_at
FROM transfers AS t
JOIN customers AS c ON c.id = t.customer_id
JOIN recipients AS r ON r.id = t.recipient_id
WHERE t.status = 'PENDING' AND t.created_at < now() - interval '1 hour'
ORDER BY t.created_at, t.id;

-- B. This UTC calendar month, all statuses, including customers with zero totals.
WITH month AS (
    SELECT date_trunc('month', now() AT TIME ZONE 'UTC') AS start_utc
)
SELECT c.id, c.name,
       coalesce(sum(t.amount), 0.00) AS total_amount,
       coalesce(sum(t.fee), 0.00) AS total_fees
FROM customers AS c
CROSS JOIN month
LEFT JOIN transfers AS t ON t.customer_id = c.id
    AND t.created_at >= (month.start_utc AT TIME ZONE 'UTC')
    AND t.created_at < ((month.start_utc + interval '1 month') AT TIME ZONE 'UTC')
GROUP BY c.id, c.name
ORDER BY total_amount DESC, c.id;

-- C. Customers who have never created a transfer.
SELECT c.id, c.name
FROM customers AS c
WHERE NOT EXISTS (SELECT 1 FROM transfers AS t WHERE t.customer_id = c.id)
ORDER BY c.id;
