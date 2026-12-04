import json
import unittest

from patterns.exploration import example

WIKI = {
    "a": ("start", ["b", "c"]),
    "b": ("page b", ["a", "d"]),
    "c": ("page c", ["a"]),
    "d": ("page d", ["b"]),
}


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


def step(finding, nxt):
    return json.dumps({"finding": finding, "next": nxt})


class ExplorationTest(unittest.TestCase):
    def explore(self, replies, budget=4):
        fake = FakeComplete(replies)
        return example.explore(fake, WIKI, "goal", "a", budget), fake

    def test_findings_carry_the_page_they_came_from(self):
        result, _ = self.explore([step("fact a", "b"), step(None, "d"), step("fact d", None)])
        self.assertEqual(result["visited"], ["a", "b", "d"])
        self.assertEqual(result["findings"], [{"page": "a", "text": "fact a"}, {"page": "d", "text": "fact d"}])
        self.assertEqual(result["stop"], "done")

    def test_budget_exhausted_stops_before_the_next_page(self):
        result, fake = self.explore([step("x", "b"), step("y", "d")], budget=2)
        self.assertEqual(result["visited"], ["a", "b"])
        self.assertEqual(result["stop"], "budget exhausted")
        self.assertEqual(len(fake.calls), 2)

    def test_visited_page_is_refused_as_a_lead(self):
        result, _ = self.explore([step(None, "b"), step(None, "a")])
        self.assertEqual(result["visited"], ["a", "b"])
        self.assertEqual(result["stop"], "bad lead")

    def test_page_not_linked_from_here_is_refused(self):
        result, _ = self.explore([step(None, "d")])
        self.assertEqual(result["visited"], ["a"])
        self.assertEqual(result["stop"], "bad lead")

    def test_unknown_page_is_refused(self):
        result, _ = self.explore([step(None, "../etc/passwd")])
        self.assertEqual(result["stop"], "bad lead")

    def test_bad_reply_stops_and_keeps_findings_so_far(self):
        result, _ = self.explore([step("fact a", "b"), "no json"])
        self.assertEqual(result["findings"], [{"page": "a", "text": "fact a"}])
        self.assertEqual(result["stop"], "bad reply")

    def test_malformed_steps_are_rejected(self):
        for reply in ["x", '{"finding": 1, "next": null}', '{"finding": "", "next": null}', '{"next": null}', '{"finding": null, "next": ""}']:
            with self.assertRaises(example.StepError, msg=reply):
                example.parse_step(reply)

    def test_prompt_lists_only_unvisited_links(self):
        _, fake = self.explore([step(None, "b"), step(None, None)])
        self.assertIn("Linked pages not yet visited: b, c", fake.calls[0][1])
        self.assertIn("Linked pages not yet visited: d", fake.calls[1][1])

    def test_default_wiki_reaches_the_callers_within_budget(self):
        replies = [step(None, "payments"), step("callers on orders and reports", "orders"), step("orders calls payments", "notifications"),
                   step(None, None)]
        result = example.explore(FakeComplete(replies), example.WIKI, example.GOAL, example.START, example.BUDGET)
        self.assertEqual(result["visited"], ["index", "payments", "orders", "notifications"])
        self.assertEqual(result["stop"], "done")
        self.assertEqual([f["page"] for f in result["findings"]], ["payments", "orders"])


if __name__ == "__main__":
    unittest.main()
