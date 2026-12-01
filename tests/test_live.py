import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import live  # noqa: E402


class FakeRunner:
    """Returns a canned Outcome per example file name; records the argv it was given."""

    def __init__(self, outcomes):
        self.outcomes = outcomes
        self.calls = []

    def __call__(self, argv, timeout_s):
        self.calls.append((argv, timeout_s))
        return self.outcomes[Path(argv[1]).parent.name]


def ok(stdout):
    return live.Outcome(stdout, "", 0)


class LiveTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for pid, expect, tools in (("alpha", "forty-two", False), ("beta", "ok", False), ("tools", "ok", True)):
            folder = self.root / "patterns" / pid
            folder.mkdir(parents=True)
            (folder / "example.py").write_text("")
            spec = {"file": "example.py", "run": "x", "expect": expect}
            (folder / "pattern.json").write_text(json.dumps({"id": pid, "requires_tools": tools, "example": spec}))
        bare = self.root / "patterns" / "bare"
        bare.mkdir()
        (bare / "pattern.json").write_text(json.dumps({"id": "bare", "requires_tools": False}))

    def tearDown(self):
        self._tmp.cleanup()

    def run_live(self, outcomes, only=None, log=None):
        runner, out = FakeRunner(outcomes), io.StringIO()
        code = live.run_all(self.root, runner, only, out, log)
        return code, out.getvalue(), runner

    def test_pass_fail_and_skip_lines_and_exit_status(self):
        code, text, runner = self.run_live({
            "alpha": ok("The answer is Forty-Two."),
            "beta": ok("nothing useful here"),
            "tools": ok("SKIP: tool_use needs a tool-calling model (AE_MODEL=openai:<model>)\n"),
        })
        lines = text.splitlines()
        self.assertEqual(lines[0], "PASS alpha (0s)")
        self.assertEqual(lines[1], "FAIL beta (0s)")
        self.assertEqual(lines[2], "    exit 0 stdout: 'nothing useful here'")
        self.assertEqual(lines[3], "    stderr: ''")
        self.assertEqual(lines[4], "SKIP tools (0s)")
        self.assertEqual(code, 1)
        self.assertEqual([c[1] for c in runner.calls], [600, 600, 600])
        self.assertEqual(runner.calls[0][0][0], sys.executable)

    def test_all_pass_exits_zero_and_only_limits_the_run(self):
        code, text, runner = self.run_live({"alpha": ok("forty-two")}, only="alpha")
        self.assertEqual((code, text), (0, "PASS alpha (0s)\n"))
        self.assertEqual(len(runner.calls), 1)

    def test_skip_text_from_a_pattern_without_tools_is_a_fail(self):
        code, text, _ = self.run_live({"alpha": ok("SKIP: whatever")}, only="alpha")
        self.assertEqual(code, 1)
        self.assertTrue(text.startswith("FAIL alpha"))

    def test_non_zero_exit_fails_even_when_stdout_matches(self):
        code, text, _ = self.run_live({"alpha": live.Outcome("forty-two", "Traceback", 1)}, only="alpha")
        self.assertEqual(code, 1)
        self.assertIn("stderr: 'Traceback'", text)

    def test_failure_output_is_cut_to_400_chars(self):
        _, text, _ = self.run_live({"alpha": ok("x" * 1000)}, only="alpha")
        self.assertEqual(text.splitlines()[1], "    exit 0 stdout: " + repr("x" * 400))

    def test_unknown_pattern_is_an_error(self):
        code, text, runner = self.run_live({}, only="nope")
        self.assertEqual((code, runner.calls), (1, []))
        self.assertIn("no example to run for nope", text)

    def test_log_file_is_written_only_when_asked(self):
        log = self.root / "run.log"
        self.run_live({"alpha": ok("forty-two")}, only="alpha", log=str(log))
        self.assertIn("=== alpha PASS\n--- stdout\nforty-two\n", log.read_text())
        self.assertFalse((self.root / "other.log").exists())


if __name__ == "__main__":
    unittest.main()
