"""Fixture responses are recorded synthetic examples, never calls to a real model."""
import os
import math
import time
import json
import httpx
from pathlib import Path
from dataclasses import dataclass
from .metrics import tokens

class ProviderError(RuntimeError):
    pass

class ProviderRateLimitError(ProviderError):
    def __init__(self, retry_after=None):
        super().__init__("Provider HTTP error 429")
        self.retry_after = retry_after

@dataclass
class Prediction:
    text: str
    latency_ms: float
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: float | None
    model: str
    usage_source: str

FIXTURES = json.loads((Path(__file__).parent / "data" / "fixtures.json").read_text())
def available():
    return ["fixture-baseline", "fixture-candidate"] + (
        ["compatible"] if os.getenv("LLM_API_KEY") and os.getenv("LLM_MODEL") else [])

def model_identity(provider):
    return os.getenv("LLM_MODEL", "") if provider == "compatible" else provider

def _predict_once(provider, case, system_prompt, dataset_id):
    if provider.startswith("fixture-"):
        if dataset_id != "support-v1":
            raise ValueError("Fixture providers support only the bundled dataset.")
        row = FIXTURES[case.id][provider.removeprefix("fixture-")]
        return Prediction(row["text"], row["latency_ms"], len(tokens(system_prompt + " " + case.question + " " + case.context)),
                          len(tokens(row["text"])), None, provider, "synthetic")
    if provider not in available():
        raise ValueError("Provider not configured")
    model = model_identity(provider)
    endpoint = os.getenv("LLM_ENDPOINT", "https://api.openai.com/v1/chat/completions")
    start = time.perf_counter()
    try:
        with httpx.stream(
            "POST",
            endpoint,
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": f"Context:\n{case.context}\n\nQuestion: {case.question}"
                    }
                ],
                "max_tokens": 500,
                "temperature": 0
            },
            headers={
                "Authorization": "Bearer " + os.environ["LLM_API_KEY"],
                "Content-Type": "application/json"
            },
            timeout=30,
            follow_redirects=False
        ) as response:
            response.raise_for_status()
            data = bytearray()
            for chunk in response.iter_bytes():
                data.extend(chunk)
                if len(data) > 2_000_000:
                    raise ValueError("Provider response too large")
            payload = json.loads(data)
        answer = payload["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or len(answer) > 24000:
            raise ValueError("Invalid model response")
        usage = payload.get("usage") or {}
        def count(key):
            value = usage.get(key)
            return value if isinstance(value, int) and value >= 0 else None
        it, ot = count("prompt_tokens"), count("completion_tokens")
        cost = None
        if it is not None and ot is not None and os.getenv("INPUT_USD_PER_MILLION") and os.getenv("OUTPUT_USD_PER_MILLION"):
            rates = [float(os.environ["INPUT_USD_PER_MILLION"]), float(os.environ["OUTPUT_USD_PER_MILLION"])]
            if all(math.isfinite(r) and r >= 0 for r in rates):
                cost = (it * rates[0] + ot * rates[1]) / 1e6
        return Prediction(answer, (time.perf_counter()-start)*1000, it, ot, cost, model, "provider")
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            raise ProviderRateLimitError(
                exc.response.headers.get("Retry-After")
            ) from None
        raise ProviderError(
            f"Provider HTTP error {exc.response.status_code}"
        ) from None
    except httpx.TimeoutException:
        raise ProviderError("Provider request timed out") from None
    except Exception as exc:
        raise ProviderError(
            f"Provider request failed ({type(exc).__name__})"
        ) from None


def predict(provider, case, system_prompt, dataset_id):
    if provider.startswith("fixture-"):
        return _predict_once(provider, case, system_prompt, dataset_id)

    started = time.perf_counter()
    total_wait = 0

    for attempt in range(3):
        try:
            result = _predict_once(
                provider, case, system_prompt, dataset_id
            )
            result.latency_ms = (
                time.perf_counter() - started
            ) * 1000
            return result

        except ProviderRateLimitError as exc:
            if attempt == 2:
                raise ProviderError(
                    "Provider HTTP error 429: retries exhausted"
                ) from None

            try:
                delay = float(exc.retry_after)
                if not math.isfinite(delay):
                    raise ValueError()
                delay = max(1, delay + 1)
            except (TypeError, ValueError):
                delay = 60

            if total_wait + delay > 120:
                raise ProviderError(
                    "Provider HTTP error 429: retry wait budget exceeded"
                ) from None

            print(
                f"Rate limit reached. Retrying in {delay:.1f} seconds.",
                flush=True
            )
            time.sleep(delay)
            total_wait += delay
