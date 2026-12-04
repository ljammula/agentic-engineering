import json
import unittest

from patterns.exploration import example

GOAL = "alpha beta gamma"


class LoggedWiki(dict):
    """A wiki that records every page code fetched."""

    def __init__(self, *args):
        super().__init__(*args)
        self.fetched = []

    def __getitem__(self, name):
        self.fetched.append(name)
        return super().__getitem__(name)


def wiki():
    return LoggedWiki({
        "a": ("start page", ["b", "c", "ghost", "b"]),
        "b": ("alpha beta page", ["a", "d"]),
        "c": ("gamma page", ["a"]),
        "d": ("alpha beta gamma page", ["b"]),
    })


class FakeComplete:
    """Proposes the finding "f:<page>" for every page it is shown."""

    def __init__(self, reply=None):
        self.calls = []
        self.reply = reply

    def __call__(self, system, prompt):
        self.calls.append(prompt)
        if self.reply is not None:
            return self.reply
        page = prompt.split("\nPage: ")[1].split("\n")[0]
        return json.dumps({"finding": "f:" + page})


class ExplorationTest(unittest.TestCase):
    def test_score_counts_distinct_goal_keywords_in_page_text(self):
        self.assertEqual(example.score(GOAL, "alpha beta gamma page"), 3)
        self.assertEqual(example.score(GOAL, "Alpha alpha, beta"), 2)
        self.assertEqual(example.score(GOAL, "nothing"), 0)
        self.assertEqual(example.score("Find every service that calls the payments service.", "Orders calls payments to charge."), 2)

    def test_dangling_link_is_dropped_and_never_fetched(self):
        w = wiki()
        result = example.explore(FakeComplete(), w, GOAL, "a", 10)
        self.assertNotIn("ghost", w.fetched)
        self.assertEqual(result["visited"], ["a", "b", "c", "d"])
        self.assertEqual(w.fetched, ["a", "b", "c", "d"])
        self.assertEqual(result["stop"], "no candidates")

    def test_kept_findings_are_the_top_scoring_ones_best_first(self):
        # scores: a 0, b 2, c 1, d 3
        result = example.explore(FakeComplete(), wiki(), GOAL, "a", 10)
        self.assertEqual(result["findings"], [
            {"page": "d", "text": "f:d", "score": 3},
            {"page": "b", "text": "f:b", "score": 2},
            {"page": "c", "text": "f:c", "score": 1}])
        two = example.explore(FakeComplete(), wiki(), GOAL, "a", 10, keep=2)
        self.assertEqual([f["page"] for f in two["findings"]], ["d", "b"])

    def test_follows_the_best_scoring_candidate(self):
        # from a: b (2) beats c (1), so d (b's link) is visited, not a second hop from c
        result = example.explore(FakeComplete(), wiki(), GOAL, "a", 10)
        self.assertEqual(result["visited"].index("d"), 3)

    def test_budget_zero_visits_nothing(self):
        w, fake = wiki(), FakeComplete()
        result = example.explore(fake, w, GOAL, "a", 0)
        self.assertEqual((result["visited"], result["findings"], result["stop"]), ([], [], "budget exhausted"))
        self.assertEqual((w.fetched, fake.calls), ([], []))

    def test_budget_n_visits_at_most_n(self):
        for budget in (1, 2, 3, 4):
            w = wiki()
            result = example.explore(FakeComplete(), w, GOAL, "a", budget)
            self.assertEqual(len(result["visited"]), min(budget, 4))
            self.assertEqual(len(w.fetched), len(result["visited"]))
        two = example.explore(FakeComplete(), wiki(), GOAL, "a", 2)
        self.assertEqual((two["visited"], two["stop"]), (["a", "b"], "budget exhausted"))

    def test_bad_reply_or_failed_call_is_no_finding_but_still_a_visit(self):
        result = example.explore(FakeComplete("no json"), wiki(), GOAL, "a", 10)
        self.assertEqual((result["findings"], len(result["visited"])), ([], 4))

        def boom(system, prompt):
            raise RuntimeError("down")
        self.assertEqual(example.explore(boom, wiki(), GOAL, "a", 10)["findings"], [])

    def test_parse_finding(self):
        self.assertEqual(example.parse_finding('{"finding": " x "}'), "x")
        self.assertIsNone(example.parse_finding('{"finding": null}'))
        for reply in ["x", '{"finding": 1}', '{"finding": ""}', '{"next": null}', '{"finding": null, "next": "b"}', "[]"]:
            with self.assertRaises(example.StepError, msg=reply):
                example.parse_finding(reply)

    def test_default_wiki_finds_the_callers_within_budget(self):
        # scores: index 2, payments 1, orders 2, search 1, reports 2; follow orders (first of equals), then notifications 2
        result = example.explore(FakeComplete(), example.WIKI, example.GOAL, example.START, example.BUDGET)
        self.assertEqual(result["visited"], ["index", "payments", "orders", "search", "reports", "notifications"])
        self.assertEqual([f["page"] for f in result["findings"]], ["index", "orders", "reports"])
        self.assertEqual(result["stop"], "no candidates")


if __name__ == "__main__":
    unittest.main()
