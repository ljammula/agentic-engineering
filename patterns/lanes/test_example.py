import json
import threading
import unittest

from patterns.lanes import example


class ByLane:
    """Answers by the lane named in the prompt, so concurrent calls get the right reply in any order."""

    def __init__(self, replies):
        self.replies = replies
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, system, prompt):
        lane = prompt.split("\n", 1)[0].removeprefix("Lane: ")
        with self.lock:
            self.calls.append((lane, prompt))
        return self.replies[lane]


def files(edits):
    return json.dumps({"files": edits})


GOOD = {
    "frontend": files({"app/settings.js": "export const defaults = { theme: 'light', reduce_motion: false };\n"}),
    "backend": files({"api/settings.py": "DEFAULTS = {'theme': 'light', 'reduce_motion': False}\n"}),
    "docs": files({"docs/settings.md": "# Settings\n\n- theme\n- reduce_motion: off by default\n"}),
}


class LanesTest(unittest.TestCase):
    def test_every_lane_changes_its_own_file(self):
        repo, kept, dropped = example.run(ByLane(GOOD))
        self.assertEqual(kept, sorted(example.REPO))
        self.assertEqual(dropped, [])
        self.assertIn("reduce_motion", repo["api/settings.py"])

    def test_an_edit_to_another_lanes_file_is_dropped_and_reported(self):
        replies = dict(GOOD, docs=files({"docs/settings.md": "# Settings\n", "app/settings.js": "hijacked"}))
        repo, kept, dropped = example.run(ByLane(replies))
        self.assertEqual(dropped, ["docs -> app/settings.js"])
        self.assertIn("reduce_motion", repo["app/settings.js"])

    def test_each_lane_sees_the_contract_and_only_its_own_files(self):
        fake = ByLane(GOOD)
        example.run(fake)
        prompts = dict(fake.calls)
        self.assertIn(example.CONTRACT, prompts["backend"])
        self.assertIn("api/settings.py", prompts["backend"])
        self.assertNotIn("app/settings.js", prompts["backend"])

    def test_a_file_in_two_lanes_or_none_stops_before_any_call(self):
        fake = ByLane(GOOD)
        with self.assertRaises(example.LaneConflict):
            example.run(fake, lanes=dict(example.LANES, shared=("app/", "api/")))
        with self.assertRaises(example.LaneConflict):
            example.run(fake, repo=dict(example.REPO, **{"README.md": "x"}))
        self.assertEqual(fake.calls, [])

    def test_an_unreadable_reply_changes_nothing(self):
        repo, kept, _ = example.run(ByLane(dict(GOOD, docs="I updated the docs.")))
        self.assertEqual(repo["docs/settings.md"], example.REPO["docs/settings.md"])
        self.assertNotIn("docs/settings.md", kept)


if __name__ == "__main__":
    unittest.main()
