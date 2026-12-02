import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import record  # noqa: E402
from helpers import REPO  # noqa: E402

FIXTURE = REPO / "tests" / "fixtures" / "record"
Tool = record.model_layer.Tool
ToolCall, ToolTurn = record.model_layer.ToolCall, record.model_layer.ToolTurn


class FakeToolModel:
    """Two turns: one call to `double`, then the text answer."""

    def __init__(self):
        call = ToolCall("c1", "double", {"n": 4})
        self.turns = [
            ToolTurn("", [call], {"role": "assistant", "content": None}, "fake", 7, 3),
            ToolTurn("8", [], {"role": "assistant", "content": "8"}, "fake", 9, 1),
        ]

    def complete_tools(self, messages, tools, timeout_s=180.0):
        return self.turns.pop(0)


class RecordTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        shutil.copytree(FIXTURE / "patterns", self.root / "patterns")

    def tearDown(self):
        self._tmp.cleanup()

    def record_tiny(self, answers):
        return record.record("tiny", self.root, record.model_layer.ScriptedModel(answers))

    def test_truncate_marks_the_cut_and_leaves_short_text(self):
        self.assertEqual(record.truncate("abcdef", 4), "abcd… [truncated 2 chars]")
        self.assertEqual(record.truncate("abcd", 4), "abcd")

    def test_steps_come_in_run_order_with_names_and_values(self):
        trace = self.record_tiny(["abc", "longer"])
        got = [(s["n"], s["actor"], s["name"], s.get("input"), s["output"]) for s in trace["steps"]]
        self.assertEqual(got, [
            (1, "model", "classify", "first", "abc"),
            (2, "code", "classify", "text='first'", "'ABC'"),
            (3, "code", "decide", "label='ABC'", "False"),
            (4, "model", "classify", "second", "longer"),
            (5, "code", "classify", "text='second'", "'LONGER'"),
        ])
        self.assertEqual(trace["steps"][0]["system"], "Classify.")
        self.assertEqual(trace["steps"][0]["tokens"], {"input": 0, "output": 0})

    def test_private_and_set_up_functions_are_not_recorded(self):
        names = [s["name"] for s in self.record_tiny(["abc", "def"])["steps"]]
        self.assertNotIn("_shout", names)
        self.assertNotIn("start", names)

    def test_trace_header_and_file(self):
        trace = self.record_tiny(["abc", "def"])
        example = self.root / "patterns" / "tiny" / "example.py"
        self.assertEqual(trace["example_sha256"], hashlib.sha256(example.read_bytes()).hexdigest())
        self.assertEqual((trace["schema"], trace["source"], trace["model"]), (1, "scripted", "scripted"))
        self.assertEqual((trace["stdout"], trace["outcome"]), ("done ABC False\n", "done ABC False"))
        self.assertEqual(json.loads((example.parent / "trace.json").read_text()), trace)

    def test_long_reply_is_truncated_in_the_step(self):
        trace = self.record_tiny(["x" * 2005, "y"])
        self.assertEqual(trace["steps"][0]["output"], "x" * 2000 + "… [truncated 5 chars]")

    def test_tool_call_and_observation_are_recorded_and_the_tool_function_is_not_repeated(self):
        trace = record.record("tools", self.root, FakeToolModel(), source="scripted")
        got = [(s["n"], s["actor"], s["name"], s.get("input"), s["output"]) for s in trace["steps"]]
        self.assertEqual(got, [
            (1, "model", "run", "double 4", "tool calls: double"),
            (2, "tool", "double", '{"n": 4}', "8"),
            (3, "model", "run", "8", "8"),
            (4, "code", "run", None, "'8'"),
        ])
        self.assertEqual(trace["steps"][0]["tokens"], {"input": 7, "output": 3})
        self.assertEqual((trace["model"], trace["source"]), ("fake", "scripted"))

    def test_scripted_tools_file_drives_the_recording(self):
        model = record.scripted_tool_model(self.root, "tools")
        trace = record.record("tools", self.root, model, source="scripted")
        got = [(s["n"], s["actor"], s["name"], s.get("input"), s["output"]) for s in trace["steps"]]
        self.assertEqual(got, [
            (1, "model", "run", "double 4", "tool calls: double"),
            (2, "tool", "double", '{"n": 4}', "8"),
            (3, "model", "run", "8", "8"),
            (4, "code", "run", None, "'8'"),
        ])
        self.assertEqual(trace["model"], "scripted")

    def test_missing_scripted_tools_file_is_a_clear_error(self):
        with self.assertRaisesRegex(SystemExit, "tiny: no scripted_tools.json"):
            record.scripted_tool_model(self.root, "tiny")

    def test_stdout_that_misses_expect_is_refused_and_writes_nothing(self):
        (self.root / "patterns" / "tiny" / "pattern.json").write_text(
            json.dumps({"id": "tiny", "example": {"file": "example.py", "expect": "^never"}}))
        with self.assertRaises(SystemExit):
            self.record_tiny(["abc", "def"])
        self.assertFalse((self.root / "patterns" / "tiny" / "trace.json").exists())


if __name__ == "__main__":
    unittest.main()
