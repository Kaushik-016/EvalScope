# Portfolio and interview preparation

## Suggested repository
Name: `evalscope`
Description: Local-first LLM evaluation and observability platform with reproducible benchmarks, per-response traces, regression gates and a REST API.

Topics: llm-evaluation, observability, fastapi, python, mlops, sqlite, regression-testing, docker

## Upload to GitHub (Kaushik-016)
Create a new empty repository named evalscope, then from the extracted source folder:

```bash
git init
git add .
git commit -m "Initial EvalScope platform"
git branch -M main
git remote add origin https://github.com/Kaushik-016/evalscope.git
git push -u origin main
```

Authenticate through GitHub's supported method when prompted. Never put a personal access token in repository files. Choose a license before public release if desired. If the repo already exists, do not overwrite it; inspect it first. No GitHub repo has been created/published by this build.

## Resume-ready draft (use after you review and can explain the code)
**EvalScope — LLM Evaluation & Observability Platform** | Python, FastAPI, SQLite, Docker

- Developed a local-first LLM evaluation platform featuring benchmark datasets, configurable pass thresholds, token-F1/required-term metrics and automated regression gates with a FastAPI REST API.
- Implemented per-response trace storage, latency and token analytics, provider-configured cost estimates and a responsive dashboard; validated with 18 automated tests and an HTTP/CLI smoke test.
- Added a pluggable chat-completions adapter, reproducible fixture benchmark, Docker/Compose configuration and CI workflow.

If asked about ownership, be honest: this project was generated with AI assistance; you reviewed, ran and understood it to the extent you actually did. Do not say you deployed it, tested real-provider accuracy, optimized real model latency or served production traffic unless you independently do so. Replace “developed” with “Built and reviewed with AI assistance” if that more accurately reflects your contribution.

## 60-second interview explanation
EvalScope addresses the problem of comparing LLM configurations consistently. A benchmark contains reference answers and explicit required terms. The API calls a fixture or configured model adapter, records each result and computes lexical quality. Traces are written atomically with the run summary into SQLite. The dashboard and REST API expose failure cases and operational metrics. An explicit baseline and same-dataset/same-threshold rule make comparisons reproducible, and the regression CLI emits a nonzero exit status when pass rate drops beyond tolerance. The demo uses recorded synthetic outputs; live Groq integration was subsequently verified on 12 benchmark cases.

## Questions to prepare

1. **Why not rely on exact match?** Paraphrases may be correct but not identical. F1 gives partial lexical credit; required-term checks reduce some false positives. Neither measures semantics.
2. **What is the pass rule?** Weighted F1/coverage >= threshold and all required terms if specified; errors are failures. Explain why a wrong numeric answer prompted the stricter gate.
3. **How do you detect hallucinations?** Context overlap is a diagnostic proxy, not hallucination detection. A semantic entailment or judge system calibrated against human labels would be a sensible next feature.
4. **How does regression testing work?** Candidate and baseline use identical immutable dataset and pass threshold, then candidate minus baseline pass rate is compared against tolerance.
5. **Why use SQLite?** One-file local persistence, WAL and transactions simplify onboarding. PostgreSQL and durable jobs would be better for multi-worker SaaS.
6. **What happens if the provider errors?** Store an error trace with generic exception class, no secret or error body, and count it as a failed case.
7. **What is P95?** Nearest-rank: sort latency measurements and use rank ceil(0.95 N). Fixture latency does not represent actual provider performance.
8. **How is cost computed?** Prompt/completion usage × configured rates / one million; missing data produces unknown, not zero.
9. **How is the provider integrated?** Fixed server-configured endpoint, JSON request, no redirects, limited output read, timeout, usage parsing; unit-tested using mocked response.
10. **How would you scale?** Queue, idempotency, worker isolation, budget limits, PostgreSQL, redaction, distributed traces, authentication and CI gates.
11. **What makes the benchmark reproducible?** Immutable dataset, stored model, prompt and threshold plus deterministic replay fixture; live responses can vary regardless of temperature.
12. **What would you change next?** Add annotated semantic evals, human review, asynchronous durable jobs, trace export, security and real-provider conformance tests.

## Two-minute demo flow
Open the overview. Explain synthetic baseline/candidate. Create an evaluation and select a saved baseline. Open an individual trace (the deletion question is the intentionally wrong candidate response). Show that required terms cause failure even with high word overlap. Compare the reverse direction to show the gate fail. Import a JSON dataset and explain that live provider credentials are needed to evaluate it. End with the test results and limitations.
