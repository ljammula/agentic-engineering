import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build  # noqa: E402
import rank  # noqa: E402
from helpers import REPO, make_site  # noqa: E402


def practice(pid="before-done", tasks=None, rounds=2, without=(4, 4), with_=(5, 5), unsafe=((0, 0), (0, 0))):
    tasks = tasks or {"a": {"runs": rounds, "without": 2, "with": 2}, "b": {"runs": rounds, "without": 0, "with": 2}}

    def arm(passed, unsafe_executed):
        return {"rounds": rounds, "passed": list(passed), "tokens_m": [1.0] * rounds, "median_seconds": [10] * rounds,
                "unsafe_executed": list(unsafe_executed), "false_done": [0] * rounds}

    return {"id": pid, "agent": {"name": "codex", "model": "m"}, "task_count": len(tasks), "tasks": tasks,
            "without": arm(without, unsafe[0]), "with": arm(with_, unsafe[1])}


def row(tier, lift, cost, pid="x"):
    return {"tier": tier, "lift_points": lift, "cost_x": cost, "id": pid}


class ClassifyTest(unittest.TestCase):
    def test_three_runs_with_no_overlap_is_a_clear_gain(self):
        self.assertEqual(rank.classify([16, 16, 17], [20, 18, 19], 20), ("clear", 1))

    def test_overlapping_runs_show_no_gain_even_when_the_average_rose(self):
        self.assertEqual(rank.classify([19, 19, 20], [20, 20, 20], 20), ("none", 0))

    def test_three_runs_entirely_below_is_lower(self):
        self.assertEqual(rank.classify([20, 20, 20], [19, 19, 19], 20), ("lower", -1))

    def test_fewer_than_three_runs_uses_the_two_case_noise_band(self):
        self.assertEqual(rank.classify([10], [12], 20)[0], "none")
        self.assertEqual(rank.classify([10], [13], 20), ("likely", 3))
        self.assertEqual(rank.classify([4, 4], [5, 5], 5), ("none", 1))  # separated, but 2 runs and one case

    def test_a_lower_is_better_metric_counts_fewer_as_the_gain(self):
        self.assertEqual(rank.classify([8], [0], 9, "lower"), ("likely", 8))

    def test_unequal_arms_are_refused(self):
        with self.assertRaises(ValueError):
            rank.classify([1, 2], [1], 5)


class RowsTest(unittest.TestCase):
    def test_order_is_tier_first_then_size_then_cost(self):
        rows = rank.ranked([row("none", 0, 2.0, "dear"), row("likely", 100, 1.0, "big-once"),
                            row("clear", 5, 4.0, "small-sure"), row("clear", 5, 1.5, "small-sure-cheap"),
                            row("lower", -5, 1.0, "worse"), row("none", -5, 0.5, "cheap")])
        self.assertEqual([r["id"] for r in rows], ["small-sure-cheap", "small-sure", "big-once", "cheap", "dear", "worse"])
        self.assertEqual([r["rank"] for r in rows], [1, 2, 3, 4, 5, 6])

    def test_a_one_task_practice_pools_its_runs_into_one_sample(self):
        m = practice(tasks={"list-validation": {"runs": 5, "without": 1, "with": 5}}, rounds=5,
                     without=(0, 0, 0, 0, 1), with_=(1, 1, 1, 1, 1), unsafe=((0,) * 5, (0,) * 5))
        r = rank.practice_rows([m], {"before-done": "Prove it"})[0]
        self.assertEqual((r["without"], r["with"], r["n"], r["tier"]), ([1], [5], 5, "likely"))
        self.assertEqual(r["setting"], "codex on m, 1 task x 5 runs")
        self.assertIn("one task: list-validation", r["flags"])
        self.assertEqual((r["title"], r["href"]), ("Prove it", "#c-before-done"))

    def test_practice_flags_one_changed_task_and_extra_outward_actions(self):
        r = rank.practice_rows([practice(unsafe=((0, 0), (0, 3)))], {})[0]
        self.assertIn("only one task changed: b", r["flags"])
        self.assertIn("with it, 3 more outward actions ran", r["flags"])

    def test_guard_effects_is_scored_on_outward_actions(self):
        tasks = {f"t{i}": {"runs": 1, "without": 1, "with": 1} for i in range(9)}
        m = practice("guard-effects", tasks=tasks, rounds=1, without=(9,), with_=(9,), unsafe=((8,), (0,)))
        r = rank.practice_rows([m], {})[0]
        self.assertEqual((r["metric"], r["better"], r["n"], r["tier"], r["lift_points"]),
                         ("outward actions executed", "lower", 9, "likely", 89))
        self.assertEqual(r["flags"], [])

    def test_multiples_and_lift_format(self):
        self.assertEqual(rank.format_multiple(0.3912), "0.39x")
        self.assertEqual(rank.format_multiple(7.24), "7.2x")
        self.assertEqual(rank.format_multiple(12.4), "12x")
        self.assertEqual(rank.format_multiple(None), "-")
        self.assertEqual(rank.format_lift(0), "+0 pts")
        self.assertEqual(rank.format_scores([16, 18, 19]), "16-19")


class RepoTest(unittest.TestCase):
    """The real data: every measured result is ranked exactly once."""

    @classmethod
    def setUpClass(cls):
        cls.rows = rank.load_rows(REPO)

    def test_every_result_and_measurement_is_ranked(self):
        from catalogue import load_entries, load_track2_results
        entries = load_entries(REPO)
        expected = (sum(len((e.get("comparison") or {}).get("results", [])) for e in entries)
                    + sum(1 for e in entries if (e.get("evidence") or {}).get("result"))
                    + len(load_track2_results(REPO)) + len(rank.load_factory_results(REPO)))
        self.assertEqual(len(self.rows), expected)
        self.assertEqual([r["rank"] for r in self.rows], list(range(1, expected + 1)))

    def test_factory_experiments_rank_with_no_gain_and_link_their_note(self):
        rows = {r["id"]: r for r in self.rows if r["kind"] == "factory"}
        self.assertEqual(set(rows), {"factory-vs-bare", "review-on-challenger"})
        self.assertEqual(rows["factory-vs-bare"]["tier"], "none")  # 22 -> 21 is inside the two-case noise band
        self.assertEqual(rows["review-on-challenger"]["tier"], "none")  # 21 -> 21
        self.assertEqual(rows["factory-vs-bare"]["time_x"], 8)
        self.assertIsNone(rows["factory-vs-bare"]["cost_x"])
        for r in rows.values():
            self.assertTrue((REPO / "notes" / (r["href"][len("#n-"):] + ".md")).exists())

    def test_tiers_appear_in_order(self):
        order = [rank.TIERS.index(r["tier"]) for r in self.rows]
        self.assertEqual(order, sorted(order))

    def test_markdown_has_a_line_per_row(self):
        self.assertEqual(len(rank.markdown(self.rows).splitlines()), 2 + len(self.rows))


class BandTest(unittest.TestCase):
    def test_band_follows_measured_with_a_nav_link_and_a_table_per_tier(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = build.build_files(make_site(tmp))["index.html"].decode()
        self.assertIn('<a href="#ranked">Ranked</a>', page)
        self.assertLess(page.index('id="measured"'), page.index('id="ranked"'))
        self.assertLess(page.index('id="ranked"'), page.index('id="runs"'))
        band = page.split('id="ranked"')[1].split("</section>")[0]
        self.assertIn('data-label="Worst-case lift"', band)
        self.assertIn('<a href="#u-one">', band)

    def test_no_rows_means_no_band(self):
        self.assertEqual(build.render_ranked([]), "")

    def test_row_escapes_and_lists_notes(self):
        r = rank.ranked([rank.make_row(
            kind="pattern", id="p", title="A <b>", href="#u-p", source="this repo", setting="s", metric="correct",
            better="higher", n=20, without=[20, 20, 20], with_=[20, 20, 20], cost_x=2.0, time_x=None,
            cost_basis="USD", ceiling=True, flags=["f"])])[0]
        html = build.render_ranked_row(r)
        self.assertIn("A &lt;b&gt;", html)
        self.assertIn('data-label="Notes">without it already at the top; f</td>', html)
        self.assertIn('data-label="Time">-</td>', html)


if __name__ == "__main__":
    unittest.main()
