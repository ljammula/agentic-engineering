import json
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
from helpers import GOOD_CHECKS, add_configs, add_note, edit_configs, edit_json, make_site  # noqa: E402


class BuildTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = make_site(self._tmp.name)
        build.write(self.root)

    def tearDown(self):
        self._tmp.cleanup()

    def test_fresh_build_is_not_stale(self):
        self.assertEqual(build.stale(self.root), [])

    def test_page_script_renders_summary_and_use_when_as_text(self):
        app = (self.root / "docs" / "app.js").read_text()
        self.assertIn('h("p", { class: "unit-summary", text: u.summary })', app)
        self.assertIn('section("Use it when", para(u.use_when))', app)
        self.assertLess(app.index("u.summary"), app.index('class: "badges"') + 400)
        self.assertNotIn("innerHTML", app)

    def test_check_names_a_stale_file(self):
        (self.root / "docs" / "style.css").write_text("body{}")
        self.assertEqual(build.stale(self.root), ["style.css"])

    def test_share_card_image_ships_and_the_page_names_it(self):
        page = (self.root / "docs" / "index.html").read_text()
        url = re.search(r'<meta property="og:image" content="([^"]+)">', page).group(1)
        self.assertEqual(url, "https://ljammula.github.io/agentic-engineering/og.png")
        shipped = (self.root / "docs" / "og.png").read_bytes()
        self.assertEqual(shipped, (self.root / "src" / "og.png").read_bytes())
        self.assertTrue(shipped.startswith(b"\x89PNG"))
        self.assertIn('<meta name="twitter:card" content="summary_large_image">', page)
        self.assertIn('<link rel="icon" href="data:image/svg+xml,', page)

    def test_check_names_a_missing_file(self):
        (self.root / "docs" / "index.html").unlink()
        self.assertEqual(build.stale(self.root), ["index.html"])

    def test_page_derives_counts_and_source_from_data(self):
        page = (self.root / "docs" / "index.html").read_text()
        self.assertIn("<b>2</b> patterns", page)
        self.assertIn("<b>1</b> measured with and without", page)
        self.assertIn("<b>3</b> quiz questions", page)
        self.assertIn(
            'exported from <a href="https://github.com/ljammula/agent-approval-gate/tree/abcdef0123456789">'
            "agent-approval-gate @ abcdef0</a>",
            page,
        )
        self.assertIn('"repo":"https://github.com/ljammula/agent-approval-gate"', page)

    def test_cards_have_an_actor_strip_one_sprite_and_a_legend(self):
        page = (self.root / "docs" / "index.html").read_text()
        self.assertEqual(page.count('<svg class="dg-sprite"'), 1)
        self.assertEqual(page.count('id="glyph-model"'), 1)
        self.assertEqual(page.count('class="card-actors" aria-hidden="true"'), 2)
        self.assertIn('class="dg-legend" aria-label=', page)
        for name in ("Person", "Model", "Code", "Tool", "Gate"):
            self.assertIn(f"<span>{name}</span>", page)
        strip = page.split('class="card-actors" aria-hidden="true">')[1].split("</span>")[0]
        self.assertEqual(strip.count("<use "), 2)  # pattern "one": model, code

    def test_unit_shell_holds_its_flow_diagram_and_the_script_ships(self):
        page = (self.root / "docs" / "index.html").read_text()
        shell = page.split('id="u-one"')[1].split("</article>")[0]
        self.assertIn("2 stages: 1 ask by the model, 2 check by code", shell)
        self.assertIn("window.Diagram", (self.root / "docs" / "diagram.js").read_text())
        self.assertIn('<script src="diagram.js"></script>', page)

    def test_lesson_page_holds_exactly_its_own_unit(self):
        with mock.patch.object(build, "LESSON_PAGES", ("one",)):
            build.write(self.root)
        page = (self.root / "docs" / "p" / "one.html").read_text()
        data = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S).group(1))
        self.assertEqual([u["id"] for u in data["units"]], ["one"])
        self.assertIn("2 stages: 1 ask by the model, 2 check by code", page.split('id="u-one"')[1])
        self.assertIn('<body data-page="pattern" data-base="../">', page)
        self.assertNotIn("<script", (self.root / "docs" / "p" / "two.html").read_text())

    def test_every_unit_has_a_container_and_card(self):
        page = (self.root / "docs" / "index.html").read_text()
        for unit in ("one", "two"):
            self.assertIn(f'id="u-{unit}"', page)
            self.assertIn(f'href="#u-{unit}"', page)

    def test_pattern_ships_example_and_references_in_page_data(self):
        page = (self.root / "docs" / "index.html").read_text()
        self.assertIn('print(\\"example of one\\")', page)
        self.assertIn('"references":[{"title":"Ref One","url":"https://example.org/one"', page)
        self.assertIn("Native problem of one.", page)
        self.assertIn('<span class="badge state-measured">measured</span>', page)

    def test_pattern_without_example_ships_none_and_the_page_has_no_sources_text(self):
        page = (self.root / "docs" / "index.html").read_text()
        self.assertIn('"id":"two"', page)
        self.assertIn('"example":null', page)
        self.assertNotIn('"sources"', page)

    def test_verdict_label_and_data_script(self):
        page = (self.root / "docs" / "index.html").read_text()
        self.assertIn('class="badge verdict-win">more passes<', page)
        self.assertIn('<script type="application/json" id="data">', page)
        self.assertIn('"trace_sources":{', page)

    def test_quiz_script_is_classic_and_exposes_window_quiz(self):
        js = (self.root / "docs" / "quiz.js").read_text()
        self.assertNotIn("export ", js)
        self.assertIn("window.Quiz = {", js)
        self.assertIn("buildDeck", js)

    def test_search_script_is_classic_and_loads_before_app(self):
        js = (self.root / "docs" / "search.js").read_text()
        page = (self.root / "docs" / "index.html").read_text()
        self.assertNotIn("export ", js)
        self.assertIn("window.Search = {", js)
        self.assertIn("rank", js)
        self.assertLess(page.index('src="search.js"'), page.index('src="app.js"'))
        self.assertIn('id="pattern-search"', page)

    def test_review_script_is_classic_and_exposes_window_review(self):
        js = (self.root / "docs" / "review.js").read_text()
        self.assertNotIn("export ", js)
        self.assertIn("window.Review = {", js)
        self.assertIn("dueQueue", js)

    def test_page_loads_review_before_app_and_links_it_in_nav(self):
        page = (self.root / "docs" / "index.html").read_text()
        self.assertLess(page.index('src="review.js"'), page.index('src="app.js"'))
        self.assertIn('<a href="#review">Review</a>', page)
        self.assertIn('id="review"', page)

    def test_compare_script_is_classic_and_loads_before_app(self):
        js = (self.root / "docs" / "compare.js").read_text()
        self.assertNotIn("export ", js)
        self.assertIn("window.Compare = {", js)
        self.assertIn("comparisonBlock", js)
        page = (self.root / "docs" / "index.html").read_text()
        self.assertLess(page.index('src="compare.js"'), page.index('src="app.js"'))
        self.assertIn("C.comparisonBlock(h, u.comparison)", (self.root / "docs" / "app.js").read_text())

    def test_comparison_data_reaches_the_page(self):
        page = (self.root / "docs" / "index.html").read_text()
        self.assertIn(
            '"comparison":{"without":"Ask once and use the reply.","with":"Ask, check in code, then ask again.",'
            '"results":[{"label":"fixture-model","adapter":"claude-cli","model":"claude-cli:fixture"',
            page,
        )
        self.assertIn('"comparison":null', page)

    def test_measured_band_has_one_row_per_result_after_coverage(self):
        page = (self.root / "docs" / "index.html").read_text()
        self.assertIn('<a href="#measured">Measured</a>', page)
        band = page.split('id="measured"')[1].split("</section>")[0]
        self.assertIn(
            '<tr role="row"><th role="rowheader" scope="row"><a href="#u-one">Native one</a></th><td role="cell" data-label="Model">claude-cli:fixture</td>'
            '<td role="cell" data-label="Runs">1</td><td role="cell" data-label="Correct">1/2 -&gt; 2/2</td>'
            '<td role="cell" data-label="Model calls">2 -&gt; 5</td><td role="cell" data-label="USD per 1,000 correct">0.42 -&gt; 0.52</td></tr>',
            band,
        )
        self.assertIn('<th role="columnheader" scope="col">USD per 1,000 correct, without -&gt; with</th>', band)
        self.assertEqual(band.count('<th role="rowheader" scope="row">'), 1)
        self.assertIn(
            '<p class="muted measured-note">One run of each arm; a difference of one or two cases is within run-to-run noise.</p>',
            band,
        )
        self.assertLess(page.index('id="coverage"'), page.index('id="measured"'))
        self.assertLess(page.index('id="measured"'), page.index('id="runs"'))

    def test_verdicts_say_what_happened_not_win_or_loss(self):
        self.assertEqual(build.VERDICT_LABEL, {"win": "more passes", "tie": "same passes", "loss": "same passes, costs more"})
        self.assertIn('<span class="badge verdict-loss">same passes, costs more</span>', build.verdict_badge({"verdict": "loss"}))

    def test_tally_counts_more_passes_and_same_passes(self):
        self.assertEqual(build.tally_text({"win": 2, "tie": 1, "loss": 3}),
                         "2 with more passes; 4 with the same passes, 3 of them at a higher cost.")
        self.assertEqual(build.tally_text({"win": 1, "tie": 0, "loss": 0}), "1 with more passes; 0 with the same passes.")

    def test_ledger_groups_more_passes_before_same_passes(self):
        page = (self.root / "docs" / "index.html").read_text()
        ledger = page.split('class="ledger"')[1].split("</div>")[0]
        self.assertIn('<h3 class="ledger-group">More passes with the pattern</h3><ol>', ledger)
        self.assertIn('<span class="badge verdict-win">more passes</span>', ledger)
        self.assertNotIn("Same passes with and without", ledger)  # the fixture has only a win

    def test_format_range_is_one_value_when_equal_else_min_max(self):
        self.assertEqual(build.format_range([20, 20, 20]), "20")
        self.assertEqual(build.format_range([17, 15, 16]), "15-17")
        self.assertEqual(build.format_range([4.04, 4.01], 1), "4.0")
        self.assertEqual(build.format_range([42.3, 41.0, 167.94], 1), "41.0-167.9")

    def test_noise_note_uses_the_run_count(self):
        self.assertEqual(build.noise_note(1), build.ONE_RUN_NOTE)
        self.assertEqual(build.noise_note(3), "3 runs of each arm; a range shows the lowest and highest run.")

    def test_band_note_points_to_the_runs_column_when_rows_differ(self):
        self.assertEqual(build.band_note([3, 3]), build.noise_note(3))
        self.assertEqual(build.band_note([1]), build.ONE_RUN_NOTE)
        self.assertEqual(build.band_note([3, 1, 3]), build.MIXED_RUNS_NOTE)

    def test_measured_row_shows_a_range_per_arm_over_the_runs(self):
        def run(without, with_, calls):
            return {"arms": {"without": {"correct": without, "calls": calls}, "with": {"correct": with_, "calls": 9}}}
        result = {"model": "m", "cases": 20, "runs": [run(15, 20, 2), run(17, 20, 3), run(16, 20, 2)]}
        row = build.render_measured_row({"id": "u", "title": "U"}, result)
        self.assertIn(
            '<td role="cell" data-label="Model">m</td><td role="cell" data-label="Runs">3</td><td role="cell" data-label="Correct">15-17/20 -&gt; 20/20</td>'
            '<td role="cell" data-label="Model calls">2-3 -&gt; 9</td>',
            row,
        )

    def test_no_results_means_no_measured_band_or_nav_link(self):
        import shutil
        shutil.rmtree(self.root / "patterns/one/results")
        page = build.build_files(self.root)["index.html"].decode()
        self.assertNotIn('id="measured"', page)
        self.assertNotIn("#measured", page)
        self.assertIn('"results":[]', page)

    def test_build_copies_video_and_captions(self):
        self.assertEqual((self.root / "docs/video/aag-demo.mp4").read_bytes(), (self.root / "data/aag/video/aag-demo.mp4").read_bytes())
        self.assertIn("Caption one", (self.root / "docs/video/captions.vtt").read_text())

    def test_video_ships_with_its_poster_frame(self):
        shipped = (self.root / "docs" / "demo-poster.png").read_bytes()
        self.assertEqual(shipped, (self.root / "src" / "demo-poster.png").read_bytes())
        self.assertTrue(shipped.startswith(b"\x89PNG"))

    def test_check_flags_a_changed_mp4(self):
        (self.root / "docs/video/aag-demo.mp4").write_bytes(b"other")
        self.assertEqual(build.stale(self.root), ["video/aag-demo.mp4"])

    def test_runs_band_has_video_track_caption_and_trace_links(self):
        page = (self.root / "docs" / "index.html").read_text()
        self.assertIn('<a href="#runs">Runs</a>', page)
        self.assertIn('<video controls preload="none" src="video/aag-demo.mp4" poster="demo-poster.png">', page)
        self.assertIn('<track kind="captions" src="video/captions.vtt" srclang="en" label="English" default>', page)
        self.assertIn("about 3 minutes long", page)
        self.assertIn('<a href="#u-one">Native one</a> <span class="muted">recorded from a run with the scripted model</span>', page)
        self.assertNotIn('href="#u-two"><', page.split('id="runs"')[1].split("</section>")[0])

    def test_no_video_key_means_no_video_files_or_markup(self):
        import json
        import shutil
        shutil.rmtree(self.root / "data/aag/video")
        mpath = self.root / "data/aag/manifest.json"
        manifest = json.loads(mpath.read_text())
        del manifest["video"]
        mpath.write_text(json.dumps(manifest))
        files = build.build_files(self.root)
        self.assertEqual(sorted(k for k in files if k.startswith("video") or k == "demo-poster.png"), [])
        self.assertNotIn("<video", files["index.html"].decode())
        self.assertNotIn("<track", files["index.html"].decode())

    def test_learn_prompt_and_walkthrough_ship_in_page_data_escaped(self):
        page = (self.root / "docs" / "index.html").read_text()
        self.assertIn('"learn_prompt":"You are a tutor.', page)
        self.assertIn("Pattern: Native one", page)
        self.assertIn('"explain":{"minutes":', page)
        self.assertNotIn("Pattern: Native one\\n<", page)
        self.assertTrue((self.root / "docs" / "explain.js").is_file())

    def test_capstone_is_badged_and_left_out_of_the_pattern_count(self):
        edit_json(self.root / "patterns" / "one" / "pattern.json", lambda p: p.update(capstone=True))
        build.write(self.root)
        page = (self.root / "docs" / "index.html").read_text()
        self.assertIn("<b>1</b> patterns", page)
        self.assertEqual(page.count('<span class="badge state-implemented">capstone</span>'), 1)

    def test_learn_prompt_escapes_angle_brackets(self):
        edit_json(self.root / "patterns" / "one" / "pattern.json", lambda p: p.update(cost="a <b> cost"))
        build.write(self.root)
        page = (self.root / "docs" / "index.html").read_text()
        self.assertIn("Cost: a \\u003cb\\u003e cost", page)
        self.assertNotIn("Cost: a <b>", page)

    def test_trace_text_is_escaped_in_page_data(self):
        page = (self.root / "docs" / "index.html").read_text()
        self.assertNotIn("<untrusted>", page)
        self.assertIn("\\u003cuntrusted\\u003e", page)


class NoConceptsTest(unittest.TestCase):
    """Zero concepts (an empty export) and a missing data/configs build the page as before."""

    def page(self, empty_export):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_site(tmp)
            if empty_export:
                add_configs(root)
                (root / "data/configs/bundle.json").write_text('{"schema":1,"source":"agent-configs","concepts":[]}')
            return build.build_files(root)["index.html"].decode()

    def assert_no_building(self, page):
        for absent in ('id="building"', "agent-configs", 'href="#building"', 'value="building"', "practices"):
            self.assertNotIn(absent, page)
        self.assertIn("<b>3</b> quiz questions", page)
        self.assertIn('"concepts":[]', page)

    def test_empty_export_renders_nothing(self):
        self.assert_no_building(self.page(True))

    def test_missing_folder_renders_nothing(self):
        self.assert_no_building(self.page(False))


class ConceptsBuildTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = make_site(self._tmp.name)
        add_configs(self.root)
        build.write(self.root)
        self.page = (self.root / "docs" / "index.html").read_text()
        self.band = self.page.split('id="building"')[1].split("</section>")[0]

    def tearDown(self):
        self._tmp.cleanup()

    def test_band_sits_between_choosing_and_review(self):
        self.assertLess(self.page.index('id="choosing"'), self.page.index('id="building"'))
        self.assertLess(self.page.index('id="building"'), self.page.index('id="review"'))
        self.assertIn("<h2 id=\"building-h\">Building with agents</h2>", self.page)
        self.assertIn("not measured results", self.band)

    def test_each_concept_has_article_container_source_and_review_date(self):
        for cid, title, date in (("alpha-rule", "Alpha rule", "2026-12-01"), ("beta-rule", "Beta rule", "2026-12-02")):
            self.assertIn(f'<article class="concept" id="c-{cid}"><h3>{title}</h3>', self.page)
            self.assertIn(f'<div class="concept-checks" data-concept="{cid}"></div>', self.page)
            self.assertIn(
                f'href="https://github.com/ljammula/agent-configs/blob/0123abcdef456789/claude/skills/{cid}/SKILL.md"',
                self.page,
            )
            self.assertIn(f"Reviewed {date}", self.page)
        self.assertLess(self.page.index("c-alpha-rule"), self.page.index("c-beta-rule"))
        self.assertIn("Why the rule exists", self.band)

    def test_nav_filter_stat_and_source_citation(self):
        self.assertIn('<a href="#building">Building</a>', self.page)
        self.assertIn('<option value="building">Building with agents</option>', self.page)
        self.assertIn("<b>9</b> quiz questions", self.page)
        self.assertIn("<b>2</b> agent-building practices", self.page)
        self.assertIn(
            '<a href="https://github.com/ljammula/agent-configs/tree/0123abcdef456789">agent-configs @ 0123abc</a>',
            self.page,
        )
        self.assertEqual(self.page.count("agent-configs @ 0123abc"), 2)

    def test_band_follows_paths_json_practices_order(self):
        edit_json(self.root / "paths.json", lambda d: d.update(practices=["beta-rule", "alpha-rule"]))
        page = build.build_files(self.root)["index.html"].decode()
        self.assertLess(page.index("c-beta-rule"), page.index("c-alpha-rule"))

    def test_no_exercise_no_do_it_link(self):
        self.assertNotIn("Do it", self.page)

    def test_exercise_renders_do_it_link_and_lede_sentence(self):
        exercise = {"repo": "https://example.org/starter", "tag": "step-01", "check": "make check"}
        edit_configs(self.root, lambda b: b["concepts"][0].update(exercise=exercise, checks=[]))
        page = build.build_files(self.root)["index.html"].decode()
        band = page.split('id="building"')[1].split("</section>")[0]
        self.assertIn(
            '<p class="concept-meta"><a class="do-it" href="https://example.org/starter/tree/step-01" rel="noopener">'
            "Do it</a> <a href=",
            band,
        )
        self.assertEqual(band.count("Do it</a>"), 1)
        self.assertIn("link opens that practice&#x27;s step in the starter repo", band)
        self.assertIn("<b>6</b> quiz questions", page)

    def test_data_script_carries_concepts_and_commit(self):
        self.assertIn('"configs_commit":"0123abcdef456789"', self.page)
        self.assertIn('"configs_repo":"https://github.com/ljammula/agent-configs"', self.page)
        self.assertIn('"id":"alpha-rule"', self.page)


if __name__ == "__main__":
    unittest.main()


class NotesAndCoverageTest(unittest.TestCase):
    def page(self, with_notes):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_site(tmp)
            if with_notes:
                add_note(root, "old", "title: Old lesson\ndate: 2026-11-01\n", "Older text.\n")
                add_note(
                    root, "new-one",
                    "title: New lesson\ndate: 2026-12-01\nrelated: one\nref: Docs | https://example.org/d\n",
                    "Para.\n\n- a\n- b\n", checks=GOOD_CHECKS,
                )
            return build.build_files(root)["index.html"].decode()

    def test_no_notes_means_no_band_nav_or_filter(self):
        page = self.page(False)
        self.assertNotIn('id="notes"', page)
        self.assertNotIn('href="#notes"', page)
        self.assertNotIn('<option value="notes">', page)
        self.assertIn('"notes":[]', page)

    def test_notes_band_nav_filter_and_data(self):
        page = self.page(True)
        self.assertIn('<a href="#notes">Notes</a>', page)
        self.assertIn('<option value="notes">Notes</option>', page)
        band = page.split('id="notes"')[1].split("</section>")[0]
        self.assertLess(band.index("New lesson"), band.index("Old lesson"))
        self.assertIn('<article class="note" id="n-new-one">', band)
        self.assertIn("<ul><li>a</li><li>b</li></ul>", band)
        self.assertIn('<a href="#u-one">one</a>', band)
        self.assertIn('<a href="https://example.org/d" rel="noopener">Docs</a>', band)
        self.assertIn('"notes":[{"id":"new-one","title":"New lesson"', page)
        self.assertIn("<b>4</b> quiz questions", page)

    def test_note_without_checks_has_no_filter_option(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_site(tmp)
            add_note(root, "plain", "title: P\ndate: 2026-12-01\n")
            page = build.build_files(root)["index.html"].decode()
        self.assertIn('id="n-plain"', page)
        self.assertNotIn('<option value="notes">', page)

    def test_coverage_leaves_out_a_capstone_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_site(tmp)
            edit_json(root / "catalogue.json", lambda c: c["patterns"][0].update(capstone=True))
            band = build.build_files(root)["index.html"].decode().split('id="coverage"')[1].split("</section>")[0]
        self.assertIn("1 of 2 patterns written", band)

    def test_notes_band_follows_choosing_without_concepts(self):
        page = self.page(True)
        self.assertLess(page.index('id="choosing"'), page.index('id="notes"'))
        self.assertLess(page.index('id="notes"'), page.index('id="review"'))

    def test_coverage_band_counts_from_the_catalogue(self):
        page = self.page(False)
        self.assertIn('<a href="#coverage">Coverage</a>', page)
        band = page.split('id="coverage"')[1].split("</section>")[0]
        self.assertIn("2 of 3 patterns written", band)
        self.assertIn('<li><a href="#u-one">Native one</a></li>', band)
        self.assertIn('<li><a href="#u-two">Native two</a></li>', band)
        self.assertIn(
            '<li>Future pattern <a href="https://example.org/future" rel="noopener">Ref Future</a> '
            '<span class="badge state-planned">planned</span></li>',
            band,
        )
        self.assertLess(page.index('id="map"'), page.index('id="coverage"'))
        self.assertLess(page.index('id="coverage"'), page.index('id="runs"'))


class TraceFilesTest(unittest.TestCase):
    """docs/traces/<id>.js, the page data's has_trace / step_stages, and what --check says about them."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = make_site(self._tmp.name)
        self.trace = self.root / "patterns" / "one" / "trace.json"

    def tearDown(self):
        self._tmp.cleanup()

    def map_step_1_to_stage_2(self):
        edit_json(self.root / "patterns" / "one" / "pattern.json",
                  lambda p: p["diagram"]["2"].update(steps=[1]))

    def page_data(self):
        page = (self.root / "docs" / "index.html").read_text()
        raw = page.split('<script type="application/json" id="data">')[1].split("</script>")[0]
        return json.loads(raw)

    def test_a_traced_unit_gets_a_script_with_only_the_player_fields(self):
        build.write(self.root)
        self.assertEqual(
            (self.root / "docs" / "traces" / "one.js").read_text(),
            'window.AE_TRACES=window.AE_TRACES||{};window.AE_TRACES["one"]='
            '{"source":"scripted","model":"scripted","outcome":"example of one",'
            '"steps":[{"n":1,"actor":"code","name":"main","output":"\'example of one\'"}]};\n',
        )

    def add_extra_run(self, label="claude-haiku", model="claude-cli:haiku"):
        extra = json.loads(self.trace.read_text())
        extra["model"] = model
        (self.trace.parent / f"trace-{label}.json").write_text(json.dumps(extra))

    def test_an_extra_run_adds_alternates_to_the_script_and_counts_in_the_unit(self):
        self.map_step_1_to_stage_2()
        self.add_extra_run()
        build.write(self.root)
        text = (self.root / "docs" / "traces" / "one.js").read_text()
        body = json.loads(text.split('["one"]=')[1].rstrip(";\n"))
        self.assertEqual(body["model"], "scripted")
        self.assertEqual(body["alternates"], [{
            "label": "claude-haiku", "source": "scripted", "model": "claude-cli:haiku", "outcome": "example of one",
            "steps": body["steps"], "step_stages": {"0": 2}}])
        one = next(u for u in self.page_data()["units"] if u["id"] == "one")
        self.assertEqual((one["trace_steps"], one["trace_runs"]), (1, 2))

    def test_a_unit_with_one_run_counts_one_run_and_check_stays_clean_with_extras(self):
        build.write(self.root)
        one = next(u for u in self.page_data()["units"] if u["id"] == "one")
        self.assertEqual(one["trace_runs"], 1)
        self.add_extra_run()
        build.write(self.root)
        self.assertEqual(build.stale(self.root), [])

    def test_trace_text_is_escaped_so_it_cannot_close_the_script(self):
        edit_json(self.trace, lambda t: t["steps"][0].update(output="</script><b>&"))
        build.write(self.root)
        text = (self.root / "docs" / "traces" / "one.js").read_text()
        self.assertIn('"output":"\\u003c/script\\u003e\\u003cb\\u003e\\u0026"', text)
        self.assertNotIn("</script>", text)

    def test_page_data_marks_traced_units_and_maps_steps_to_stages(self):
        self.map_step_1_to_stage_2()
        build.write(self.root)
        one = next(u for u in self.page_data()["units"] if u["id"] == "one")
        self.assertIs(one["has_trace"], True)
        self.assertEqual(one["trace_steps"], 1)
        self.assertEqual(one["step_stages"], {"0": 2})

    def test_the_map_is_by_step_number_so_a_repeated_name_can_split_across_stages(self):
        def three_steps(t):
            t["steps"] = [{"n": 1, "actor": "model", "name": "run"}, {"n": 2, "actor": "code", "name": "gate"},
                          {"n": 3, "actor": "model", "name": "run"}]
        edit_json(self.trace, three_steps)
        edit_json(self.root / "patterns" / "one" / "pattern.json",
                  lambda p: (p["diagram"]["1"].update(steps=[1]), p["diagram"]["2"].update(steps=[3])))
        build.write(self.root)
        one = next(u for u in self.page_data()["units"] if u["id"] == "one")
        self.assertEqual(one["step_stages"], {"0": 1, "2": 2})

    def test_unmapped_steps_are_left_out_of_the_map(self):
        build.write(self.root)
        one = next(u for u in self.page_data()["units"] if u["id"] == "one")
        self.assertEqual(one["step_stages"], {})

    def test_a_unit_without_a_trace_has_no_trace_fields_and_no_script(self):
        self.trace.unlink()
        build.write(self.root)
        one = next(u for u in self.page_data()["units"] if u["id"] == "one")
        self.assertNotIn("has_trace", one)
        self.assertFalse((self.root / "docs" / "traces" / "one.js").exists())

    def test_check_names_a_stale_or_missing_trace_file(self):
        build.write(self.root)
        self.assertEqual(build.stale(self.root), [])
        (self.root / "docs" / "traces" / "one.js").write_text("old")
        self.assertEqual(build.stale(self.root), ["traces/one.js"])
        (self.root / "docs" / "traces" / "one.js").unlink()
        self.assertEqual(build.stale(self.root), ["traces/one.js"])

    def test_check_names_an_extra_trace_file_and_a_rebuild_removes_it(self):
        build.write(self.root)
        (self.root / "docs" / "traces" / "gone.js").write_text("x")
        self.assertEqual(build.stale(self.root), ["traces/gone.js"])
        build.write(self.root)
        self.assertEqual(build.stale(self.root), [])
        self.assertFalse((self.root / "docs" / "traces" / "gone.js").exists())

    def test_a_page_is_built_for_every_pattern(self):
        build.write(self.root)
        for pid in ("one", "two"):
            page = (self.root / "docs" / "p" / f"{pid}.html").read_text()
            self.assertIn(f"https://ljammula.github.io/agentic-engineering/p/{pid}.html", page)
            self.assertIn(f"../index.html#u-{pid}", page)
        index = (self.root / "docs" / "index.html").read_text()
        self.assertIn('<link rel="icon" href="data:image/svg+xml,', index)
        app = (self.root / "docs" / "app.js").read_text()
        self.assertIn('href: onPatternPage ? u.id + ".html" : "p/" + u.id + ".html", text: "Share link"', app)

    def test_check_names_a_stale_missing_or_orphan_pattern_page(self):
        build.write(self.root)
        page = self.root / "docs" / "p" / "one.html"
        page.write_text("old")
        self.assertEqual(build.stale(self.root), ["p/one.html"])
        page.unlink()
        self.assertEqual(build.stale(self.root), ["p/one.html"])
        build.write(self.root)
        (self.root / "docs" / "p" / "gone.html").write_text("x")
        self.assertEqual(build.stale(self.root), ["p/gone.html"])
        build.write(self.root)
        self.assertFalse((self.root / "docs" / "p" / "gone.html").exists())

    def test_the_player_scripts_ship_and_load_before_app(self):
        build.write(self.root)
        page = (self.root / "docs" / "index.html").read_text()
        self.assertIn("window.Player", (self.root / "docs" / "player.js").read_text())
        self.assertLess(page.index('src="player.js"'), page.index('src="player_view.js"'))
        self.assertLess(page.index('src="player_view.js"'), page.index('src="app.js"'))


class HeroRunTest(unittest.TestCase):
    """The landing hero's recorded run, built from the real repo (reflection's own trace.json)."""

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parent.parent
        cls.page = build.build_files(root)["index.html"].decode("utf-8")
        cls.trace = json.loads((root / "patterns" / "reflection" / "trace.json").read_text(encoding="utf-8"))
        cls.figure = cls.page[cls.page.index('<figure class="hero-run"'):cls.page.index("</figure>")]
        cls.hero = cls.page[cls.page.index('<section class="hero">'):cls.page.index("</section>", cls.page.index('<section class="hero">'))]

    def test_trace_file_has_the_eleven_steps_the_tests_assume(self):
        self.assertEqual(len(self.trace["steps"]), 11)
        self.assertEqual(self.trace["steps"][-1]["name"], "run")

    def test_figure_is_in_the_hero_with_caption_and_open_link(self):
        self.assertIn('id="hero-run"', self.hero)
        self.assertIn("Reflection, recorded live: a draft, a check, a redraft.", self.figure)
        self.assertIn('href="#u-reflection">Step through it yourself</a>', self.figure)

    def test_no_js_frame_is_the_last_step_with_its_outcome_and_hidden_controls(self):
        self.assertIn("Step 11 of 11", self.figure)
        self.assertEqual(self.figure.count("<li class="), 11)
        self.assertIn('<span class="pl-name">run</span>', self.figure)
        self.assertIn("Run outcome: passed=true rounds=2 / Solar could help cut your power bill.", self.figure)
        self.assertRegex(self.figure, r'<p class="hr-controls" hidden>')
        self.assertNotIn("aria-pressed", self.figure)
        self.assertNotIn("aria-current", self.figure)  # the last step (n=11) belongs to no diagram stage

    def test_step_card_shows_labelled_input_and_output_and_omits_a_missing_one(self):
        step2 = self.trace["steps"][1]
        card = build.hero_step_card(step2, None)
        self.assertIn('<p class="pl-label">Input</p><p class="hr-text hr-clamp-2">Solar power, lower bills, starting today.</p>', card)
        self.assertIn('<p class="pl-label">Output</p><p class="hr-text hr-clamp-3">{&quot;pass&quot;: false, &quot;feedback&quot;', card)
        self.assertNotIn("Run outcome", card)
        only_output = build.hero_step_card({"actor": "model", "name": "x", "output": "o"}, None)
        self.assertNotIn("Input", only_output)
        self.assertIn("Output", only_output)

    def test_measured_table_scrolls_in_its_own_region(self):
        self.assertRegex(self.page, r'<div class="table-scroll" role="region" tabindex="0"[^>]*><table class="result measured-table"')

    def test_measured_table_keeps_table_roles_when_phone_css_stacks_rows(self):
        # Safari drops table semantics on rows styled display: block, so every part names its role.
        table = re.search(r'<table class="result measured-table"[^>]*>.*?</table>', self.page, flags=re.S).group(0)
        self.assertRegex(table, r'^<table class="result measured-table" role="table">')
        self.assertEqual(table.count('role="rowgroup"'), 2)
        self.assertEqual(table.count("<tr"), table.count('<tr role="row">'))
        self.assertEqual(table.count("<td"), table.count('<td role="cell"'))
        self.assertEqual(table.count('scope="col"'), table.count('role="columnheader" scope="col"'))
        self.assertEqual(table.count('scope="row"'), table.count('role="rowheader" scope="row"'))
        self.assertGreater(table.count('role="rowheader"'), 0)

    def test_phone_cell_label_is_hidden_from_screen_readers(self):
        # The stacked label is drawn with alt text "", so a cell is read as its value, not "Model <value>".
        css = (Path(__file__).resolve().parent.parent / "src" / "style.css").read_text()
        self.assertIn('content: attr(data-label) / "";', css)

    def test_step_stage_map_matches_the_pattern_diagram(self):
        stages = json.loads(re.search(r'data-step-stages="([^"]*)"', self.figure).group(1).replace("&quot;", '"'))
        self.assertEqual(stages["5"], 2)  # step n=6 is the redraft, stage 2
        self.assertEqual(stages["1"], 1)  # step n=2 is the first evaluate, stage 1
        self.assertNotIn("0", stages)  # step n=1 is unmapped
        self.assertNotIn("10", stages)

    def test_every_id_on_the_page_is_unique(self):
        ids = re.findall(r'\sid="([^"]+)"', self.page)
        self.assertEqual([i for i in set(ids) if ids.count(i) > 1], [])
        self.assertIn("hero-dg-reflection-t", ids)
        self.assertIn("hero-dg-reflection-arrow", ids)

    def test_inline_trace_is_present_and_escaped(self):
        scripts = re.findall(r"<script>(window\.AE_TRACES.*?)</script>", self.page, flags=re.S)
        self.assertEqual(len(scripts), 1)
        body = scripts[0]
        self.assertTrue(body.startswith("window.AE_TRACES=window.AE_TRACES||{};window.AE_TRACES[\"reflection\"]="))
        payload = body.split('["reflection"]=', 1)[1].rstrip(";\n")
        self.assertNotIn("<", payload)
        self.assertNotIn(">", payload)
        self.assertEqual(len(json.loads(payload)["steps"]), 11)
        self.assertEqual(json.loads(payload)["outcome"], self.trace["outcome"])

    def test_inline_trace_loads_before_the_hero_script(self):
        self.assertLess(self.page.index("window.AE_TRACES["), self.page.index('<script src="hero_view.js">'))

    def test_ledger_is_its_own_band_after_the_hero_and_before_the_workspace(self):
        hero_end = self.page.index("</section>", self.page.index('<section class="hero">'))
        self.assertNotIn('class="ledger"', self.hero)
        ledger = self.page.index('<div class="ledger" aria-labelledby="ledger-h">')
        self.assertGreater(ledger, hero_end)
        self.assertLess(ledger, self.page.index('<div class="workspace">'))
        self.assertIn('<h2 id="ledger-h">Passes with the pattern against without it</h2>', self.page)

    def test_hero_scripts_are_built(self):
        files = build.build_files(Path(__file__).resolve().parent.parent)
        self.assertIn("window.Hero = {", files["hero.js"].decode())
        self.assertIn("hero_view.js", files)
