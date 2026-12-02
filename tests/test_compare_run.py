import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import compare_run  # noqa: E402
from compare_run import Job  # noqa: E402
from model import ModelError, Reply  # noqa: E402


class FakeModel:
    """Replies `echo:<prompt>` with fixed token counts; a prompt containing "boom" raises."""

    def __init__(self):
        self.requests = []

    def complete(self, request):
        self.requests.append(request)
        if "flaky" in request.prompt and len(self.requests) == 1:
            raise ModelError("transient")
        if "boom" in request.prompt:
            raise ModelError("failed at https://private.example/v1")
        return Reply(text="echo:" + request.prompt, model="fake-model", input_tokens=10, output_tokens=3,
                     cached_input_tokens=4)


class FakeClock:
    """Each reading advances 0.5 s, so every arm run (two readings) lasts 0.5 s."""

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        self.now += 0.5
        return self.now

    def today(self):
        return "2026-12-01"


def fake_module(cases):
    def without(complete, case):
        return complete("sys", case["q"])

    def with_pattern(complete, case):
        complete("sys", case["q"])
        return complete("sys", case["q"] + "!")

    return types.SimpleNamespace(
        CASES=cases, without=without, with_pattern=with_pattern,
        correct=lambda answer, case: answer == case["want"],
    )


CASES = [
    {"id": "a", "q": "one", "want": "echo:one"},
    {"id": "b", "q": "two", "want": "echo:two!"},
    {"id": "c", "q": "boom", "want": "x"},
]


class RunComparisonTest(unittest.TestCase):
    def run_it(self, **job):
        job = {"pattern": "demo", "label": "fake-run", "adapter": "claude-cli", "jobs": 1, **job}
        return compare_run.run_comparison(fake_module(CASES), FakeModel(), FakeClock(), Job(**job))

    def test_totals_per_arm(self):
        result = self.run_it()
        self.assertEqual(result["arms"]["without"], {
            "correct": 1, "errors": 1, "calls": 4, "retries": 1, "input_tokens": 20, "cached_input_tokens": 8,
            "output_tokens": 6, "seconds": 1.5})
        self.assertEqual(result["arms"]["with"], {
            "correct": 1, "errors": 1, "calls": 6, "retries": 1, "input_tokens": 40, "cached_input_tokens": 16,
            "output_tokens": 12, "seconds": 1.5})

    def test_header_fields(self):
        result = self.run_it()
        self.assertEqual(
            {k: result[k] for k in ("pattern", "label", "adapter", "model", "date", "cases")},
            {"pattern": "demo", "label": "fake-run", "adapter": "claude-cli", "model": "fake-model",
             "date": "2026-12-01", "cases": 3})

    def test_per_case_rows_keep_order_and_record_only_the_error_class(self):
        result = self.run_it(jobs=3)
        self.assertEqual([c["id"] for c in result["per_case"]], ["a", "b", "c"])
        self.assertEqual(result["per_case"][0], {
            "id": "a", "without": {"correct": True, "error": None, "calls": 1},
            "with": {"correct": False, "error": None, "calls": 2}})
        self.assertEqual(result["per_case"][2]["without"], {"correct": False, "error": "ModelError", "calls": 2})
        self.assertNotIn("private.example", json.dumps(result))

    def test_a_correct_that_raises_counts_as_an_error(self):
        module = fake_module(CASES[:1])
        module.correct = lambda answer, case: 1 / 0
        result = compare_run.run_comparison(module, FakeModel(), FakeClock(), Job("demo", "x", "openai", 1))
        self.assertEqual(result["per_case"][0]["without"]["error"], "ZeroDivisionError")
        self.assertEqual(result["arms"]["with"]["errors"], 1)

    def test_a_transient_model_error_is_retried_once_and_the_retry_counts_as_a_call(self):
        module = fake_module([{"id": "f", "q": "flaky", "want": "echo:flaky"}])
        model = FakeModel()
        result = compare_run.run_comparison(module, model, FakeClock(), Job("demo", "x", "openai", 1))
        without = result["arms"]["without"]
        self.assertEqual((without["correct"], without["errors"], without["calls"], without["retries"]), (1, 0, 2, 1))
        self.assertEqual(result["per_case"][0]["without"], {"correct": True, "error": None, "calls": 2})
        self.assertEqual(without["input_tokens"], 10)  # the failed attempt returned no tokens
        self.assertEqual(result["arms"]["with"]["retries"], 0)

    def test_a_second_failure_is_an_error_after_exactly_one_retry(self):
        result = self.run_it()
        self.assertEqual(result["per_case"][2]["with"], {"correct": False, "error": "ModelError", "calls": 2})
        self.assertEqual(result["arms"]["with"]["retries"], 1)

    def test_limit_runs_a_slice(self):
        self.assertEqual(self.run_it(limit=2)["cases"], 2)

    def test_the_result_carries_no_environment_value(self):
        text = json.dumps(self.run_it())
        self.assertNotIn("http", text)

    def test_write_result_and_summary(self):
        result = self.run_it()
        with tempfile.TemporaryDirectory() as tmp:
            path = compare_run.write_result(tmp, "demo", result)
            self.assertEqual(path, Path(tmp) / "patterns" / "demo" / "results" / "fake-run.json")
            self.assertEqual(json.loads(path.read_text()), result)
        self.assertEqual(
            compare_run.summary(result).splitlines()[0],
            "without: correct 1/3  errors 1  calls 4  retries 1  tokens 20 in + 8 cached / 6 out  1.5 s")

    def test_adapter_is_the_prefix_only(self):
        self.assertEqual(compare_run.adapter_of("claude-cli:haiku"), "claude-cli")
        self.assertEqual(compare_run.adapter_of("openai:some-model"), "openai")
        for bad in ("", "scripted:x.json", "other"):
            with self.assertRaises(ValueError):
                compare_run.adapter_of(bad)

    def test_main_rejects_a_missing_or_bad_label(self):
        for argv in ([], ["reflection"], ["reflection", "Bad Label"], ["reflection", ""]):
            self.assertEqual(compare_run.main(argv, environ={}), 2)


if __name__ == "__main__":
    unittest.main()
