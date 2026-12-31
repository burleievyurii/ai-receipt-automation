# AI Receipt Automation

A practical MVP for AI-assisted receipt processing and expense automation.

## Overview

The system extracts structured information from receipt images, validates financial data, allows human review and stores approved expenses in PostgreSQL and Google Sheets.

## Architecture

```mermaid
flowchart TD
  A[Telegram receipt photo] --> B[n8n workflow]
  B --> C[OpenAI vision model]
  C --> D[Python / FastAPI]
  D --> E[(PostgreSQL)]
  D --> F[Telegram human review]
  F -->|Correct| D
  F -->|Approve| G[n8n synchronization]
  F -->|Reject| D
  G --> H[Google Sheets]
  G --> E
```

## Tech stack

- Python 3.12, FastAPI, Pydantic, psycopg
- PostgreSQL 17 and SQL
- n8n, REST APIs, JSON and webhooks
- OpenAI vision model for structured extraction
- Telegram Bot API and Google Sheets
- Docker Compose on Ubuntu Linux
- Git and AI-assisted development with Codex

## Key engineering decisions

- Human approval is required before an expense is finalized.
- Decimal arithmetic is used for financial validation.
- Net, VAT, gross and item totals are cross-checked.
- Missing quantity or unit price is not invented.
- Duplicate submissions are detected by Telegram file identifiers.
- Document revisions protect against outdated approval buttons.
- Synchronization uses a claim token and stable row identifiers.
- Credentials are kept outside the repository in environment variables.

## Repository structure

```text
backend/app/main.py     FastAPI endpoints
backend/app/services/  Parsing, validation and database logic
database/001_init.sql  PostgreSQL schema
compose.yml           Container configuration
Dockerfile            Backend image
requirements.txt      Python dependencies
.env.example          Configuration template
```

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /health | API availability |
| POST | /parse | Parse extracted JSON |
| POST | /validate | Validate receipt data |
| POST | /documents | Store receipt for review |
| POST | /documents/{id}/edit | Correct receipt data |
| POST | /documents/{id}/decision | Approve or reject |
| POST | /documents/{id}/sheets/claim | Claim synchronization |
| POST | /documents/{id}/sheets/complete | Complete synchronization |

## Local setup

Requirements: Docker, Docker Compose and an n8n instance.

On a fresh checkout, copy the configuration template:

```bash
cp .env.example .env
```

Replace both CHANGE_ME values with strong unique secrets.
Create the external Docker network if it does not exist:

```bash
docker network create receipt-demo-n8n
docker compose up -d --build
```

Connect your n8n container to this network, configure your own credentials and use the internal API URL http://receipt-demo-api:8001.
The document endpoints require the X-API-Key header. The database is on an internal network.

## Debugging example

A receipt was corrected, but approval initially failed with HTTP 409 because the callback request did not include the current document revision. Passing the revision from the Telegram callback resolved the conflict. Stale approvals remain blocked intentionally.

## Current status

A working receipt-processing MVP. Original-image archiving, further automated test coverage, local OCR and accounting-system integration are future improvements.

This is a personal learning and portfolio project, not a production-ready accounting product.

## Automated tests

Run in the project virtual environment:

```bash
PYTHONPATH=backend python -m pytest -q
```

Verified: 12 passing tests covering receipt validation, malformed JSON and API authentication. These tests run without writing to the database.

## n8n workflow setup

1. Import workflows/receipt-automation.json into a separate n8n instance or test project.
2. Select your own Telegram, OpenAI and Google Sheets credentials.
3. Set the allowed Telegram user ID in the trigger/filter (the demo export uses 0).
4. Configure the API key in the HTTP Request nodes using your own RECEIPT_API_KEY.
5. Create a spreadsheet with the Documents and Items tabs and configure both Google Sheets nodes.
6. Connect the n8n container to the receipt-demo-n8n Docker network.
7. Verify the workflow with synthetic receipts before publishing it.

The exported workflow is inactive and contains placeholders instead of live credentials and spreadsheet identifiers.

### Google Sheets columns

Documents: document_id, expense_id, document_type, supplier, date, document_number, net, vat, gross, currency, status.

Items: item_key, document_id, line_number, name, article_number, quantity, unit, unit_price, line_total, currency.

### Demo and credentials

Use examples/receipt.json as synthetic input for the parsing and validation API. For all five HTTP Request nodes, create and select an n8n HTTP Header Auth credential with header name X-API-Key and value equal to your own RECEIPT_API_KEY. Use a separate Telegram bot and test spreadsheet.

For database passwords, use a long URL-safe random string because the password is included in the PostgreSQL connection URL.
