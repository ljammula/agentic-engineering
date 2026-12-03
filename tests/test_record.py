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


class CallOnlyToolModel:
    """One turn that calls tool `t`, and nothing after it."""

    def complete_tools(self, messages, tools, timeout_s=180.0):
        call = ToolCall("c1", "t", {})
        return ToolTurn("", [call], {"role": "assistant", "content": None}, "fake")


class RecordTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        shutil.copytree(FIXTURE / "patterns", self.root / "patterns")

    def tearDown(self):
        self._tmp.cleanup()

    def record_tiny(self, answers):
        return record.record("tiny", self.root, record.model_layer.ScriptedModel(answers))

    def test_a_reply_that_trips_the_leak_check_is_not_written(self):
        with self.assertRaises(SystemExit) as caught:
            self.record_tiny(["0xDEADBEEF12", "b"])
        self.assertIn("trace not written", str(caught.exception))
        self.assertFalse((self.root / "patterns" / "tiny" / "trace.json").exists())

    def test_a_label_writes_an_extra_run_beside_the_primary(self):
        folder = self.root / "patterns" / "tiny"
        trace = record.record("tiny", self.root, record.model_layer.ScriptedModel(["abc", "def"]), label="codex-gpt-6-luna")
        self.assertEqual(json.loads((folder / "trace-codex-gpt-6-luna.json").read_text()), trace)
        self.assertFalse((folder / "trace.json").exists())

    def test_trace_from_counts_code_steps_before_the_first_model_call(self):
        folder = self.root / "patterns" / "early"
        folder.mkdir()
        (folder / "example.py").write_text(
            "import model\n\n\ndef read():\n    return 'r'\n\n\ndef run():\n    read()\n"
            "    return model.model_from_env().complete(model.Request(system='s', prompt='p')).text\n\n\n"
            "if __name__ == '__main__':\n    print('out', run())\n")
        spec = {"file": "example.py", "expect": "^out"}
        for extra, expected in (({}, [("model", "run"), ("code", "run")]),
                                ({"trace_from": "run"}, [("code", "read"), ("model", "run"), ("code", "run")])):
            (folder / "pattern.json").write_text(json.dumps({"id": "early", "example": dict(spec, **extra)}))
            trace = record.record("early", self.root, record.model_layer.ScriptedModel(["ok"]), source="scripted")
            self.assertEqual([(s["actor"], s["name"]) for s in trace["steps"]], expected)

    def test_a_bad_label_is_refused_before_anything_runs(self):
        for bad in ("Bad", "a_b", "../x", "", "--scripted-tools", "-x"):
            with self.assertRaises(SystemExit) as caught:
                record.record("tiny", self.root, record.model_layer.ScriptedModel([]), label=bad)
            self.assertIn("--label must match", str(caught.exception))

    def test_parse_args_reads_the_label_and_flags(self):
        self.assertEqual(record.parse_args(["p"]), ("p", False, None))
        self.assertEqual(record.parse_args(["p", "--scripted-tools", "--label", "x-1"]), ("p", True, "x-1"))
        for argv in ([], ["p", "--label"], ["p", "q"]):
            with self.assertRaises(SystemExit):
                record.parse_args(argv)
        self.assertEqual(record.trace_file_name("x-1"), "trace-x-1.json")
        self.assertEqual(record.trace_file_name(), "trace.json")

    def test_compact_steps_skips_named_helpers_and_folds_repeated_calls(self):
        items = [
            {"n": 1, "actor": "model", "name": "run", "output": "a"},
            {"n": 2, "actor": "code", "name": "words", "output": "1"},
            {"n": 3, "actor": "code", "name": "check", "output": "x"},
            {"n": 4, "actor": "code", "name": "check", "output": "y"},
            {"n": 5, "actor": "code", "name": "check", "output": "z"},
            {"n": 6, "actor": "model", "name": "run", "output": "b"},
            {"n": 7, "actor": "model", "name": "run", "output": "c"},
        ]
        self.assertEqual(record.compact_steps(items, ("words",)), [
            {"n": 1, "actor": "model", "name": "run", "output": "a"},
            {"n": 2, "actor": "code", "name": "check", "output": "z", "note": "called 3 times"},
            {"n": 3, "actor": "model", "name": "run", "output": "b"},
            {"n": 4, "actor": "model", "name": "run", "output": "c"},
        ])

    def test_truncate_marks_the_cut_and_leaves_short_text(self):
        self.assertEqual(record.truncate("a" * 40, 30), "a" * 8 + "… [truncated 32 chars]")
        self.assertLessEqual(len(record.truncate("a" * 2005, 2000)), 2000)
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
        self.assertEqual(trace["steps"][0]["output"], "x" * 1976 + "… [truncated 29 chars]")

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

    def test_scripted_tools_object_form_also_answers_plain_calls_in_order(self):
        path = self.root / "patterns" / "tools" / "scripted_tools.json"
        path.write_text(json.dumps({"turns": [{"text": "done", "calls": []}], "replies": ["one", "two"]}))
        model = record.scripted_tool_model(self.root, "tools")
        request = record.model_layer.Request(system="s", prompt="p")
        self.assertEqual([model.complete(request).text, model.complete(request).text], ["one", "two"])
        with self.assertRaisesRegex(record.model_layer.ModelError, "no plain reply left"):
            model.complete(request)
        self.assertEqual(model.complete_tools([], []).text, "done")

    def test_missing_scripted_tools_file_is_a_clear_error(self):
        with self.assertRaisesRegex(SystemExit, "tiny: no scripted_tools.json"):
            record.scripted_tool_model(self.root, "tiny")

    def steps_of(self, pid, inner, **kwargs):
        trace = record.record(pid, self.root, inner, source="scripted", **kwargs)
        return [(s["n"], s["actor"], s["name"], s.get("input"), s.get("output"), s.get("note")) for s in trace["steps"]]

    def test_function_that_raises_is_noted_and_has_no_output(self):
        got = self.steps_of("raiser", record.model_layer.ScriptedModel(["r"]))
        self.assertEqual(got, [
            (1, "model", "fails", "p", "r", None),
            (2, "code", "fails", None, None, "raised"),
            (3, "code", "swallow", None, "None", None),
        ])

    def test_objects_and_paths_render_as_type_names_only(self):
        got = self.steps_of("leaky", record.model_layer.ScriptedModel(["r"]))
        path_type = type(Path("/x")).__name__
        self.assertEqual(got[2], (3, "code", "where", "n=3", f"[<{path_type}>, <Thing>, 3, {{'k': (1, 2)}}]", None))

    def test_render_allows_only_plain_values(self):
        self.assertEqual(record.render({"a": [1, (2.5, None)], "b": True}), "{'a': [1, (2.5, None)], 'b': True}")
        self.assertEqual(record.render(("x",)), "('x',)")
        self.assertEqual(record.render(object()), "<object>")
        self.assertEqual(record.render([[[[[1]]]]]), "[[[[<list>]]]]")
        self.assertFalse(record.is_plain(Path("/x")))

    def test_model_calls_from_worker_threads_get_unique_contiguous_numbers_and_names(self):
        trace = record.record("threads", self.root, record.model_layer.ScriptedModel(list("wxyz")), source="scripted")
        steps = trace["steps"]
        self.assertEqual([s["n"] for s in steps], list(range(1, 10)))
        self.assertEqual([s["name"] for s in steps if s["actor"] == "model"], ["classify"] * 4)
        self.assertEqual(sorted(s["output"] for s in steps if s["actor"] == "model"), list("wxyz"))
        self.assertEqual(sorted(s["name"] for s in steps if s["actor"] == "code"), ["classify"] * 4 + ["run"])

    def test_example_that_stops_after_a_tool_turn_still_records_its_return(self):
        got = self.steps_of("capped", CallOnlyToolModel())
        self.assertEqual([(a, b, o) for _, a, b, _, o, _ in got], [
            ("model", "run", "tool calls: t"), ("tool", "t", None), ("code", "run", "'stopped'")])

    def test_example_that_raises_leaves_process_state_as_before(self):
        modules, search_path, argv = set(sys.modules), list(sys.path), list(sys.argv)
        from_env = record.model_layer.model_from_env
        path = str(self.root / "patterns" / "boom" / "example.py")
        with self.assertRaises(RuntimeError):
            record.run_example(path, record.Steps(), record.model_layer.ScriptedModel([]))
        self.assertEqual((set(sys.modules), sys.path, sys.argv), (modules, search_path, argv))
        self.assertIs(record.model_layer.model_from_env, from_env)
        self.assertEqual([sys.monitoring.get_tool(i) for i in range(6)].count(record.MONITOR_NAME), 0)

    def test_stdout_that_misses_expect_is_refused_and_writes_nothing(self):
        (self.root / "patterns" / "tiny" / "pattern.json").write_text(
            json.dumps({"id": "tiny", "example": {"file": "example.py", "expect": "^never"}}))
        with self.assertRaises(SystemExit):
            self.record_tiny(["abc", "def"])
        self.assertFalse((self.root / "patterns" / "tiny" / "trace.json").exists())


if __name__ == "__main__":
    unittest.main()
