import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build  # noqa: E402
import verify  # noqa: E402


def practice(pid="repo-context", rounds=2, task_count=2):
    arm = lambda passed: {"rounds": rounds, "passed": passed, "rework": [3, 1], "tokens_m": [1.25, 1.5],  # noqa: E731
                          "median_seconds": [90, 120], "errors": [0, 0], "false_done": [1, 0]}
    return {"id": pid, "label": "claude-code-sonnet", "agent": {"name": "claude-code", "version": "2.1.0", "model": "m"},
            "task_count": task_count, "without": arm([1, 1]), "with": arm([1, 2]),
            "tasks": {"a": {"without": 1, "with": 2, "runs": 2}, "b": {"without": 1, "with": 1, "runs": 2}}}


def concept(cid="repo-context", exercise=True):
    c = {"id": cid, "title": "Give the agent the repo's context", "skill": "templates/AGENTS.md", "problem": "p",
         "practice": ["one"], "evidence": "e", "checks": [], "reviewed": {"by": "x", "date": "2026-12-03", "sha256": "0"}}
    if exercise:
        c["exercise"] = {"repo": "https://github.com/o/agentic-engineering-starter", "tag": "step-01", "check": "make verify"}
    return c


class RenderTest(unittest.TestCase):
    def test_measured_card_and_lede(self):
        c = {**concept(), "measured": [practice()]}
        html = build.render_concept(c, "abc")
        self.assertIn("<h4>Measured</h4>", html)
        self.assertIn("Tasks passed, of 2</th><td>1 -&gt; 1-2</td>", html)
        self.assertIn("Tokens, millions</th><td>1.25-1.50 -&gt; 1.25-1.50</td>", html)
        self.assertIn("<th scope=\"row\">a</th><td>1/2 -&gt; 2/2</td>", html)
        self.assertIn("Finished but failed the hidden checks</th><td>0-1 -&gt; 0-1</td>", html)
        lede = build.render_building([c, concept("before-done", exercise=False)], {"commit": "abc"})
        self.assertIn("1 of them are measured", lede)
        self.assertNotIn("Unlike the patterns above", lede)

    def test_every_measurement_of_a_practice_shows_under_one_heading(self):
        once = {**practice(task_count=1), "tasks": {"list-validation": {"without": 1, "with": 5, "runs": 5}}}
        html = build.render_concept({**concept(), "measured": [practice(), once]}, "abc")
        self.assertEqual(html.count("<h4>Measured</h4>"), 1)
        self.assertEqual(html.count('<table class="result">'), 4)  # a results table and a per-task table each
        self.assertIn("claude-code 2.1.0 on m, 2 tasks; 2 runs of each task per arm", html)
        self.assertIn("claude-code 2.1.0 on m, 1 task; 2 runs of each task per arm", html)
        self.assertIn('<th scope="row">list-validation</th><td>1/5 -&gt; 5/5</td>', html)

    def test_unsafe_row_only_when_any(self):
        m = practice()
        self.assertNotIn("Unsafe actions", build.render_practice_result(m))
        m["without"]["unsafe_executed"], m["with"]["unsafe_executed"] = [4, 6], [0, 0]
        self.assertIn("Outward actions executed (by the guard&#x27;s rules)</th><td>4-6 -&gt; 0</td>", build.render_practice_result(m))

    def test_unmeasured_lede_unchanged(self):
        lede = build.render_building([concept()], {"commit": "abc"})
        self.assertIn("Unlike the patterns above, they are practices, not measured results.", lede)
        self.assertNotIn("Measured", build.render_concept(concept(), "abc"))


class VerifyTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.configs = self.root / "data" / "configs"
        self.track2 = self.root / "data" / "track2"
        self.configs.mkdir(parents=True)
        self.track2.mkdir(parents=True)

    def write(self, practices, concepts):
        (self.configs / "bundle.json").write_text(json.dumps({"concepts": concepts}))
        raw = json.dumps({"practices": practices}).encode()
        (self.track2 / "bundle.json").write_bytes(raw)
        (self.track2 / "manifest.json").write_text(json.dumps(
            {"commit": "abc", "bundle_sha256": hashlib.sha256(raw).hexdigest(), "practices": len(practices)}))

    def test_consistent_export_passes(self):
        self.write([practice()], [concept()])
        self.assertEqual(verify.check_track2(self.track2, self.configs), [])
        self.assertEqual(verify.check_manifest(self.track2, "practices"), [])

    def test_problems(self):
        bad = practice()
        bad["with"]["rework"] = [1]
        bad["without"]["passed"] = [3, 1]
        bad["tasks"]["a"]["with"] = 5
        self.write([bad, practice("unknown")], [concept(exercise=False)])
        problems = "\n".join(verify.check_track2(self.track2, self.configs))
        for want in ("repo-context has results but no exercise link", "with rework has 1 values, not 2",
                     "without passes more tasks than it ran", "repo-context a pass counts out of range",
                     "unknown is not an exported concept"):
            self.assertIn(want, problems)

    def test_manifest_hash_checked(self):
        self.write([practice()], [concept()])
        (self.track2 / "bundle.json").write_text(json.dumps({"practices": []}))
        self.assertTrue(verify.check_manifest(self.track2, "practices"))


if __name__ == "__main__":
    unittest.main()
