#!/bin/sh
set -eu

base_url=${BASE_URL:-http://localhost:3000}

echo 'Health'
curl -fsS "$base_url/health"
echo

echo 'Create a USD 100.50 transfer'
transfer=$(curl -fsS -X POST "$base_url/transfers" \
    -H 'Content-Type: application/json' \
    -d '{"customerId":1,"recipientId":1,"amount":100.50}')
printf '%s\n' "$transfer"
transfer_id=$(printf '%s' "$transfer" | python3 -c 'import json, sys; print(json.load(sys.stdin)["id"])')

echo 'Reject USD 9.99 (expect HTTP 400)'
response=$(curl -sS -w '\n%{http_code}' -X POST "$base_url/transfers" \
    -H 'Content-Type: application/json' \
    -d '{"customerId":1,"recipientId":1,"amount":9.99}')
printf '%s\n' "$response"
test "$(printf '%s\n' "$response" | tail -n 1)" = 400

echo 'Cancel the new transfer'
curl -fsS -X PATCH "$base_url/transfers/$transfer_id/cancel"
echo

echo 'Run reports A, B and C'
docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U wiremit -d wiremit < queries.sql
