# InvoiceFlow v0.4.0

InvoiceFlow is a FastAPI service that records paid invoices in PostgreSQL. Submit structured invoice batches directly or send a plain-text invoice for Gemini extraction and deterministic verification. Both paths return revenue in integer cents for **newly inserted invoices only**.

## Observed results

| Check | Observation |
| --- | --- |
| Automated test suite | 236 tests passed |
| One successful synthetic Gemini evaluation | 8/8 exact document matches and 32/32 matching fields |
| Mean extraction latency in that run | 2.34 seconds per document |
| Manual HTTP and database checks | Processing succeeded, repeated submissions added no revenue, conflicts were rejected, and the stored data was verified in PostgreSQL |

The evaluation measured extraction on eight synthetic documents. It included missing fields and an unpaid invoice, so a correct extraction could still be ineligible for persistence. The latency covers extraction only. These observations do not establish general accuracy, an availability guarantee, or production readiness.

## Local setup

Use [uv](https://docs.astral.sh/uv/), Python 3.15 or newer, and Docker with Compose. Run the following PowerShell commands from the repository root.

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
| `POSTGRES_PORT` | Optional host port for the application and Alembic. Defaults to `5433`. |

### 2. Start PostgreSQL and migrate the application database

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

### `GET /health`

Returns HTTP 200 while the app is running. This endpoint does not probe PostgreSQL or Gemini.

```json
{"status": "ok"}
```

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

## Architecture and document processing

FastAPI's [lifespan](src/invoiceflow/main.py) opens a Gemini client through `open_gemini_extractor()`, stores the extractor on `app.state`, and closes the client on shutdown. FastAPI injects the shared extractor into the document route and a request-scoped SQLAlchemy session into each processing route.

1. **Extract.** The [`InvoiceExtractor` protocol](src/invoiceflow/extractor.py) defines `extract(text: str) -> ExtractedInvoice`. The processing code can use another implementation or a test double. The [Gemini adapter](src/invoiceflow/gemini_extractor.py) requests JSON using the Pydantic schema and asks for the final USD total including taxes, explicit payment status, and `null` for missing or ambiguous values.
2. **Validate.** [`ExtractedInvoice`](src/invoiceflow/extraction_schemas.py) requires all four keys. ID, customer and amount are strings, status is `paid` or `unpaid`, and each field permits `null`. For processing, the [validator](src/invoiceflow/extraction_validator.py) requires a nonblank ID and customer, a positive amount, and paid status.
3. **Normalize money.** [`to_cents`](src/invoiceflow/money.py) accepts unsigned decimal strings with up to two fractional digits. It uses `Decimal` and checks the PostgreSQL `BIGINT` limit. For example, `"425"`, `"425.0"`, and `"425.00"` all become `42500` cents. Invalid precision is rejected without rounding.
4. **Verify against the source.** The [verifier](src/invoiceflow/source_verifier.py) requires exactly one nonempty line value for each literal label shown in the document example. It trims source values, compares ID and customer exactly, requires a dollar sign and compares totals in cents, and compares payment status case-insensitively. A missing or repeated label fails validation. A provider claim of `paid` against a clear `UNPAID` source is a mismatch.
5. **Persist.** Only a verified invoice reaches the same [batch service](src/invoiceflow/service.py) used by the structured endpoint. The database transaction starts after extraction and verification.

### Transactions, idempotency, and conflicts

The processor collapses identical eligible IDs within a batch and rejects conflicting duplicates. PostgreSQL enforces a unique invoice ID, paid status, and a positive amount. The [repository](src/invoiceflow/repository.py) uses `INSERT ... ON CONFLICT DO NOTHING ... RETURNING` to identify new rows. The service retrieves skipped IDs and checks customer, amount, and status against stored data.

An identical match contributes nothing to the summary. A conflict against stored data rolls back the transaction, including any new rows from that batch. Repeating a text document still invokes extraction, even when persistence ultimately skips the invoice.

### Timeouts, retries, and exception translation

The Gemini SDK has a **15,000 ms HTTP timeout** and **up to three attempts total**. The configured retryable HTTP status is 503. The SDK also handles eligible transient transport failures. Exponential backoff uses a 1-second initial delay, base 2, 4-second maximum delay, and 0.5-second jitter setting. Retries can make total request time exceed 15 seconds. InvoiceFlow adds no separate retry loop.

When the SDK surfaces HTTP 503, `httpx2.ConnectTimeout`, `httpx2.ReadTimeout`, or `httpx2.ConnectError`, the adapter raises `ExtractorUnavailableError`. Provider output parsing and monetary conversion translate expected errors at their respective call sites. Chaining preserves the original cause internally. The document endpoint returns fixed error messages and lets unexpected exceptions propagate.

## Tests

Migrate the **test database separately** before running the suite. In a fresh PowerShell session with the default application settings, temporarily override the Alembic target.

```powershell
$env:POSTGRES_DB = "invoiceflow_test"
$env:POSTGRES_PORT = "5434"
try {
    uv run --locked alembic upgrade head
} finally {
    Remove-Item Env:POSTGRES_DB, Env:POSTGRES_PORT
}
uv run --locked python -m pytest -q
```

The [fixtures](tests/conftest.py) check the test database name and create a separate schema for each database test, copying the migrated invoice table and constraints. Tests use fake extractors or a mocked Gemini client and make no external LLM calls. Mocked responses exercise application error handling without verifying SDK retry timing or live provider behavior.

## Live LLM evaluations

With `GEMINI_API_KEY` and `GEMINI_MODEL` configured, run the following from the repository root.

```powershell
uv run --locked python -m evals.runner
```

This sends the [synthetic dataset](evals/dataset.json) to Gemini and may consume API quota or incur charges. The [runner](evals/runner.py) evaluates extraction directly without writing invoices. It prints JSON with per-case `results` and an aggregate `summary`.

- The [evaluator](evals/evaluator.py) compares amounts in cents and the other three fields by equality. An exact match requires all four fields to match.
- Field accuracy, exact match rate, and mean and median latency use completed cases only. These metrics are `null` if none complete.
- Availability is completed cases divided by all cases. End-to-end extraction success is exact matches divided by all cases. The runner records unavailable cases and continues. Other exceptions propagate.

## Current limitations

- The document endpoint expects controlled, labeled plain text. It has no PDF parser, image upload, or OCR pipeline.
- Source verification checks consistency with the submitted text. It cannot authenticate an invoice, establish who issued it, or prove payment occurred.
- The dataset is small and synthetic. Real layouts, ambiguous wording, and model changes can produce different results.
- Live extraction depends on provider availability, network conditions, and quota. Bounded retries can still end in a failed request.
