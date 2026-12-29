import unittest
from unittest.mock import patch

import run_lazy_benchmark as runner


class BenchmarkRunnerTests(unittest.TestCase):
    def test_percentile_95_uses_nearest_rank(self):
        self.assertEqual(runner.percentile_95([1.0, 2.0, 3.0, 4.0]), 4.0)

    def test_vision_fixture_is_a_valid_png_payload(self):
        import base64
        image = base64.b64decode(runner.make_red_square_png())
        self.assertEqual(image[:8], bytes.fromhex("89504e470d0a1a0a"))

    def test_remote_services_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "localhost"):
            runner.validate_local_url("https://example.com", "LAZY URL")
        self.assertEqual(runner.validate_local_url("http://127.0.0.1:8766/", "LAZY URL"),
                         "http://127.0.0.1:8766")

    def test_mean_empty_is_none(self):
        self.assertIsNone(runner.mean_or_none([]))

    def test_generate_excludes_one_warmup_and_averages_repeats(self):
        results = [
            {"eval_count": 10, "eval_duration": 1_000_000_000,
             "prompt_eval_count": 5, "prompt_eval_duration": 1_000_000_000},
            {"eval_count": 20, "eval_duration": 2_000_000_000,
             "prompt_eval_count": 10, "prompt_eval_duration": 1_000_000_000},
            {"eval_count": 30, "eval_duration": 3_000_000_000,
             "prompt_eval_count": 15, "prompt_eval_duration": 1_000_000_000},
        ]
        with patch.object(runner, "request_json", side_effect=[{"response": "warmup"}, *results]):
            with patch.object(runner, "timed_request",
                              side_effect=[(0.2, results[0]), (0.4, results[1])]):
                result = runner.benchmark_generate(
                    "http://ollama", "qwen2.5:3b", "test prompt", 2
                )
        self.assertEqual(result["warmup_runs"], 1)
        self.assertEqual(len(result["runs"]), 2)
        self.assertEqual(result["average_wall_seconds"], 0.3)
        self.assertEqual(result["average_generation_tokens_per_second"], 10.0)

    def test_run_benchmark_records_lazy_version_and_safe_metrics(self):
        def timed(url, payload=None, timeout=90):
            if url.endswith("/health"):
                return 0.01, {"status": "ok", "version": "6.0.8"}
            if url.endswith("/api/desktop/status"):
                return 0.02, {"available": True, "screen": {"width": 1920, "height": 1080}}
            return 0.5, {"reply": "benchmark ready", "model": "qwen2.5:3b"}

        def request(url, payload=None, timeout=90):
            if url.endswith("/api/tags"):
                return {"models": [{"name": "qwen2.5:3b"}, {"name": "qwen2.5vl:3b"}]}
            if url.endswith("/api/ps"):
                return {"models": [{"name": "qwen2.5:3b", "size_vram": 1000, "size": 2000}]}
            return {}

        inference = {
            "model": "model", "warmup_runs": 1, "runs": [{"generated_tokens": 5}],
            "average_wall_seconds": 0.2, "median_wall_seconds": 0.2,
            "p95_wall_seconds": 0.2, "average_generation_tokens_per_second": 25.0,
            "average_prompt_tokens_per_second": 100.0,
        }
        with patch.object(runner, "timed_request", side_effect=timed), \
             patch.object(runner, "request_json", side_effect=request), \
             patch.object(runner, "benchmark_generate", return_value=inference), \
             patch.object(runner, "safe_host_metadata", return_value={
                 "os": "Windows test", "python_version": "3.12", 
                 "cpu": {"model": "Test CPU", "cores": 4, "threads": 8},
                 "ram_gib": 16.0, "motherboard": None, "gpus": []
             }):
            result = runner.run_benchmark("http://127.0.0.1:8766", "http://127.0.0.1:11434", 1)

        self.assertEqual(result["software"]["lazy_version"], "6.0.8")
        self.assertEqual(result["application_metrics"]["lazy_version_source"], "GET /health -> version")
        self.assertEqual(result["application_metrics"]["chat_round_trip_seconds"], 0.5)
        self.assertEqual(result["device_results"][0]["status"], "PASS")
        self.assertEqual(result["device_results"][0]["backend"], "Ollama GPU backend")
        self.assertEqual(result["protocol"]["runs_per_test"], 1)

    def test_missing_lazy_version_fails_closed(self):
        with patch.object(runner, "timed_request", return_value=(0.01, {"status": "ok"})):
            with self.assertRaisesRegex(RuntimeError, "exact application version"):
                runner.run_benchmark("http://127.0.0.1:8766", "http://127.0.0.1:11434", 1)

    def test_missing_models_fail_without_downloading(self):
        def timed(url, payload=None, timeout=90):
            return 0.01, {"status": "ok", "version": "6.0.8"}
        with patch.object(runner, "timed_request", side_effect=timed), \
             patch.object(runner, "request_json", return_value={"models": []}):
            with self.assertRaisesRegex(RuntimeError, "Required local model"):
                runner.run_benchmark("http://127.0.0.1:8766", "http://127.0.0.1:11434", 1)


if __name__ == "__main__":
    unittest.main()
