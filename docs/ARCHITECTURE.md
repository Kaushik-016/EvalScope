# Design and operating notes

## Data flow
1. POST /api/datasets validates unique case IDs and bounded dataset contents. Datasets are immutable after creation.
2. POST /api/runs validates provider availability, baseline dataset/threshold and live batch cap. A process-local lock prevents overlapping evaluations.
3. A provider returns text, model ID, latency, usage and cost. Fixture mode uses stored synthetic responses. Live mode uses a server-configured endpoint, bounded response read and 30-second per-socket timeout. No user-supplied endpoint is accepted.
4. Every case produces a trace, including provider failures. The run record and all traces are committed in one SQLite transaction.
5. Aggregation derives quality, pass rate, success rate, P95 latency and priced trace coverage. Comparison uses the same dataset ID and pass threshold.
6. The frontend consumes the same REST API that external integrations use.

## Metric contract
- Exact match: casefold and word tokenization; ignores punctuation.
- Token F1: multiset overlap; 2 × shared tokens / (prediction token count + reference token count).
- Required terms: fraction of provided terms occurring as normalized token sequences; null if unspecified.
- Quality: F1 when terms unspecified, otherwise 0.7 × F1 + 0.3 × required-term coverage.
- Pass: nonempty answer, quality >= configured threshold AND every required term present if specified. Failed provider requests count as non-passing cases. Even this rule can be fooled by incorrect negation, reordered words and unrelated text.
- Context overlap: unique informative response tokens found in context / unique informative response tokens, ignoring a small set of stop words. Null when either set is empty. Descriptive only; cannot infer entailment, contradiction, hallucination or correctness.
- Pass rate: passing evaluated cases / all evaluated cases, including errors. External telemetry without evaluation is excluded. Mean lexical scores use successful scored responses only; success rate has all traces as denominator.
- P95 latency: nearest-rank over selected traces, including error durations. Fixture latency is prerecorded; live latency is elapsed wall-clock duration.
- Cost: actual provider-reported token counts multiplied by manually configured USD-per-million rates. External ingestion may report cost directly. Unknown pricing is null. Aggregate cost sums known values and reports coverage; comparison requires complete coverage on both runs.
- Regression: pass-rate change >= negative maximum allowed drop. Gate is relative, not an absolute minimum quality/SLO; two poor runs can pass. P95 and cost deltas are informational, not gate inputs.
- Token totals include only reported/estimated known usage. Fixture counts are lexical approximations, external counts self-reported, provider counts from response metadata. Never use fixture values for billing.

## API surface
| Method | Path | Purpose |
|---|---|---|
| GET | /health | Readiness check |
| GET | /docs | OpenAPI UI |
| GET | /api/config | Provider availability |
| GET/POST | /api/datasets | List/create |
| GET | /api/datasets/{id} | Cases |
| GET/POST | /api/runs | List/execute |
| GET | /api/runs/{id} | Result |
| GET | /api/compare | Compatible run delta |
| GET/POST | /api/traces | List/ingest |
| GET | /api/traces/{id} | Details |
| GET | /api/observability | Latest trace window and per-model summaries |

List APIs use limit/offset; observability defaults to the latest 1,000 traces, capped at 10,000. Error responses use 400 (incompatible/configuration), 401 (workspace authentication), 404 (missing), 422 (schema validation), 429 (run lock occupied).

## Threat model and deployment upgrade path
- Optional constant-time shared-key check on data endpoints. Static assets, OpenAPI docs and health are public; never expose sensitive data via public deployment without a reverse proxy and access controls.
- No arbitrary client-controlled outbound URL. Set trusted HTTPS provider endpoint at deployment; HTTP redirects are rejected to avoid forwarding authorization. Provider error bodies are not stored.
- UI escapes user content before insertion; CSP restricts scripts and fetches to same origin.
- Local SQLite WAL/configured single worker. For scaled workloads use PostgreSQL with migrations, queue workers with job status, idempotency keys, retry/backoff, time budgets, concurrency limits, structured metrics/logs and distributed traces.
- Add TLS, per-user auth/RBAC, redaction, retention/deletion, encryption and auditing. The project intentionally does not implement them.
- Dataset and response validation is bounded but server HTTP body limits are not implemented. Use a reverse proxy limit, rate limits and provider budget caps. Live batch is capped at 20; synchronous requests can still be long.
- Retention, backups and concurrent multi-process seeding are not implemented. Run with one worker; for backups stop the service and copy the database, or use the SQLite backup API.
- Adapter is tested against a mocked HTTP payload; verify compatibility against your chosen real model before relying on it.
- Static docs UI may need internet assets; main dashboard has no CDN dependency.
