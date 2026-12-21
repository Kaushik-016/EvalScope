import uuid
import time
from datetime import datetime, timezone
from .models import Case
from .metrics import score, aggregate
from .providers import predict, model_identity, ProviderError

def uid():
    return str(uuid.uuid4())

def now():
    return datetime.now(timezone.utc).isoformat()

def compare(baseline, candidate, max_drop=.05):
    b, c = baseline["summary"], candidate["summary"]
    if baseline["dataset_id"] != candidate["dataset_id"] or baseline["pass_threshold"] != candidate["pass_threshold"]:
        raise ValueError("Comparison requires the same immutable dataset and pass threshold")
    delta = {}
    for key in ("pass_rate", "mean_quality", "p95_latency_ms", "total_cost_usd"):
        delta[key] = c[key]-b[key] if c[key] is not None and b[key] is not None else None
    if b["known_cost_count"] != b["count"] or c["known_cost_count"] != c["count"]:
        delta["total_cost_usd"] = None
    gate = delta["pass_rate"] is not None and delta["pass_rate"] >= -max_drop - 1e-12
    return {"baseline_id":baseline["id"],"candidate_id":candidate["id"],"delta":delta,
            "max_pass_drop":max_drop,"gate_passed":gate}

def execute(store, req, dataset, baseline=None):
    rid, created = uid(), now()
    traces = []
    for raw in dataset["cases"]:
        case = Case.model_validate(raw)
        start = time.perf_counter()
        t = dict(id=uid(), run_id=rid, created_at=now(), case_id=case.id,
                 category=case.category, question=case.question, context=case.context, reference=case.reference,
                 model=model_identity(req.provider), provider=req.provider)
        try:
            p = predict(req.provider, case, req.system_prompt, dataset["id"])
            t.update(response=p.text, latency_ms=p.latency_ms, input_tokens=p.input_tokens,
                     output_tokens=p.output_tokens, cost_usd=p.cost_usd, usage_source=p.usage_source, status="ok",
                     scores=score(p.text,case,req.pass_threshold),error=None)
        except Exception as exc:
            t.update(response="",latency_ms=(time.perf_counter()-start)*1000,input_tokens=None,output_tokens=None,
                     cost_usd=None,usage_source="unavailable",status="error",scores=None,error=str(exc) if isinstance(exc, ProviderError) else type(exc).__name__)
        traces.append(t)
    run = dict(id=rid,created_at=created,**req.model_dump(),dataset_name=dataset["name"],
               model=model_identity(req.provider),summary=aggregate(traces))
    # All-error evaluation still counts as zero passing, not an unknown result.
    if run["summary"]["pass_rate"] is None:
        run["summary"]["pass_rate"] = 0.0
    run["comparison"] = compare(baseline,run,req.max_pass_drop) if baseline else None
    store.save_run(run,traces)
    return run
