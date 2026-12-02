import contextlib
import io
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
        job = {"pattern": "demo", "label": "fake-run", "adapter": "claude-cli", "jobs": 1, "repeats": 1, **job}
        return compare_run.run_comparison(fake_module(CASES), FakeModel(), FakeClock(), Job(**job))

    def test_totals_per_arm(self):
        result = self.run_it()
        self.assertEqual(result["runs"][0]["arms"]["without"], {
            "correct": 1, "errors": 1, "calls": 4, "retries": 1, "input_tokens": 20, "cached_input_tokens": 8,
            "output_tokens": 6, "seconds": 1.5})
        self.assertEqual(result["runs"][0]["arms"]["with"], {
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
        self.assertEqual([c["id"] for c in result["runs"][0]["per_case"]], ["a", "b", "c"])
        self.assertEqual(result["runs"][0]["per_case"][0], {
            "id": "a", "without": {"correct": True, "error": None, "calls": 1},
            "with": {"correct": False, "error": None, "calls": 2}})
        self.assertEqual(result["runs"][0]["per_case"][2]["without"], {"correct": False, "error": "ModelError", "calls": 2})
        self.assertNotIn("private.example", json.dumps(result))

    def test_a_correct_that_raises_counts_as_an_error(self):
        module = fake_module(CASES[:1])
        module.correct = lambda answer, case: 1 / 0
        result = compare_run.run_comparison(module, FakeModel(), FakeClock(), Job("demo", "x", "openai", 1, 1))
        self.assertEqual(result["runs"][0]["per_case"][0]["without"]["error"], "ZeroDivisionError")
        self.assertEqual(result["runs"][0]["arms"]["with"]["errors"], 1)

    def test_a_transient_model_error_is_retried_once_and_the_retry_counts_as_a_call(self):
        module = fake_module([{"id": "f", "q": "flaky", "want": "echo:flaky"}])
        model = FakeModel()
        result = compare_run.run_comparison(module, model, FakeClock(), Job("demo", "x", "openai", 1, 1))
        without = result["runs"][0]["arms"]["without"]
        self.assertEqual((without["correct"], without["errors"], without["calls"], without["retries"]), (1, 0, 2, 1))
        self.assertEqual(result["runs"][0]["per_case"][0]["without"], {"correct": True, "error": None, "calls": 2})
        self.assertEqual(without["input_tokens"], 10)  # the failed attempt returned no tokens
        self.assertEqual(result["runs"][0]["arms"]["with"]["retries"], 0)

    def test_a_second_failure_is_an_error_after_exactly_one_retry(self):
        result = self.run_it()
        self.assertEqual(result["runs"][0]["per_case"][2]["with"], {"correct": False, "error": "ModelError", "calls": 2})
        self.assertEqual(result["runs"][0]["arms"]["with"]["retries"], 1)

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
            "run 1 without: correct 1/3  errors 1  calls 4  retries 1  tokens 20 in + 8 cached / 6 out  1.5 s")

    def test_repeats_run_one_after_another_and_each_is_a_full_run(self):
        seen = []
        job = Job("demo", "fake-run", "claude-cli", 1, 3)
        result = compare_run.run_comparison(fake_module(CASES), FakeModel(), FakeClock(), job,
                                            lambda done, total: seen.append((done, total)))
        self.assertEqual(len(result["runs"]), 3)
        self.assertEqual(seen, [(1, 3), (2, 3), (3, 3)])
        self.assertEqual(set(result), {"pattern", "label", "adapter", "model", "date", "cases", "runs"})
        for run in result["runs"]:
            self.assertEqual(set(run), {"arms", "per_case"})
            self.assertEqual(run["arms"]["with"]["calls"], 6)
            self.assertEqual(len(run["per_case"]), 3)
        self.assertEqual(result["cases"], 3)
        self.assertEqual(result["model"], "fake-model")

    def test_summary_has_a_line_per_arm_per_run(self):
        job = Job("demo", "fake-run", "claude-cli", 1, 2)
        result = compare_run.run_comparison(fake_module(CASES), FakeModel(), FakeClock(), job)
        lines = compare_run.summary(result).splitlines()
        self.assertEqual(len(lines), 4)
        self.assertTrue(lines[2].startswith("run 2 without:"))

    def test_main_reads_repeats_from_the_environment(self):
        jobs = []
        original = compare_run.run_comparison
        compare_run.run_comparison = lambda module, model, clock, job, progress=None: (
            jobs.append(job) or {"runs": []})
        try:
            with tempfile.TemporaryDirectory() as tmp:
                saved = (compare_run.ROOT, compare_run.model_from_env, compare_run.load_compare,
                         compare_run.write_result, compare_run.summary)
                compare_run.ROOT = Path(tmp)
                compare_run.model_from_env = lambda environ: None
                compare_run.load_compare = lambda root, pid: None
                compare_run.write_result = lambda root, pid, result: Path(tmp) / "x.json"
                compare_run.summary = lambda result: ""
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        compare_run.main(["demo", "lbl"], environ={"AE_MODEL": "openai:m", "REPEATS": "5"})
                        compare_run.main(["demo", "lbl"], environ={"AE_MODEL": "openai:m"})
                finally:
                    (compare_run.ROOT, compare_run.model_from_env, compare_run.load_compare,
                     compare_run.write_result, compare_run.summary) = saved
        finally:
            compare_run.run_comparison = original
        self.assertEqual([j.repeats for j in jobs], [5, 3])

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
