# EvalScope

**Reproducible LLM evaluation and observability for development teams.**

EvalScope is an original, production-style portfolio application: import evaluation datasets, run model or prompt experiments, inspect each response trace and enforce a configurable regression gate. Run the entire local demonstration without external credentials.

> The bundled benchmark and model outputs are synthetic fixtures. The lexical metrics measure agreement with references and terms, not factual accuracy or semantic hallucinations. Live provider integration is optional.

## Quickstart (Windows, macOS, Linux)

Requires Python 3.12. Extract the ZIP and open a terminal **inside the evalscope directory**.

```bash
python -m venv .venv
```

Activate your environment:

- Windows PowerShell: `.venv\Scripts\Activate.ps1`
- macOS/Linux: `source .venv/bin/activate`

```bash
python -m pip install -r requirements.txt
python -m uvicorn evalscope.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. The initial database is seeded with 12 synthetic support cases, two recorded fixture runs and 24 traces. Data persists in `data/evalscope.db`. For API documentation, open http://127.0.0.1:8000/docs.

### Docker alternative

```bash
docker compose up --build
```

The compose service binds only to localhost and persists its SQLite database in a named volume. Stop with `docker compose down`. Docker configuration is provided but was not executed in the build environment.

## What you can do

1. **Overview** — latest pass rate, trace count, P95 latency, known cost and model quality.
2. **Evaluation runs** — select a dataset/provider, set a prompt, define threshold and optional baseline, inspect individual run metrics.
3. **Trace explorer** — filter by run and inspect questions, context, references, outputs, metrics, errors, token counts and cost.
4. **Datasets** — inspect the built-in dataset or import an immutable JSON dataset. Custom datasets require a configured live provider.
5. **Compare runs** — compare compatible experiments and see whether the pass-rate regression gate passed.
6. **External telemetry** — submit your own model traces over the API for operational analytics.
7. **Regression CLI** — run a comparison from CI and fail the process when the candidate regresses beyond tolerance.

## Architecture

```mermaid
flowchart LR
    UI[Browser dashboard] --> API[FastAPI REST endpoints]
    CLI[Regression CLI / integration] --> API
    API --> S[Evaluation service]
    S --> P{Provider adapter}
    P --> F[Recorded fixture responses]
    P --> L[Configured live LLM]
    S --> M[Lexical scoring + regression gate]
    M --> DB[(SQLite WAL)]
    API --> DB
    T[External trace client] --> API
    DB --> API
```

| Component | Technology |
|---|---|
| Frontend | Responsive HTML, CSS, native JavaScript; no build step/CDN |
| REST API | FastAPI, Pydantic, Uvicorn |
| Evaluation | Python token F1, exact match, required-term checks, descriptive context overlap |
| Persistence | SQLite, WAL, foreign keys, transactional run writes |
| Observability | Per-case trace, token usage, latency, cost, model summaries |
| Delivery | Docker, Compose, GitHub Actions, unittest, optional Playwright smoke |

## Measured fixture demonstration

The recorded baseline and candidate are deliberately different synthetic outputs, not two trained LLMs. At a 0.65 quality threshold with required-term coverage enforced:

| Metric | Baseline fixture | Candidate fixture |
|---|---:|---:|
| Passing cases | 6/12 | 11/12 |
| Pass rate | 50.0% | 91.7% |
| Mean lexical quality | 71.1% | 97.9% |
| P95 prerecorded latency | 767 ms | 524 ms |
| Cost | Unknown | Unknown |

The regression gate passes in the forward direction (+41.7 percentage points); it fails in the reverse direction with a 5 percentage-point tolerance. These are deterministic demo results, **not actual model performance, user traffic, or a measured latency optimization**. Fixture token counts are simple word-token estimates, not billing tokens.

## Live provider (optional)

The compatible adapter sends a non-streaming JSON chat-completions request to an operator-configured endpoint. No vendor SDK is required. Set the environment variables before starting the application. Keep all keys server-side.

PowerShell example (replace placeholders with your own values):

```powershell
$env:LLM_API_KEY = "YOUR_PROVIDER_KEY"
$env:LLM_MODEL = "YOUR_MODEL_ID"
$env:LLM_ENDPOINT = "https://api.openai.com/v1/chat/completions"
$env:EVAL_API_KEY = "YOUR_LONG_RANDOM_WORKSPACE_KEY"
python -m uvicorn evalscope.main:app --host 127.0.0.1 --port 8000
```

For Bash, use `export NAME='value'`. With Docker, copy `.env.example` to `.env` and fill in the settings. The Python launcher reads process environment, **not** the .env file automatically. In the dashboard, enter your workspace key through **Set API key**, then select **compatible**. Choose a model that actually supports the request schema; providers vary. For cost estimates set both INPUT_USD_PER_MILLION and OUTPUT_USD_PER_MILLION to the rates appropriate to your model. Missing usage/rates produce unknown cost.

Live calls may incur charges and transmit your dataset context and prompts to the configured provider. Use non-sensitive data, set provider budget limits, and never commit API keys. Live Groq integration was subsequently verified using GPT-OSS 20B.

## Example integrations

```bash
curl -X POST http://127.0.0.1:8000/api/runs \
  -H "Content-Type: application/json" \
  -d '{"name":"Candidate test","provider":"fixture-candidate"}'
```

```bash
curl -X POST http://127.0.0.1:8000/api/traces \
  -H "Content-Type: application/json" \
  -d '{"model":"my-app","question":"Hello","response":"Hi","latency_ms":110,"input_tokens":4,"output_tokens":2}'
```

Include `X-API-Key: YOUR_WORKSPACE_KEY` on API requests if configured. Windows PowerShell may use `curl.exe` or Invoke-RestMethod instead.

Run a CLI quality gate against a running server (writes two runs):

```bash
python scripts/regression.py
```

## Test and verify

```bash
python -m unittest discover -s tests -v
python scripts/http_smoke.py
```

Optional browser smoke (use a fresh running local demo):

```bash
python -m pip install playwright
python -m playwright install chromium
python scripts/browser_smoke.py
```

18 backend tests and the real local HTTP/CLI smoke passed in the build environment. JavaScript syntax was checked with Node. Browser runtime was unavailable (Chromium wrapper present but binary missing), so the browser smoke is supplied but not verified. Docker daemon/CLI and external LLM credentials were unavailable. See [verification logs](docs/test-results.txt), [HTTP smoke log](docs/http-smoke.txt), and [architecture and operational limitations](docs/ARCHITECTURE.md).

## Repository layout

```text
evalscope/
├── evalscope/
│   ├── main.py           # API and composition root
│   ├── models.py         # Pydantic request schemas
│   ├── metrics.py        # lexical scorers and aggregation
│   ├── providers.py      # fixture and HTTP adapters
│   ├── service.py        # evaluation orchestration and gate
│   ├── storage.py        # SQLite persistence
│   ├── data/             # bundled synthetic dataset and fixture responses
│   └── static/           # dashboard
├── scripts/              # CLI gate and HTTP/browser smoke tests
├── tests/                # automated backend tests
├── docs/                 # design, results and interview preparation
├── .github/workflows/ci.yml
├── Dockerfile
├── compose.yaml
└── requirements.txt
```

## Before external deployment

Single-process, local-first portfolio implementation; not a hosted multi-tenant SaaS. Configure authentication, HTTPS, rate limits, request size limits, backup and retention, provider budgets, and a durable database/queue before public exposure. Prompts and responses are stored as plaintext; do not ingest confidential information. The optional workspace API key is shared, not a role-based user authentication system.

Publishing to GitHub and deploying a hosted version require the repository owner's authorization. See [GitHub and interview guide](docs/PORTFOLIO.md). No license has been chosen; the repository owner may select one before publishing.


## Live LLM Evaluation Experiment

Model: GPT-OSS 20B via Groq
Dataset: 12-case customer support benchmark
Evaluation threshold: 0.65

| Metric | Baseline Prompt | Optimized Prompt |
|---|---:|---:|
| Passing cases | 9/12 | 12/12 |
| Pass rate | 75.0% | 100.0% |
| Mean lexical quality | 78.9% | 90.7% |
| API success rate | 100% | 100% |
| Exact match | 16.7% | 25.0% |
| P95 latency | 8976 ms | 8600 ms |
| Estimated cost | $0.000473 | $0.000757 |

Prompt optimization improved the benchmark pass rate by
25 percentage points while keeping the model and scoring
threshold unchanged.

## Provider Reliability

- HTTPX-based provider integration.
- HTTP status and timeout diagnostics.
- Automatic HTTP 429 rate-limit handling.
- Bounded retries respecting Retry-After.
- End-to-end latency tracking including retry delays.
- 18 passing automated tests.

During live testing, API success rate improved from 83.3%
to 100% after implementing rate-limit retries.

These results represent a small benchmark experiment,
not general LLM accuracy or production-scale performance.
Cost values are estimates. Lexical metrics do not prove
semantic correctness.

## Application Screenshots

### Evaluation Dashboard

![Dashboard](docs/dashboard.png)

### Live LLM Evaluation

![Evaluation](docs/evaluation.png)

### Trace Explorer

![Trace Explorer](docs/traces.png)


## Application Screenshots

### Evaluation Dashboard

![Dashboard](docs/dashboard.png)

### Live LLM Evaluation

![Evaluation](docs/evaluation.png)

### Trace Explorer

![Trace Explorer](docs/traces.png)

