# InvoiceFlow v0.5.0

InvoiceFlow is a FastAPI service that records paid invoices in PostgreSQL. Submit structured invoice batches directly or send a plain-text invoice for Gemini extraction and deterministic verification. Both paths return revenue in integer cents for **newly inserted invoices only**.

## System architecture

```mermaid
flowchart TD
    A["POST /invoices/process · structured JSON"] --> B["Validate batch"]
    D["POST /documents/process · labeled text"] --> G["Gemini · extract schema-constrained JSON"]
    G --> V["Validate fields, convert USD to cents, verify against source"]
    B --> F["Filter paid, positive invoices and check duplicate IDs"]
    V --> F
    F --> T["SQLAlchemy transaction"]
    T --> P["PostgreSQL 17 · insert new IDs and compare existing rows"]
    P --> S["Commit and return newly inserted revenue, or roll back on conflict"]
```

The structured route works independently of model inference. The document route uses Gemini for extraction and Python for the acceptance decision. Operators can run the API privately on a single VPS, check its database connection and correlate handled responses with request logs.

## Local setup

CI and the Docker image use Python 3.15.1 and uv 0.13.5. Install those versions and Docker with the Compose plugin. Run the following PowerShell commands from the repository root.

### 1. Install dependencies and configure the environment

```powershell
uv sync --locked
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit the local `.env` file. The template includes only the database password placeholder. Replace it before starting PostgreSQL and add the Gemini settings for the API or live evaluations. Keep credentials out of version control.

| Variable | Use |
| --- | --- |
| `POSTGRES_PASSWORD` | Required by both Compose databases, the API, Alembic, and the test suite. Choose a local password. |
| `GEMINI_API_KEY` | Required at application startup and for live evaluations. Use your own Gemini API key. |
| `GEMINI_MODEL` | Required at application startup and for live evaluations. Choose a model available to your key that supports JSON schema output. |
| `POSTGRES_DB` | Optional application and Alembic target. Defaults to `invoiceflow`. |
| `POSTGRES_HOST` | Defaults to `127.0.0.1` for host processes. Compose sets it to the service name `db` inside the API container. |
| `POSTGRES_PORT` | Optional host port for the application and Alembic. Defaults to `5433`. |

### 2. Start PostgreSQL and migrate the application database

These commands assume a fresh development database. For existing invoices, follow the [migration safety steps](#existing-databases-and-migration-safety) before upgrading.

```powershell
docker compose up -d --wait db db_test
uv run --locked alembic upgrade head
```

Compose runs PostgreSQL 17 with user `invoiceflow` and separate persistent volumes. The application database is `invoiceflow` on `127.0.0.1:5433`. The test database is `invoiceflow_test` on `127.0.0.1:5434`. Leave the application defaults in place for this step. Alembic uses the same database settings as the application.

### 3. Start the API

```powershell
uv run --locked uvicorn invoiceflow.main:app --reload --no-access-log
```

Open [interactive API docs](http://127.0.0.1:8000/docs) to try the examples below. The [OpenAPI schema](http://127.0.0.1:8000/openapi.json) is also available. Stop the server with Ctrl+C and run `docker compose stop` when finished with both databases.

## HTTP API

Send POST bodies as `application/json`. The examples assume the invoice IDs have not been stored yet.

### Health checks and request logs

| Probe | Expected response | What it checks |
| --- | --- | --- |
| `GET /health` | 200, `{"status":"ok"}` | The running API can serve a request. |
| `GET /health/ready` | 200, `{"status":"ready"}`, or 503 on a database error | The API can execute `SELECT 1` on PostgreSQL. Compose uses this probe for the API and `pg_isready` for the database. |

Neither probe checks the Alembic revision or calls Gemini. The request middleware writes one JSON event per request to stdout. Handled responses, including HTTP errors, produce `request_completed` with `status_code` and carry the same `X-Request-ID` as the event's `request_id`. An unexpected exception produces `request_failed` with `error_type` and propagates to the server.

Both events include the method, route template (or `<unmatched>`), and `duration_ms`. The custom events omit request bodies, query strings, credentials, financial values, and exception messages. Uvicorn access logging is disabled in the documented startup command and image. Server tracebacks and logs from other components have their own formats. [Request middleware](src/invoiceflow/main.py)

### `POST /invoices/process`

Submit structured invoices without calling Gemini. Each invoice requires a string ID, customer and status, plus a signed 64-bit integer `amount_cents`. The batch processor skips entries unless the status is exactly `paid` and the amount is positive.

```json
{
  "invoices": [
    {"id": "INV-001", "customer": "Acme", "amount_cents": 150025, "status": "paid"},
    {"id": "INV-002", "customer": "Acme", "amount_cents": 5000, "status": "unpaid"}
  ]
}
```

HTTP 200 includes only the paid invoice.

```json
{"customers_cents": {"Acme": 150025}, "total_revenue_cents": 150025, "processed_count": 1}
```

### `POST /documents/process`

Send one document as a nonempty string. **The document text is sent to Gemini.** Use synthetic data when trying the endpoint.

```json
{
  "text": "Invoice: INV-003\nCustomer: Alder Street Bakery\nTotal: $425.00\nPayment status: PAID"
}
```

HTTP 200 after successful extraction, verification, and insertion.

```json
{"customers_cents": {"Alder Street Bakery": 42500}, "total_revenue_cents": 42500, "processed_count": 1}
```

Resubmitting the same invoice through either route returns HTTP 200 with no additional revenue if the invoice data still matches.

```json
{"customers_cents": {}, "total_revenue_cents": 0, "processed_count": 0}
```

### Errors

| HTTP | Meaning |
| --- | --- |
| 409 | `InvoiceConflictError` when eligible invoices share an ID but disagree on stored values, within a batch or against an existing row. |
| 422 | FastAPI request validation failed, or `DocumentValidationError` identified missing, ambiguous, invalid, or ineligible document data. |
| 502 | `ExtractorResponseError` for empty output, invalid JSON, a schema violation, or an extraction that contradicts a valid source field. |
| 503 | `ExtractorUnavailableError` for provider HTTP 503 or specific transient transport failures. |

For example, a document request that encounters provider unavailability receives HTTP 503 with a safe message.

```json
{"detail": "Extraction service temporarily unavailable"}
```

## Document processing

FastAPI's [lifespan](src/invoiceflow/main.py) opens a Gemini client through `open_gemini_extractor()`, stores the extractor on `app.state`, and closes the client on shutdown. FastAPI injects the shared extractor into the document route and a request-scoped SQLAlchemy session into each processing route.

1. **Extract.** The [`InvoiceExtractor` protocol](src/invoiceflow/extractor.py) defines `extract(text: str) -> ExtractedInvoice`. The processing code can use another implementation or a test double. The [Gemini adapter](src/invoiceflow/gemini_extractor.py) requests JSON using the Pydantic schema and asks for the final USD total including taxes, explicit payment status, and `null` for missing or ambiguous values.
2. **Validate.** [`ExtractedInvoice`](src/invoiceflow/extraction_schemas.py) requires all four keys. ID, customer and amount are strings, status is `paid` or `unpaid`, and each field permits `null`. For processing, the [validator](src/invoiceflow/extraction_validator.py) requires a nonblank ID and customer, a positive amount, and paid status.
3. **Normalize money.** [`to_cents`](src/invoiceflow/money.py) accepts unsigned decimal strings with up to two fractional digits. It uses `Decimal` and checks the PostgreSQL `BIGINT` limit. For example, `"425"`, `"425.0"`, and `"425.00"` all become `42500` cents. Invalid precision is rejected without rounding.
4. **Verify against the source.** The [verifier](src/invoiceflow/source_verifier.py) requires exactly one nonempty line value for each literal label shown in the document example. It trims source values, compares ID and customer exactly, requires a dollar sign and compares totals in cents, and compares payment status case-insensitively. A missing or repeated label fails validation. A provider claim of `paid` against a clear `UNPAID` source is a mismatch.
5. **Persist.** Only a verified invoice reaches the same [batch service](src/invoiceflow/service.py) used by the structured endpoint. The database transaction starts after extraction and verification.

### Transactions, idempotency, and conflicts

The processor collapses identical eligible IDs within a batch and rejects conflicting duplicates. PostgreSQL enforces a unique invoice ID, paid status, and a positive amount. The [repository](src/invoiceflow/repository.py) uses `INSERT ... ON CONFLICT DO NOTHING ... RETURNING` to identify new rows. The service retrieves skipped IDs and checks customer, amount, and status against stored data. When two transactions insert the same ID, PostgreSQL resolves the competing inserts even across separate connections. The tests exercise both commit and rollback of the first writer. [Concurrent database tests](tests/test_concurrency.py)

An identical match contributes nothing to the summary. A conflict against stored data rolls back the transaction, including any new rows from that batch. Repeating a text document still invokes extraction, even when persistence ultimately skips the invoice.

### Timeouts, retries, and exception translation

The Gemini SDK has a **15,000 ms HTTP timeout** and **up to three attempts total**. The configured retryable HTTP status is 503. The SDK also handles eligible transient transport failures. Exponential backoff uses a 1-second initial delay, base 2, 4-second maximum delay, and 0.5-second jitter setting. Retries can make total request time exceed 15 seconds. InvoiceFlow adds no separate retry loop.

When the SDK surfaces HTTP 503, `httpx2.ConnectTimeout`, `httpx2.ReadTimeout`, or `httpx2.ConnectError`, the adapter raises `ExtractorUnavailableError`. Provider output parsing and monetary conversion translate expected errors at their respective call sites. Chaining preserves the original cause internally. The document endpoint returns fixed error messages and lets unexpected exceptions propagate.

## Local tests and GitHub Actions

Migrate the **test database separately** before running the suite. In a fresh PowerShell session with the default application settings, temporarily override the Alembic target.

```powershell
$env:POSTGRES_DB = "invoiceflow_test"
$env:POSTGRES_HOST = "127.0.0.1"
$env:POSTGRES_PORT = "5434"
try {
    uv run --locked alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw "Test database migration failed" }
    uv run --locked python -m pytest -q
} finally {
    Remove-Item Env:POSTGRES_DB, Env:POSTGRES_HOST, Env:POSTGRES_PORT
}
```

The [fixtures](tests/conftest.py) check the test database name and create a separate schema for each database test, copying the migrated invoice table and constraints. Tests use fake extractors or a mocked Gemini client and make no external LLM calls. Mocked responses exercise application error handling without verifying SDK retry timing or live provider behavior.

On pushes to `main` and pull requests targeting `main`, GitHub Actions runs the full pytest suite on Ubuntu 24.04. The job starts a disposable PostgreSQL 17 service on port 5434, waits for health, runs `uv sync --locked`, migrates `invoiceflow_test` to head, then runs pytest. A migration or test failure fails the job. CI uses read-only repository permissions, a 15-minute timeout, and test-only database credentials. [CI workflow](.github/workflows/ci.yml)

## Live LLM evaluations

With `GEMINI_API_KEY` and `GEMINI_MODEL` configured, run the following from the repository root.

```powershell
uv run --locked python -m evals.runner
```

This sends the [synthetic dataset](evals/dataset.json) to Gemini and may consume API quota or incur charges. The [runner](evals/runner.py) evaluates extraction directly without writing invoices. It prints JSON with per-case `results` and an aggregate `summary`.

- The [evaluator](evals/evaluator.py) compares amounts in cents and the other three fields by equality. An exact match requires all four fields to match.
- Field accuracy, exact match rate, and mean and median latency use completed cases only. These metrics are `null` if none complete.
- Availability is completed cases divided by all cases. End-to-end extraction success is exact matches divided by all cases. The runner records unavailable cases and continues. Other exceptions propagate.

## Deploy on an Ubuntu VPS

Use a checkout of this release, Docker Engine with the Compose plugin, and an SSH account with permission to run Docker. Run the following Bash commands from the repository root on the VPS. Use the standalone production file for every command. It builds the API from the repository's lowercase `dockerfile` and starts only `api` and `db`. [Production Compose file](compose.prod.yaml)

Supply nonempty `POSTGRES_PASSWORD`, `GEMINI_API_KEY`, and `GEMINI_MODEL` through the deployment environment or an owner-readable `.env` (mode `600`). Choose the database password before the volume is first initialized. The API and database share the optional `POSTGRES_DB` setting, which defaults to `invoiceflow`. Use quiet configuration validation to avoid printing expanded secrets.

```bash
prod() { docker compose -f compose.prod.yaml "$@"; }
prod config --quiet && prod build api && prod up -d --wait db
```

Keep this shell open for the commands below. The API connects to `db:5432` on the Compose network. PostgreSQL has no published host port. The API binds to `127.0.0.1:18000` on the VPS and waits for a healthy database. Both services use `restart: unless-stopped`.

### Existing databases and migration safety

**For an existing database, complete these steps before running the migration command below.** On a first deployment with an empty volume, proceed directly to “Apply migrations and start the API.”

1. Stop the API with `prod stop api`. Stop **all other writers** to the same database, including old API instances, jobs, imports, and direct SQL clients. Let in-flight writes finish. Keep writers stopped through backup, migration, and data checks. The monetary migration checks rows, updates them, and then renames a column. Concurrent inserts can miss the update or bypass the downgrade precision check.
2. Confirm the database name and run `prod run --rm --no-deps api alembic current`. If the upgrade crosses `1270a016d069`, reconcile representative legacy `amount` values against their source records. This revision assumes **whole USD units**. It rejects values that would overflow a signed `BIGINT`, multiplies by 100, and renames the column to `amount_cents`. An existing value of `42` becomes `4200` cents. If the old column already contains cents or mixed units, stop and reconcile the data. Downgrade divides by 100 only if every value is exactly divisible. The similarly named successor `579c15d130f1` performs no data operations in either direction. [Conversion revision](alembic/versions/1270a016d069_convert_invoice_amounts_to_cents.py) · [Successor revision](alembic/versions/579c15d130f1_convert_invoice_amounts_to_cents.py)
3. Take a restricted backup outside the checkout and copy it to protected off-host storage. The example below creates a new private directory for each dump. Check the exit status and rehearse a restore with `pg_restore --exit-on-error` into a separate empty database. Compare row counts and monetary totals with the source before proceeding. [PostgreSQL backup formats](https://www.postgresql.org/docs/17/app-pgdump.html)

```bash
umask 077
backup_dir=$(mktemp -d "$HOME/invoiceflow-backup.XXXXXXXX") &&
  prod exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$backup_dir/invoiceflow.dump"
```

### Apply migrations and start the API

Migrations run explicitly in a one-off API container. Run them once per deployment and confirm that `current` reports the release head (`579c15d130f1`).

```bash
prod run --rm --no-deps api alembic upgrade head &&
  prod run --rm --no-deps api alembic current
```

For a monetary conversion, compare the row count and the sum of `amount_cents` with the pre-migration count and 100 times the old `amount` sum. If migration or reconciliation fails, keep writers stopped and investigate using the verified backup. Once the checks pass, start the API and resume other writers that use the new schema.

```bash
prod up -d --wait api && prod ps
```

PostgreSQL stores its data in the project's `postgres_prod_data` named volume at `/var/lib/postgresql/data`. Container recreation and ordinary `prod down` preserve it. `prod down -v` removes the volume and its data.

### Private Swagger access

On your **workstation**, replace `YOUR_SSH_TARGET` with your SSH configuration alias or login destination. Keep the tunnel open while using Swagger. [OpenSSH local forwarding](https://man.openbsd.org/ssh.1#L)

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18080:127.0.0.1:18000 YOUR_SSH_TARGET
```

Open [Swagger UI](http://127.0.0.1:18080/docs) or the [OpenAPI schema](http://127.0.0.1:18080/openapi.json) on your workstation. Closing SSH closes the forward.

### Production smoke test

On the VPS, run these read-only checks after deployment. Through the SSH tunnel, use workstation port `18080` for the same HTTP requests.

```bash
base=http://127.0.0.1:18000
curl -fsS -i "$base/health"
curl -fsS -i "$base/health/ready"
curl -fsS "$base/openapi.json" > /dev/null
prod logs --since 5m --no-log-prefix api
```

Expect HTTP 200 and the health bodies documented above. Match a response's `X-Request-ID` to a JSON `request_completed` event with the same path and status. Use the readiness check together with the revision check above.

**Optional write check for a demo database.** This creates one persistent synthetic invoice without calling Gemini. Run both submissions with the same payload. The first should report `processed_count: 1` and `total_revenue_cents: 125`. The second should report zero for both.

```bash
smoke_id="SMOKE-$(cat /proc/sys/kernel/random/uuid)"
payload=$(printf '{"invoices":[{"id":"%s","customer":"Demo","amount_cents":125,"status":"paid"}]}' "$smoke_id")
for attempt in 1 2; do
  curl -fsS -i -H 'Content-Type: application/json' --data "$payload" "$base/invoices/process"
  echo
done
```

Submitting the same ID with `amount_cents` changed to `126` should return HTTP 409 and preserve the first row. To exercise live extraction separately, submit the synthetic document example through Swagger on a demo database. That check sends text to Gemini and uses provider quota.

## Known limitations and security boundaries

- The document endpoint expects controlled, labeled plain text. It has no PDF parser, image upload, or OCR pipeline.
- Source verification checks consistency with the submitted text. It cannot authenticate an invoice, establish who issued it, or prove payment occurred.
- The dataset is small and synthetic. Real layouts, ambiguous wording, and model changes can produce different results.
- Live extraction depends on provider availability, network conditions, and quota. Bounded retries can still end in a failed request.
- Invoice IDs are unique across the database. The API has no application authentication, per-tenant authorization, or rate limiting. Keep access restricted to trusted users on the host or via SSH. Anyone who can reach the API can submit invoices and trigger provider calls.
- The API sends the complete document text to Gemini. Use only data approved for that provider. Structured batches stay on the local processing path. Database rows, backups, environment files, and server diagnostics require their own access controls.
- The production configuration runs one PostgreSQL instance on one host. Operators manage off-host backups, restore testing, and availability.
