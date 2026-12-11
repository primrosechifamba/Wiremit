# Wiremit Transfers API

This is a small service for sending USD to a saved recipient. It checks that the recipient belongs to the customer, calculates the fee, and saves the transfer as `PENDING`. A customer can view their transfer history, and a pending transfer can be cancelled.

My focus was the backend, especially getting the money calculations right and keeping the API and database in agreement. The service uses Python, Flask, and PostgreSQL.

## Run it locally

You’ll need Docker with the Compose plugin. From the repository root, copy `.env.example` to `.env`:

```powershell
# Windows PowerShell
Copy-Item .env.example .env
```

```sh
# Bash on macOS or Linux
cp .env.example .env
```

Then start the service:

```sh
docker compose up --build --wait
```

On the first run, PostgreSQL loads `schema.sql` and `seed.sql` automatically. You’ll have three fictional customers, four saved recipients, and ten transfers to explore.

Open [http://localhost:3000/health](http://localhost:3000/health). If the API can reach the database, you’ll see `{"status":"ok"}`.

To stop the service, run `docker compose down`. Your data will be there the next time you start it. To reset the demo, run `docker compose down -v` and then start it again. The `-v` flag deletes the local database volume and its contents.

## Try a transfer

Customer `1` owns recipients `1` and `2`. The PowerShell example below sends USD 100.50 to recipient `1`, looks up the newly created transfer, and then cancels it.

```powershell
$api = 'http://localhost:3000'
$body = '{"customerId":1,"recipientId":1,"amount":100.50}'

$transfer = Invoke-RestMethod -Uri "$api/transfers" -Method Post -ContentType 'application/json' -Body $body
$transfer

Invoke-RestMethod -Uri "$api/transfers/$($transfer.id)"
Invoke-RestMethod -Uri "$api/transfers/$($transfer.id)/cancel" -Method Patch
```

The creation request returns HTTP `201`. You should see a fee of `3.02`, a total of `103.52`, and a status of `PENDING`. After cancellation, the status is `CANCELLED`. Sending the same cancellation again returns `409`.

To see how validation works, change the amount to `9.99` and repeat the POST request. The API returns `400` with a message explaining the allowed range.

If you use Bash, `./scripts/demo.sh` runs the health check, creates a transfer, tries an invalid amount, cancels the new transfer, and runs all three SQL reports. The script uses `curl` and Python 3.

### API routes

| Method and path | What it does |
| --- | --- |
| `GET /health` | Checks database connectivity and returns `503` if the database is unavailable. |
| `POST /transfers` | Creates a pending transfer from `customerId`, `recipientId`, and `amount`. Invalid input returns `400`. |
| `GET /transfers/{id}` | Fetches a transfer. An unknown ID returns `404`. |
| `PATCH /transfers/{id}/cancel` | Cancels a pending transfer. A transfer in any other status returns `409`. |
| `GET /customers/{id}/transfers` | Lists a customer’s transfers, newest first. Add `?status=PAID` to filter by status. |

## Run the tests and SQL reports

This command works in PowerShell and Bash:

```sh
docker compose run --build --rm tests
```

The automated suite checks the fee examples, rounding, invalid requests, database availability, and the transfer lifecycle. It also checks that two simultaneous cancellation requests produce one success and one conflict. The integration tests use a temporary PostgreSQL schema, so they leave the demo records untouched. GitHub Actions runs the suite on every push and pull request.

To run the reports in `queries.sql`, use the command for your shell:

```powershell
# Windows PowerShell
Get-Content -Raw queries.sql | docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U wiremit -d wiremit
```

```sh
# Bash
docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U wiremit -d wiremit < queries.sql
```

The reports show pending transfers older than one hour, this month’s transfer amounts and fees by customer, and customers who have never created a transfer. I used the UTC calendar month and included all statuses in the monthly totals.

## A few design decisions

- **Money.** The API accepts amounts from USD 10.00 to USD 1,000.00, inclusive, in whole cents. It charges 3% with a USD 2.00 minimum and rounds half up to the nearest cent. Python uses `Decimal` for the calculation, PostgreSQL stores the values as `numeric`, and the API returns money as strings with two decimal places.
- **Recipient ownership.** The API checks ownership to give callers a clear error. The database also enforces ownership with a composite foreign key, so a direct database write has to follow the same rule.
- **Cancellation.** The database updates a transfer only while its status is `PENDING`. That condition is part of the update itself, so two requests cannot both cancel the same transfer successfully.

## What I’d do next

I’d add idempotency keys to the create endpoint. If a client times out after the server saves a transfer, the client could retry with the same key and get the original transfer back. Before handling real customer data or payments, I’d also add authentication and restrict each customer’s access to their own records.
