import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import explain  # noqa: E402


def words(n):
    return " ".join(["w"] * n)


def make_entry(**over):
    """summary + problem = 130 words (1.0 min), flow = 65 (0.5), cost + use_when = 130 (1.0)."""
    entry = {
        "id": "demo", "title": "Demo pattern", "canonical": "Demo canonical", "aliases": ["Demo alias"],
        "summary": words(65), "problem": words(65), "flow": [words(30), words(35)],
        "cost": words(65), "use_when": words(65), "not_for": "", "confused_with": [{"id": "other", "difference": ""}],
        "checks": [{}, {}], "pitch": {"prompt": "Say it.", "rubric": ["first point", "second point"]},
        "references": [{"title": "Ref A", "url": "https://example.org/a", "kind": "post", "year": 2024}],
        "example": None, "comparison": None, "evidence": None,
    }
    entry.update(over)
    return entry


class WalkthroughTest(unittest.TestCase):
    def test_minutes_without_example_or_result(self):
        # spoken 1.0 + 0.5 + 1.0, two checks at 0.75 = 1.5, pitch 1
        self.assertEqual(explain.explain_minutes(make_entry()), 5.0)

    def test_example_adds_three_minutes(self):
        self.assertEqual(explain.explain_minutes(make_entry(example={"file": "x"})), 8.0)

    def test_result_or_comparison_adds_one_minute_once(self):
        result = {"state": "measured", "result": {"verdict": "win"}}
        with_result = explain.explain_minutes(make_entry(evidence=result))
        both = explain.explain_minutes(make_entry(evidence=result, comparison={"results": [{}]}))
        self.assertEqual((with_result, both), (6.0, 6.0))
        self.assertEqual(explain.explain_minutes(make_entry(comparison={"results": [{}]})), 6.0)
        self.assertEqual(explain.explain_minutes(make_entry(comparison={"results": []})), 5.0)

    def test_scenario_words_count_as_spoken(self):
        scenario = {"scenario": {"example": "x", "text": words(65)}}
        entry = make_entry(evidence=scenario)
        self.assertEqual(explain.spoken_words(entry), 325 + 65)
        self.assertEqual(explain.walkthrough(entry)[0]["minutes"], 1.5)

    def test_absent_sections_are_omitted_and_steps_sum_to_total(self):
        entry = make_entry(checks=[], pitch=None)
        steps = explain.walkthrough(entry)
        self.assertEqual([s["title"] for s in steps], [
            "Read the problem and the summary", "Follow the flow",
            "Weigh cost, use when, not for and what it is confused with"])
        self.assertEqual([s["minutes"] for s in steps], [1.0, 0.5, 1.0])
        self.assertEqual(explain.explain_minutes(entry), 2.5)

    def test_steps_are_rounded_to_half_minutes_and_total_is_their_sum(self):
        entry = make_entry(summary=words(40), problem=words(40), checks=[{}])  # 80 words = 0.62 min -> 0.5
        steps = explain.walkthrough(entry)
        self.assertEqual(steps[0]["minutes"], 0.5)
        self.assertIn({"title": "Check yourself", "minutes": 1.0}, steps)  # 0.75 -> 1.0
        self.assertEqual(explain.explain_minutes(entry), sum(s["minutes"] for s in steps))
        self.assertEqual(explain.explain_minutes(entry), 0.5 + 0.5 + 1.0 + 1.0 + 1.0)

    def test_steps_come_in_the_lesson_order(self):
        entry = make_entry(example={"file": "x"}, comparison={"results": [{}]})
        self.assertEqual([s["title"] for s in explain.walkthrough(entry)], [
            "Read the problem and the summary", "Follow the flow", "Check yourself",
            "Read the measured result and the with-and-without comparison",
            "Weigh cost, use when, not for and what it is confused with", "Explain it in 60 seconds",
            "Walk the key part of the example"])


class LearnPromptTest(unittest.TestCase):
    def test_prompt_has_every_fact_and_url(self):
        entry = make_entry(summary="Sum text", problem="Problem text", cost="Cost text", use_when="Use text",
                           not_for="Not text", flow=["a --> b"],
                           confused_with=[{"id": "other", "difference": "Differs here"}])
        prompt = explain.learn_prompt(entry)
        for fact in ("You are a tutor", "ask my level", "check I understood", "references listed", "explain the pattern in 60 seconds",
                     "example scenario", "Demo pattern", "Demo canonical", "Demo alias", "Sum text", "Problem text", "a --> b",
                     "Cost text", "Use text", "Not text", "other: Differs here", "first point", "second point",
                     "Ref A (post, 2024): https://example.org/a"):
            self.assertIn(fact, prompt)

    def test_prompt_is_deterministic(self):
        self.assertEqual(explain.learn_prompt(make_entry()), explain.learn_prompt(make_entry()))

    def test_empty_aliases_and_confused_with_leave_no_heading(self):
        prompt = explain.learn_prompt(make_entry(aliases=[], confused_with=[]))
        self.assertNotIn("Also called", prompt)
        self.assertNotIn("Easily confused", prompt)
        self.assertNotIn("None", prompt)

    def test_missing_pitch_and_use_when_leave_no_heading_or_none(self):
        prompt = explain.learn_prompt(make_entry(pitch=None, use_when=None))
        self.assertNotIn("By the end", prompt)
        self.assertNotIn("Use it when", prompt)
        self.assertNotIn("None", prompt)


if __name__ == "__main__":
    unittest.main()
