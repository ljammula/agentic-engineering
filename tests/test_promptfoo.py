import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import promptfoo_bridge  # noqa: E402
import promptfoo_config  # noqa: E402
from compare_load import load_compare  # noqa: E402
from model import ModelError, Reply  # noqa: E402

PATTERN = "agent_loop"
CASE_IDS = [case["id"] for case in load_compare(ROOT, PATTERN).CASES]


class FakeModel:
    """Always replies the same text with fixed token counts; with `fail` set it raises that exception."""

    def __init__(self, text="Final Answer: 3445120", fail=None):
        self.text, self.fail = text, fail

    def complete(self, request):
        if self.fail:
            raise self.fail
        return Reply(text=self.text, model="fake", input_tokens=10, output_tokens=3)


def context(case="al01"):
    return {"vars": {"pattern": PATTERN, "case": case}}


def written_config(limit=0):
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "patterns").symlink_to(ROOT / "patterns")
        path = promptfoo_config.write_config(tmp, PATTERN, limit)
        return json.loads(path.read_text(encoding="utf-8")), path.relative_to(tmp)


class ConfigTest(unittest.TestCase):
    def test_lists_every_case_in_order_on_two_arms(self):
        config, relative = written_config()
        self.assertEqual(relative, Path(".promptfoo") / PATTERN / "promptfooconfig.yaml")
        self.assertEqual([t["description"] for t in config["tests"]], CASE_IDS)
        self.assertEqual(config["tests"][0]["vars"], {"pattern": PATTERN, "case": CASE_IDS[0]})
        self.assertEqual([(p["label"], p["config"]) for p in config["providers"]],
                         [("without", {"arm": "without"}), ("with", {"arm": "with"})])
        self.assertEqual(config["defaultTest"]["assert"],
                         [{"type": "python", "value": "file://../../promptfoo_bridge.py:assert_correct"}])
        self.assertIn(PATTERN, config["description"])

    def test_limit_keeps_the_first_cases(self):
        config, _ = written_config(limit=2)
        self.assertEqual([t["description"] for t in config["tests"]], CASE_IDS[:2])

    def test_unknown_pattern_exits_2(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(promptfoo_config.main(["no_such_pattern"]), 2)
        self.assertIn("no_such_pattern", err.getvalue())

    def test_bad_arguments_exit_2(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(promptfoo_config.main([]), 2)
            self.assertEqual(promptfoo_config.main([PATTERN, "many"]), 2)


class ProviderTest(unittest.TestCase):
    def call(self, arm, model):
        with mock.patch.object(promptfoo_bridge, "make_model", return_value=model):
            return promptfoo_bridge.call_api("al01", {"config": {"arm": arm}}, context())

    def test_each_arm_returns_the_answer_and_its_cost(self):
        # agent_loop's without arm returns the reply as is; its with arm rewrites the Final Answer as "Answer: <n>".
        expected = {"without": "Final Answer: 3445120", "with": "Answer: 3445120"}
        for arm in ("without", "with"):
            result = self.call(arm, FakeModel())
            self.assertEqual(result["output"], expected[arm], arm)
            usage, calls = result["tokenUsage"], result["metadata"]["calls"]
            self.assertGreaterEqual(calls, 1)
            self.assertEqual(usage, {"prompt": 10 * calls, "completion": 3 * calls, "total": 13 * calls})

    def test_an_unknown_arm_is_an_error_not_the_with_arm(self):
        self.assertEqual(self.call("wiht", FakeModel()), {"error": "ValueError"})

    def test_a_failing_model_reports_the_class_name_only(self):
        result = self.call("without", FakeModel(fail=ModelError("boom at https://private.example/v1")))
        self.assertEqual(result, {"error": "ModelError"})

    def test_unknown_case_reports_the_class_name_only(self):
        with mock.patch.object(promptfoo_bridge, "make_model", return_value=FakeModel()):
            result = promptfoo_bridge.call_api("x", {"config": {"arm": "with"}}, context("nope"))
        self.assertEqual(result, {"error": "StopIteration"})


class AssertionTest(unittest.TestCase):
    def test_right_answer_passes(self):
        verdict = promptfoo_bridge.assert_correct("Answer: 3445120", context())
        self.assertEqual((verdict["pass"], verdict["score"]), (True, 1.0))

    def test_wrong_answer_fails(self):
        verdict = promptfoo_bridge.assert_correct("Answer: 7", context())
        self.assertEqual((verdict["pass"], verdict["score"]), (False, 0.0))
        self.assertTrue(verdict["reason"])


if __name__ == "__main__":
    unittest.main()
