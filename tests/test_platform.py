import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from evalscope.main import create_app
from evalscope.metrics import f1, score, percentile, aggregate
from evalscope.models import Case
from evalscope.providers import Prediction
from evalscope.storage import Store

class MetricsTests(unittest.TestCase):
    def test_f1(self):
        self.assertEqual(f1("one one","one"),2/3)
        self.assertEqual(f1("","one"),0)

    def test_score(self):
        c=Case(id="q",question="?",reference="The blue box",context="The blue box is here",required=["blue box"])
        s=score("THE BLUE BOX!",c,.65)
        self.assertEqual(s["exact_match"],1)
        self.assertEqual(s["context_overlap"],1)
        self.assertTrue(s["passed"])
        self.assertEqual(score("blue boxes",c,.65)["keyword_coverage"],0)

    def test_percentile(self):
        self.assertEqual(percentile([1,2,3,4],.95),4)
        self.assertIsNone(percentile([], .95))

    def test_aggregate_unknown(self):
        a=aggregate([])
        self.assertIsNone(a["total_cost_usd"])
        self.assertIsNone(a["pass_rate"])

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=self.tmp.name+"/test.db"
        self.client=TestClient(create_app(self.path,seed=False,api_key=""))

    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()

    def run_eval(self,**kwargs):
        r=self.client.post("/api/runs",json={"name":"Test",**kwargs})
        self.assertEqual(r.status_code,201,r.text)
        return r.json()

    def test_health_and_frontend(self):
        self.assertEqual(self.client.get("/health").json(),{"status":"ok"})
        self.assertIn("EvalScope",self.client.get("/").text)
        self.assertEqual(self.client.get("/static/app.js").status_code,200)

    def test_baseline_candidate_and_regression(self):
        b=self.run_eval(provider="fixture-baseline")
        c=self.run_eval(baseline_id=b["id"])
        self.assertGreater(c["summary"]["pass_rate"],b["summary"]["pass_rate"])
        self.assertTrue(c["comparison"]["gate_passed"])
        self.assertIsNone(c["summary"]["total_cost_usd"])
        reverse=self.client.get("/api/compare",params={"baseline_id":c["id"],"candidate_id":b["id"]}).json()
        self.assertFalse(reverse["gate_passed"])
        t=self.client.get("/api/traces",params={"run_id":c["id"]}).json()
        self.assertEqual(len(t),12)
        self.assertEqual(t[0]["usage_source"],"synthetic")
        self.assertEqual(self.client.get("/api/traces/"+t[0]["id"]).json(),t[0])
        self.assertEqual(Store(self.path).get("runs",c["id"]),c)

    def test_invalid_and_missing(self):
        self.assertEqual(self.client.get("/api/runs/not-found").status_code,404)
        self.assertEqual(self.client.post("/api/runs",json={"name":"x","pass_threshold":2}).status_code,422)
        self.assertEqual(self.client.get("/api/traces?limit=101").status_code,422)
        self.assertEqual(self.client.get("/api/runs?offset=-1").status_code,422)

    def test_dataset_import_and_validation(self):
        case={"id":"q","question":"What?","reference":"yes"}
        self.assertEqual(self.client.post("/api/datasets",json={"name":"bad","cases":[case,case]}).status_code,422)
        d=self.client.post("/api/datasets",json={"name":"Custom","cases":[case]}).json()
        self.assertEqual(self.client.get("/api/datasets/"+d["id"]).json(),d)
        self.assertEqual(self.client.post("/api/runs",json={"name":"x","dataset_id":d["id"]}).status_code,400)

    def test_threshold_mismatch(self):
        r=self.run_eval()
        self.assertEqual(self.client.post("/api/runs",json={"name":"x","baseline_id":r["id"],"pass_threshold":.9}).status_code,400)

    def test_external_ingestion(self):
        r=self.client.post("/api/traces",json={"model":"external-1","question":"q","response":"a","latency_ms":50,"input_tokens":3,"output_tokens":4,"cost_usd":.001})
        self.assertEqual(r.status_code,201)
        self.run_eval()
        s=self.client.get("/api/observability").json()["summary"]
        self.assertEqual(s["count"],13)
        self.assertEqual(s["known_cost_count"],1)
        self.assertEqual(s["total_cost_usd"],.001)
        self.assertEqual(s["pass_rate"],11/12)

    def test_provider_failure_is_recorded(self):
        with patch("evalscope.service.predict",side_effect=RuntimeError("secret detail")):
            r=self.run_eval()
        self.assertEqual(r["summary"]["pass_rate"],0)
        self.assertEqual(r["summary"]["success_rate"],0)
        t=self.client.get("/api/traces",params={"run_id":r["id"]}).json()[0]
        self.assertEqual(t["error"],"RuntimeError")
        self.assertNotIn("secret detail",str(t))

    def test_auth(self):
        c=TestClient(create_app(self.path,seed=False,api_key="key"))
        self.assertEqual(c.get("/api/runs").status_code,401)
        self.assertEqual(c.get("/api/runs",headers={"X-API-Key":"bad"}).status_code,401)
        self.assertEqual(c.get("/api/runs",headers={"X-API-Key":"key"}).status_code,200)

    def test_live_adapter_mock(self):
        d=self.client.post("/api/datasets",json={"name":"Custom","cases":[{"id":"q","question":"q","reference":"yes"}]}).json()
        with patch.dict(os.environ,{"LLM_API_KEY":"fake","LLM_MODEL":"mock-model"}),patch("evalscope.service.predict",return_value=Prediction("yes",25,10,2,.001,"mock-model","provider")):
            r=self.run_eval(dataset_id=d["id"],provider="compatible")
        self.assertEqual(r["summary"]["pass_rate"],1)
        self.assertEqual(r["summary"]["total_cost_usd"],.001)

    def test_seed_only_once(self):
        create_app(self.path,seed=True,api_key="")
        create_app(self.path,seed=True,api_key="")
        self.assertEqual(len(Store(self.path).list("runs")),2)


class AdapterTests(unittest.TestCase):
    def test_compatible_wire_format(self):
        import json
        from unittest.mock import MagicMock
        from evalscope.providers import predict

        response = MagicMock()
        response.__enter__.return_value.iter_bytes.return_value = [
            json.dumps({
                "choices": [{"message": {"content": "yes"}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20}
            }).encode()
        ]

        env = {
            "LLM_API_KEY": "test",
            "LLM_MODEL": "demo",
            "LLM_ENDPOINT": "https://example.invalid/v1/chat/completions",
            "INPUT_USD_PER_MILLION": "1",
            "OUTPUT_USD_PER_MILLION": "2"
        }

        with patch.dict(os.environ, env), patch(
            "httpx.stream", return_value=response
        ) as stream:
            result = predict(
                "compatible",
                Case(id="q", question="q", reference="yes"),
                "system",
                "custom"
            )

        kwargs = stream.call_args.kwargs
        self.assertEqual(kwargs["json"]["model"], "demo")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test")
        self.assertEqual(result.text, "yes")
        self.assertAlmostEqual(result.cost_usd, 0.00014)

    def test_compatible_failure_redacts_detail(self):
        from evalscope.providers import predict

        with patch.dict(os.environ, {
            "LLM_API_KEY": "fake",
            "LLM_MODEL": "demo"
        }), patch("httpx.stream", side_effect=OSError("private secret")):
            with self.assertRaises(RuntimeError) as error:
                predict(
                    "compatible",
                    Case(id="q", question="q", reference="yes"),
                    "system",
                    "custom"
                )

        self.assertNotIn("private secret", str(error.exception))


class RetryTests(unittest.TestCase):
    def test_rate_limit_retry(self):
        from evalscope.providers import (
            predict, Prediction, ProviderRateLimitError
        )

        case = Case(id="test", question="Test?", reference="Yes")

        with patch(
            "evalscope.providers._predict_once",
            side_effect=[
                ProviderRateLimitError("2"),
                Prediction("Yes", 100, 10, 2, 0.001, "mock", "provider")
            ]
        ) as mocked, patch("evalscope.providers.time.sleep") as sleep:
            result = predict("compatible", case, "Test", "test")
            self.assertEqual(mocked.call_count, 2)
            sleep.assert_called_once_with(3)
            self.assertEqual(result.text, "Yes")

    def test_retry_budget(self):
        from evalscope.providers import (
            predict, ProviderError, ProviderRateLimitError
        )

        case = Case(id="test", question="Test?", reference="Yes")

        with patch(
            "evalscope.providers._predict_once",
            side_effect=ProviderRateLimitError("300")
        ), patch("evalscope.providers.time.sleep") as sleep:
            with self.assertRaises(ProviderError):
                predict("compatible", case, "Test", "test")

            sleep.assert_not_called()
