# Tomato AI Platform

An enterprise-oriented LLM gateway and control plane that provides a single OpenAI-compatible interface for model access, routing, resilience, governance, cost controls, prompt management, evaluation, and observability.

> **Project status:** Core capabilities are implemented and locally tested. The 50-user load test documented below used the mock provider. The separate 50-concurrent-stream and sub-50-ms gateway-overhead targets have not been verified.

## Overview

Tomato AI Platform addresses the challenge of multiple teams integrating directly with different LLM providers. Applications can send requests through a centralized gateway with a consistent API while the platform handles provider selection, team controls, caching, guardrails, and tracing.

### Key capabilities

- OpenAI-compatible chat-completions gateway.
- Gemini and Groq provider adapters.
- Team API keys, RPM limits, and budget controls.
- Policy-based routing (`cheapest`, `fastest`, `quality`).
- Retry, timeout, fallback, and circuit-breaker handling.
- Semantic response caching using embeddings and Qdrant, with team isolation and TTL.
- PII redaction and blocked-topic checks.
- JSON Schema validation with a repair retry path.
- Prompt registry, versioning, rendering, and promotion.
- Evaluation runner for prompt/model comparisons.
- Asynchronous trace pipeline using Redis Streams and PostgreSQL.
- Admin metrics API and React dashboard.
- Refund-resolution demonstration agent using mock order data.

## Architecture

```mermaid
flowchart TB
    Client[Application / Team] --> Gateway[FastAPI LLM Gateway]
    Admin[Admin Dashboard] --> Metrics[Admin Metrics API]
    Gateway --> Auth[Team Authentication]
    Auth --> Limits[Rate Limits and Budgets]
    Limits --> Guardrails[PII Redaction and Guardrails]
    Guardrails --> Cache[Semantic Cache - Qdrant]
    Cache --> Router[Routing and Resilience]
    Router --> Gemini[Gemini Provider]
    Router --> Groq[Groq Provider]
    Gateway --> Redis[Redis Trace Stream]
    Redis --> Worker[Async Trace Worker]
    Worker --> DB[(PostgreSQL Trace Store)]
    Metrics --> DB
    Prompt[Prompt Registry] --> DB
    Eval[Evaluation Runner] --> Gateway
    Agent[Refund Resolution Agent] --> Gateway
```

### Components

| Component | Responsibility |
|---|---|
| Gateway | OpenAI-compatible API and request orchestration |
| Provider adapters | Connect to configured LLM providers |
| Routing and resilience | Provider selection, retries, fallback, circuit breaker |
| Redis | Rate-limit coordination and asynchronous trace stream |
| Qdrant | Vector storage for semantic cache entries |
| PostgreSQL | Teams, keys, budgets, prompts, versions, and traces |
| Trace worker | Consumes trace events and persists them asynchronously |
| Evaluation runner | Runs prompt/model comparisons against evaluation cases |
| Admin dashboard | Displays request, latency, provider, team, and cost metrics |
| Refund agent | Demonstrates a business workflow using the gateway |

## Technology stack

| Area | Technologies |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic |
| Database | PostgreSQL, SQLAlchemy, asyncpg |
| Cache / queue | Redis |
| Vector database | Qdrant |
| Embeddings | FastEmbed |
| LLM providers | Gemini, Groq |
| Frontend | React, TypeScript, Vite |
| Charts | Recharts |
| Testing | Pytest, HTTPX |
| Load testing | Locust |
| Infrastructure | Docker Compose |

## Repository layout

```text
Tomato-AI-Platform/
├── services/
│   ├── gateway/
│   │   └── app/
│   │       ├── api/
│   │       ├── cache/
│   │       ├── core/
│   │       ├── middleware/
│   │       ├── models/
│   │       ├── providers/
│   │       └── routing/
│   ├── trace_worker/
│   ├── eval_runner/
│   └── refund_agent/
├── frontend/
│   └── admin-dashboard/
├── shared/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── chaos/
│   ├── guardrails/
│   └── load/
├── infra/
├── docs/
├── docker-compose.yml
├── pytest.ini
└── README.md
```

## Prerequisites

- Python 3.12
- Node.js and npm
- Docker Desktop with Docker Compose
- Gemini and/or Groq API credentials for real-provider requests

## Configuration

Create a local `.env` file in the repository root. Do not commit it.

Example template (replace placeholders locally):

```dotenv
APP_ENV=development

DATABASE_URL=postgresql+asyncpg://tomato:tomato_dev@localhost:5432/tomato
REDIS_URL=redis://localhost:6379/0
QDRANT_URL=http://localhost:6333

GEMINI_API_KEY=replace_with_your_key
GEMINI_MODEL=gemini-3.5-flash-lite

GROQ_API_KEY=replace_with_your_key
GROQ_MODEL=qwen/qwen3.8-27b

ADMIN_API_KEY=replace_with_a_long_random_local_secret

# Enable only for controlled local testing.
MOCK_PROVIDER_ENABLED=true
MOCK_PROVIDER_DELAY_MS=100
MOCK_PROVIDER_ERROR_STATUS=0
```

The application may define additional settings, including provider pricing values. Check `services/gateway/app/core/config.py` for the exact settings used by your checkout. Never commit real API keys, database passwords, or admin credentials.

## Run locally

### 1. Start infrastructure

From the repository root:

```powershell
docker compose up -d
docker compose ps
```

Expected local service addresses:

| Service | Address |
|---|---|
| PostgreSQL | `localhost:5432` |
| Redis | `localhost:6379` |
| Qdrant | `http://localhost:6333` |

### 2. Create and activate a Python environment

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

Install dependencies using the dependency file in your checkout. If it uses `requirements.txt`:

```powershell
pip install -r requirements.txt
```

### 3. Start the gateway

From the repository root:

```powershell
uvicorn services.gateway.app.main:app --reload --host 127.0.0.1 --port 8000
```

API documentation:

- Swagger UI: `http://127.0.0.1:8000/docs`
- OpenAPI schema: `http://127.0.0.1:8000/openapi.json`

### 4. Start the trace worker

In a separate terminal, activate the same virtual environment and run:

```powershell
python -m services.trace_worker.worker
```

### 5. Start the refund agent

Use the refund-agent entry point configured in your checkout. The development instance used during testing ran on port `8001`; check the module's startup instructions before launching it.

### 6. Start the frontend

```powershell
cd frontend/admin-dashboard
npm install
npm run dev
```

Open the Vite URL printed in the terminal (typically `http://localhost:5173`).

The dashboard requires the configured admin API key to retrieve protected metrics.

## API overview

Consult `/docs` for exact request and response schemas in your checkout.

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/v1/chat/completions` | OpenAI-compatible chat completion |
| `POST` | `/api/eval/team` | Create an evaluation team and issue an API key |
| `GET` | `/api/eval/providers` | List configured provider names |
| `POST` | `/api/prompts` | Create a prompt and initial version |
| `POST` | `/api/prompts/{name}/versions` | Create a prompt version |
| `GET` | `/api/prompts/{name}` | Retrieve active prompt |
| `GET` | `/api/prompts/{name}/versions` | List prompt versions |
| `POST` | `/api/prompts/{name}/versions/{version}/promote` | Promote a prompt version |
| `POST` | `/api/prompts/{name}/render` | Render a prompt with variables |
| `GET` | `/api/admin/metrics?days=7` | Retrieve admin metrics |

### Create a test team

For local evaluation, the team endpoint can issue a key:

```powershell
$body = @{
    rpm = 300
    budget_inr = 100
    routing_policy = "quality"
} | ConvertTo-Json

$response = Invoke-RestMethod `
    -Method Post `
    -Uri "http://127.0.0.1:8000/api/eval/team" `
    -ContentType "application/json" `
    -Body $body

$env:TOMATO_API_KEY = $response.api_key
```

Keep the returned key private. Do not paste it into source code or commit it.

### Send a chat request

```powershell
$headers = @{
    Authorization = "Bearer $env:TOMATO_API_KEY"
    "Content-Type" = "application/json"
}

$body = @{
    model = "auto"
    messages = @(
        @{
            role = "user"
            content = "Explain REST APIs in three points."
        }
    )
    max_tokens = 120
} | ConvertTo-Json -Depth 6

Invoke-RestMethod `
    -Method Post `
    -Uri "http://127.0.0.1:8000/v1/chat/completions" `
    -Headers $headers `
    -Body $body
```

### Retrieve admin metrics

```powershell
$headers = @{
    "X-Tomato-Admin-Key" = "<YOUR_LOCAL_ADMIN_API_KEY>"
}

Invoke-RestMethod `
    -Uri "http://127.0.0.1:8000/api/admin/metrics?days=7" `
    -Headers $headers
```

## Testing

Run the test suite from the repository root:

```powershell
pytest
```

The previously recorded baseline was **84 passed, 1 skipped**. Re-run tests on the exact commit being submitted and update this statement if the result differs.

### Mock-provider testing

The mock provider is intended for controlled local testing and load testing without consuming real provider quota. Enable it only in a local test environment using `MOCK_PROVIDER_ENABLED=true`, then send:

```json
{
  "model": "mock",
  "messages": [
    {
      "role": "user",
      "content": "Explain REST APIs in three points."
    }
  ],
  "max_tokens": 80
}
```

Mock responses are test responses, not model-generated answers. Mock usage is not billed as real provider spend.

## Load-test results

Locust was used to exercise the **non-streaming mock chat-completions path**. Recorded runs:

| Concurrent users | Requests | Failures | Average latency | p95 latency | Throughput |
|---:|---:|---:|---:|---:|---:|
| 5 | 150 | 0 (0%) | 141 ms | 170 ms | 3.02 req/s |
| 10 | 997 | 0 (0%) | 144 ms | 170 ms | 5.95 req/s |
| 50 | 6,381 | 0 (0%) | 166 ms | 330 ms | 29.35 req/s |

**Interpretation:** These results demonstrate successful non-streaming mock-request handling under the recorded Locust loads. They do not represent real-provider performance or prove the separate target of 50 concurrent streams with gateway overhead p95 below 50 ms. That streaming/overhead target remains unverified.

Real-provider integration checks were performed separately with Gemini and Groq. During larger real-provider load attempts, free-tier provider quota/rate limits caused provider errors; those results should not be conflated with the mock-provider load-test results.

## Security notes

Before production deployment:

- Use a secrets manager or secure environment injection for provider keys and admin credentials.
- Rotate development credentials and replace local defaults.
- Enforce TLS and restrict administrative endpoints.
- Review authentication and authorization on prompt-management and operational endpoints.
- Disable or strongly protect chaos and mock-provider hooks.
- Configure database, Redis, and Qdrant authentication and network access.
- Add retention, access-control, and redaction policies for traces.
- Review PII detection coverage and applicable privacy requirements.
- Add monitoring, alerting, backups, and operational recovery procedures.

This is a development/challenge implementation and should not be treated as production-hardened without further security and reliability review.

## Known limitations

- The 50-user Locust benchmark used the mock provider and non-streaming requests.
- 50 concurrent streaming requests and the sub-50-ms gateway-overhead target have not been verified.
- Evaluation keyword scoring is a proxy and does not replace robust semantic-quality evaluation.
- The refund-resolution agent uses mock order data and does not execute actual refunds.
- Provider availability and quota depend on configured provider accounts and plans.
- Dashboard views reflect the metrics currently exposed by the backend; they do not imply every possible control-plane management workflow is implemented.

## License

Add the license selected for this repository before redistributing the project. Until a license is added, assume standard copyright applies.
