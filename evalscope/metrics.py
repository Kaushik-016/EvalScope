"""Transparent lexical proxies, not semantic truth or hallucination judges."""
import math
import re
from collections import Counter

STOP = set("a an the is are was were of in on at to and or for with as by from be it this that can you your please".split())

def tokens(text):
    return re.findall(r"\b\w+\b", text.casefold())

def f1(prediction, reference):
    p, r = tokens(prediction), tokens(reference)
    shared = sum((Counter(p) & Counter(r)).values())
    return 2 * shared / (len(p) + len(r)) if p and r else 0.0

def score(answer, case, threshold):
    p, r = tokens(answer), tokens(case.reference)
    exact = float(bool(p) and p == r)
    lexical = f1(answer, case.reference)
    normalized = " ".join(p)
    required = [re.escape(" ".join(tokens(t))) for t in case.required if tokens(t)]
    coverage = sum(bool(re.search(r"(?<!\w)" + t + r"(?!\w)", normalized)) for t in required) / len(required) if required else None
    informative = set(p) - STOP
    support = set(tokens(case.context)) - STOP
    overlap = len(informative & support) / len(informative) if informative and support else None
    # Context overlap is diagnostic only; the pass score uses reference and required terms.
    quality = lexical if coverage is None else 0.7 * lexical + 0.3 * coverage
    return dict(exact_match=exact, token_f1=lexical, keyword_coverage=coverage,
                context_overlap=overlap, quality=quality, passed=bool(p) and quality >= threshold and (coverage is None or coverage == 1.0))

def percentile(values, q):
    if not values:
        return None
    values = sorted(values)
    return values[max(0, math.ceil(q * len(values)) - 1)]

def aggregate(traces):
    n = len(traces)
    successful = [t for t in traces if t["status"] == "ok"]
    scored = [t for t in traces if t.get("scores") is not None]
    evaluated = [t for t in traces if t.get("run_id") is not None or t.get("scores") is not None]
    def mean(key):
        vals = [t["scores"][key] for t in scored if t["scores"].get(key) is not None]
        return sum(vals) / len(vals) if vals else None
    costs = [t["cost_usd"] for t in traces if t.get("cost_usd") is not None]
    return dict(count=n, success_rate=len(successful)/n if n else None,
                pass_rate=sum(t["scores"]["passed"] for t in scored)/len(evaluated) if evaluated else None,
                mean_quality=mean("quality"), exact_match=mean("exact_match"), token_f1=mean("token_f1"),
                keyword_coverage=mean("keyword_coverage"), context_overlap=mean("context_overlap"),
                p95_latency_ms=percentile([t["latency_ms"] for t in traces], .95),
                total_cost_usd=sum(costs) if costs else None, known_cost_count=len(costs),
                total_input_tokens=sum(t["input_tokens"] for t in traces if t.get("input_tokens") is not None),
                total_output_tokens=sum(t["output_tokens"] for t in traces if t.get("output_tokens") is not None))
