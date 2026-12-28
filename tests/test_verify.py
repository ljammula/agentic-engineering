import hashlib
import json
import shutil
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
import verify  # noqa: E402
from helpers import GOOD_CHECKS, REPO, add_note, add_configs, edit_bundle, edit_configs, edit_json, make_site  # noqa: E402

MAC_HOME = "/Us" + "ers/"  # spelled in two parts so this file holds no home path
PATTERNS_FIXTURE = REPO / "tests" / "fixtures" / "patterns"


class CheckPatternsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        shutil.copytree(PATTERNS_FIXTURE / "solo", self.root / "patterns" / "solo")
        self.path = self.root / "patterns" / "solo" / "pattern.json"

    def tearDown(self):
        self._tmp.cleanup()

    def edit(self, mutate):
        pattern = json.loads(self.path.read_text())
        mutate(pattern)
        self.path.write_text(json.dumps(pattern))

    def test_complete_pattern_passes(self):
        self.assertEqual(verify.check_patterns(self.root), [])

    def test_pattern_without_references_fails(self):
        self.edit(lambda p: p.update(references=[]))
        self.assertEqual(verify.check_patterns(self.root), ["pattern solo: empty references"])

    def test_reference_without_url_fails(self):
        self.edit(lambda p: p["references"][0].pop("url"))
        self.assertEqual(
            verify.check_patterns(self.root), ["pattern solo: reference url must start with https://"]
        )

    def test_non_https_reference_fails(self):
        self.edit(lambda p: p["references"][0].update(url="http://example.org/one"))
        self.assertEqual(
            verify.check_patterns(self.root), ["pattern solo: reference url must start with https://"]
        )

    def test_malformed_pattern_is_a_problem_not_a_crash(self):
        bad = [
            lambda p: p.update(references=["a"]),
            lambda p: p.update(example="a"),
            lambda p: p["references"][0].update(url=5),
            lambda p: p.update(requires=[{}]),
        ]
        for mutate in bad:
            shutil.copy(PATTERNS_FIXTURE / "solo" / "pattern.json", self.path)
            self.edit(mutate)
            problems = verify.check_patterns(self.root)
            self.assertEqual(len(problems), 1, problems)
            self.assertIn("pattern solo: ", problems[0])
        self.path.write_text("[not json")
        self.assertIn("malformed pattern.json", verify.check_patterns(self.root)[0])

    def test_example_file_outside_the_pattern_folder_fails(self):
        (self.root / "patterns" / "elsewhere.py").write_text("x = 1\n")
        self.edit(lambda p: p["example"].update(file="../elsewhere.py"))
        self.assertEqual(verify.check_patterns(self.root), ["pattern solo: example file is missing"])

    def test_example_without_expect_fails(self):
        for value in (None, "", "  ", 5):
            self.edit(lambda p: p["example"].update(expect=value))
            self.assertEqual(verify.check_patterns(self.root), ["pattern solo: example has no expect pattern"])

    def test_example_expect_that_is_not_a_regex_fails(self):
        self.edit(lambda p: p["example"].update(expect="(unclosed"))
        problems = verify.check_patterns(self.root)
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("pattern solo: example expect is not a valid regex"))

    def test_capstone_flag_must_be_boolean(self):
        self.edit(lambda p: p.update(capstone=True))
        self.assertEqual(verify.check_patterns(self.root), [])
        self.edit(lambda p: p.update(capstone="yes"))
        self.assertEqual(verify.check_patterns(self.root), ["pattern solo: capstone must be true or false"])

    def test_unreviewed_pattern_fails(self):
        self.edit(lambda p: p.pop("reviewed"))
        self.assertEqual(
            verify.check_patterns(self.root),
            ["pattern solo: not reviewed (needs reviewed.by and reviewed.date)"],
        )

    def test_pattern_without_a_pitch_fails(self):
        self.edit(lambda p: p.pop("pitch"))
        self.assertEqual(verify.check_patterns(self.root), ["pattern solo: no pitch"])

    def test_pitch_with_one_rubric_line_or_no_prompt_fails(self):
        self.edit(lambda p: p["pitch"].update(rubric=["only one"], prompt=" "))
        self.assertEqual(verify.check_patterns(self.root), [
            "pattern solo: pitch has no prompt", "pattern solo: pitch rubric needs at least 2 non-empty lines"])

    def test_pattern_over_the_time_budget_fails(self):
        self.edit(lambda p: p.update(checks=p["checks"] * 14))
        problems = verify.check_explain(self.root)
        self.assertEqual(len(problems), 1)
        self.assertRegex(problems[0], r"pattern solo: walkthrough is \d+(\.\d)? min, over 10")

    def test_over_long_learn_prompt_fails(self):
        self.edit(lambda p: p.update(problem="word " * 700))
        problems = verify.check_explain(self.root)
        self.assertEqual(len([p for p in problems if "learn prompt is" in p]), 1)
        self.assertRegex(" ".join(problems), r"pattern solo: learn prompt is \d+ words, over 700")

    def test_empty_prompt_section_is_found(self):
        self.assertEqual(verify.empty_sections("Flow:\nReferences:\nx\nBy the end the learner should be able to:"),
                         ["Flow:", "By the end the learner should be able to:"])

    def test_complete_pattern_passes_the_explain_check(self):
        self.assertEqual(verify.check_explain(self.root), [])

    def test_pattern_without_example_passes(self):
        self.edit(lambda p: p.pop("example"))
        self.assertEqual(verify.check_patterns(self.root), [])

    def test_book_reference_kind_is_accepted_and_unknown_kind_is_not(self):
        self.edit(lambda p: p["references"][0].update(kind="book"))
        self.assertEqual(verify.check_patterns(self.root), [])
        self.edit(lambda p: p["references"][0].update(kind="tweet"))
        self.assertEqual(
            verify.check_patterns(self.root),
            ["pattern solo: reference kind must be one of ['book', 'paper', 'post', 'vendor']"],
        )

    def test_missing_example_file_fails(self):
        (self.path.parent / "example.py").unlink()
        self.assertEqual(verify.check_patterns(self.root), ["pattern solo: example file is missing"])


class CheckDiagramsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        shutil.copytree(PATTERNS_FIXTURE / "one", self.root / "patterns" / "one")
        self.path = self.root / "patterns" / "one" / "pattern.json"

    def tearDown(self):
        self._tmp.cleanup()

    def edit(self, mutate):
        edit_json(self.path, mutate)

    def test_matching_diagram_passes(self):
        self.assertEqual(verify.check_diagrams(self.root), [])

    def test_missing_diagram(self):
        self.edit(lambda p: p.pop("diagram"))
        self.assertEqual(verify.check_diagrams(self.root), ["diagram one: missing diagram"])

    def test_stage_without_actor(self):
        self.edit(lambda p: p["diagram"].pop("2"))
        self.assertEqual(verify.check_diagrams(self.root), ["diagram one: stage 2 has no actor"])

    def test_extra_key(self):
        self.edit(lambda p: p["diagram"].update({"3": {"actor": "code"}}))
        self.assertEqual(verify.check_diagrams(self.root), ["diagram one: diagram key '3' is not a stage of the flow"])

    def test_unknown_actor(self):
        self.edit(lambda p: p["diagram"].update({"1": {"actor": "robot"}}))
        problems = verify.check_diagrams(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("actor 'robot' is not one of", problems[0])

    def test_extra_field_on_a_stage(self):
        self.edit(lambda p: p["diagram"].update({"1": {"actor": "model", "colour": "red"}}))
        self.assertEqual(len(verify.check_diagrams(self.root)), 1)

    def set_steps(self, stage, steps):
        self.edit(lambda p: p["diagram"][stage].update(steps=steps))

    def test_steps_numbered_in_the_trace_pass(self):
        self.set_steps("1", [1])
        self.assertEqual(verify.check_diagrams(self.root), [])

    def test_unknown_step_number(self):
        self.set_steps("2", [1, 2])
        self.assertEqual(verify.check_diagrams(self.root),
                         ["diagram one: stage 2 step 2 is not a step number in trace.json"])

    def test_number_in_two_stages(self):
        self.set_steps("1", [1])
        self.set_steps("2", [1])
        self.assertEqual(verify.check_diagrams(self.root),
                         ["diagram one: step 1 is in stages 1, 2; it may be in one"])

    def test_steps_without_a_trace(self):
        (self.path.parent / "trace.json").unlink()
        self.set_steps("1", [1])
        self.assertEqual(verify.check_diagrams(self.root),
                         ["diagram one: stage 1 has steps but the pattern has no trace.json"])

    def test_steps_must_be_a_non_empty_list_of_integers(self):
        for bad in ([], 1, ["main"], [1.0], [True]):
            with self.subTest(bad=bad):
                self.set_steps("1", bad)
                self.assertEqual(verify.check_diagrams(self.root),
                                 ["diagram one: stage 1 steps must be a non-empty list of step numbers (integers)"])

    def test_stage_label_over_80_characters(self):
        long = "x" * 81
        self.edit(lambda p: p.update(flow=[f"in --> [1 {long}] --> [2 check] --> out"]))
        self.assertEqual(verify.check_diagrams(self.root), [f"diagram one: stage 1 label is 81 characters, over 80"])

    def test_flow_without_stages(self):
        self.edit(lambda p: p.update(flow=["in --> out"], diagram={}))
        self.assertEqual(verify.check_diagrams(self.root), ["diagram one: flow has no stages"])


class VerifyTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = make_site(self._tmp.name)
        self.docs = self.root / "docs"
        self.data = self.root / "data" / "aag"

    def tearDown(self):
        self._tmp.cleanup()

    def built(self):
        build.write(self.root)

    def test_good_fixture_passes_every_check(self):
        self.built()
        self.assertEqual(verify.run(self.root, deny=str(self.root / "none.txt"), require_deny=False), 0)

    def test_hash_mismatch(self):
        edit_bundle(self.root, lambda b: b.update(source="changed"), rehash=False)
        self.assertEqual(len(verify.check_manifest(self.data)), 1)
        self.assertIn("bundle_sha256", verify.check_manifest(self.data)[0])

    def test_unit_count_mismatch(self):
        edit_bundle(self.root, lambda b: b["units"].pop())
        problems = verify.check_manifest(self.data)
        self.assertEqual(len(problems), 1)
        self.assertIn("units 2 != 1", problems[0])

    def edit_pattern(self, pid, mutate):
        edit_json(self.root / "patterns" / pid / "pattern.json", mutate)

    def edit_paths(self, mutate):
        edit_json(self.root / "paths.json", lambda d: mutate(d["paths"]))

    def test_two_correct_options(self):
        self.edit_pattern("one", lambda p: p["checks"][0]["options"][1].update(correct=True))
        self.assertEqual(verify.check_quiz_schema(self.root), ["one check 0: 2 correct options, expected 1"])

    def test_missing_why(self):
        self.edit_paths(lambda ps: ps[2]["scenarios"][0]["options"][0].update(why=" "))
        self.assertEqual(verify.check_quiz_schema(self.root), ["scenario s1: option 0 has no why"])

    def test_no_correct_option_and_single_option(self):
        self.edit_pattern("two", lambda p: p["checks"][0].update(options=[{"text": "a", "correct": False, "why": "w"}]))
        self.assertEqual(verify.check_quiz_schema(self.root), ["two check 0: fewer than 2 options"])

    def test_dangling_requires_and_confused_with(self):
        self.edit_pattern("two", lambda p: p.update(requires=["ghost"], confused_with=[{"id": "phantom", "difference": "x"}]))
        self.assertEqual(
            verify.check_references(self.root),
            ["two: requires unknown unit ghost", "two: confused_with unknown unit phantom"],
        )

    def test_path_listing_a_non_pattern_fails(self):
        self.edit_paths(lambda ps: ps[1]["units"].append("ghost"))
        self.assertEqual(verify.check_references(self.root), ["path beta: lists unknown unit ghost"])

    def test_unit_in_no_path(self):
        self.edit_paths(lambda ps: ps[1].update(units=[]))
        self.assertEqual(verify.check_references(self.root), ["unit two is in 0 content paths, expected 1"])

    def test_unit_in_two_paths(self):
        self.edit_paths(lambda ps: ps[1].update(units=["two", "one"]))
        self.assertEqual(verify.check_references(self.root), ["unit one is in 2 content paths, expected 1"])

    def test_aag_unit_without_a_pattern_fails(self):
        self.built()
        shutil.rmtree(self.root / "patterns" / "two")
        self.assertEqual(verify.check_evidence_has_pattern(self.root), ["AAG unit two has no patterns/two"])
        self.assertEqual(verify.run(self.root, deny=str(self.root / "none.txt"), require_deny=False), 1)

    def test_every_aag_unit_with_a_pattern_passes(self):
        self.assertEqual(verify.check_evidence_has_pattern(self.root), [])

    def edit_catalogue(self, mutate):
        edit_json(self.root / "catalogue.json", lambda d: mutate(d["patterns"]))

    def test_good_catalogue_passes(self):
        self.assertEqual(verify.check_catalogue(self.root), [])

    def test_written_without_a_folder_fails(self):
        self.edit_catalogue(lambda ps: ps[2].update(status="written"))
        self.assertEqual(
            verify.check_catalogue(self.root), ["catalogue future: status written but patterns/future is missing"]
        )

    def test_folder_without_a_written_entry_fails(self):
        self.edit_catalogue(lambda ps: ps[1].update(status="planned"))
        self.assertEqual(
            verify.check_catalogue(self.root),
            ["catalogue two: status planned but patterns/two exists", "pattern two is not written in catalogue.json"],
        )
        self.edit_catalogue(lambda ps: ps.pop(1))
        self.assertEqual(verify.check_catalogue(self.root), ["pattern two is not written in catalogue.json"])

    def test_catalogue_duplicate_status_and_reference_fail(self):
        def plant(ps):
            ps[2].update(id="one", status="done")
            ps[0]["reference"].update(url="http://x", kind="tweet")
        self.edit_catalogue(plant)
        problems = verify.check_catalogue(self.root)
        self.assertIn("catalogue one: duplicate id", problems)
        self.assertIn("catalogue one: status must be one of ['planned', 'written']", problems)
        self.assertIn("catalogue one: reference url must start with https://", problems)

    def test_unreadable_catalogue_is_a_problem_not_a_crash(self):
        (self.root / "catalogue.json").write_text("[not json")
        self.assertIn("catalogue.json: unreadable", verify.check_catalogue(self.root)[0])

    def test_good_notes_pass(self):
        add_note(self.root, "ok", "title: T\ndate: 2026-12-01\nrelated: one\nref: D | https://example.org/d\n",
                 checks=GOOD_CHECKS)
        self.assertEqual(verify.check_notes(self.root), [])

    def test_note_parse_errors_are_problems_not_crashes(self):
        add_note(self.root, "nodate", "title: T\n")
        add_note(self.root, "badref", "title: T\ndate: 2026-12-01\nref: X | http://e.org\n")
        add_note(self.root, "empty-title", "title:\ndate: 2026-12-01\n")
        self.assertEqual(verify.check_notes(self.root), [
            "note badref.md: ref url 'http://e.org' must start with https://",
            "note empty-title.md: title is required exactly once and must not be empty",
            "note nodate.md: date is required exactly once and must not be empty",
        ])

    def test_note_related_must_be_a_pattern(self):
        add_note(self.root, "rel", "title: T\ndate: 2026-12-01\nrelated: one, ghost\n")
        self.assertEqual(verify.check_notes(self.root), ["note rel.md: related unknown pattern ghost"])

    def test_note_checks_use_the_quiz_schema(self):
        bad = [{"question": "q?", "options": [{"text": "a", "correct": True, "why": "w"},
                                              {"text": "b", "correct": True, "why": ""}]}]
        add_note(self.root, "q", "title: T\ndate: 2026-12-01\n", checks=bad)
        self.assertEqual(verify.check_notes(self.root), [
            "note q check 0: 2 correct options, expected 1",
            "note q check 0: option 1 has no why",
        ])

    def test_stray_checks_file_without_its_note(self):
        add_note(self.root, "has", "title: T\ndate: 2026-12-01\n")
        (self.root / "notes" / "orphan.checks.json").write_text("[]")
        self.assertEqual(verify.check_notes(self.root), ["note orphan.checks.json: no matching orphan.md"])

    def test_note_container_must_be_on_the_page(self):
        add_note(self.root, "lesson", "title: T\ndate: 2026-12-01\n")
        self.built()
        self.assertEqual(verify.check_anchors(self.docs, ["one", "two"], notes=["lesson"]), [])
        index = self.docs / "index.html"
        index.write_text(index.read_text().replace('id="n-lesson"', 'id="gone"'))
        self.assertEqual(verify.check_anchors(self.docs, ["one", "two"], notes=["lesson"]),
                         ['no container id="n-lesson" in index.html'])

    def test_dangling_anchor(self):
        self.built()
        index = self.docs / "index.html"
        index.write_text(index.read_text().replace("<main", '<a href="#nowhere">x</a><main', 1))
        self.assertEqual(verify.check_anchors(self.docs, ["one", "two"]), ['href="#nowhere" has no matching id'])

    def test_missing_unit_container(self):
        self.built()
        index = self.docs / "index.html"
        index.write_text(index.read_text().replace('id="u-two"', 'id="gone"'))
        self.assertEqual(
            verify.check_anchors(self.docs, ["one", "two"]),
            ['href="#u-two" has no matching id', 'href="#u-two" has no matching id',
             'no container id="u-two" in index.html'],
        )

    def test_external_script_src(self):
        self.built()
        index = self.docs / "index.html"
        index.write_text(index.read_text().replace('src="app.js"', 'src="https://example.com/x.js"'))
        self.assertEqual(verify.check_no_external_loads(self.docs), ["<script> loads https://example.com/x.js"])

    def test_pattern_pages_pass_when_built(self):
        self.built()
        self.assertEqual(verify.check_pattern_pages(self.docs, ["one", "two"]), [])

    def test_pattern_page_with_a_script_fails(self):
        self.built()
        page = self.docs / "p" / "one.html"
        page.write_text(page.read_text().replace("</body>", "<script>1</script></body>"))
        self.assertEqual(verify.check_pattern_pages(self.docs, ["one", "two"]), ["p/one.html has a <script>"])

    def lesson_page(self, script):
        self.built()
        page = self.docs / "p" / "one.html"
        page.write_text(page.read_text().replace("</body>", script + "</body>"))

    def test_lesson_page_may_have_a_local_script(self):
        self.lesson_page('<script src="../app.js"></script><script type="application/json" id="data">{}</script>')
        with unittest.mock.patch.object(verify, "LESSON_PAGES", ("one",)):
            self.assertEqual(verify.check_pattern_pages(self.docs, ["one", "two"]), [])

    def test_lesson_page_with_an_external_script_fails(self):
        self.lesson_page('<script src="https://example.com/x.js"></script>')
        with unittest.mock.patch.object(verify, "LESSON_PAGES", ("one",)):
            self.assertEqual(verify.check_pattern_pages(self.docs, ["one", "two"]),
                             ["p/one.html: <script> loads https://example.com/x.js"])

    def test_non_lesson_page_with_a_local_script_fails(self):
        self.lesson_page('<script src="../app.js"></script>')
        with unittest.mock.patch.object(verify, "LESSON_PAGES", ()):
            self.assertEqual(verify.check_pattern_pages(self.docs, ["one", "two"]), ["p/one.html has a <script>"])

    def test_pattern_page_without_its_reading_copy_fails(self):
        self.built()
        page = self.docs / "p" / "one.html"
        page.write_text(page.read_text().replace('href="../index.html#u-one"', 'href="#"'))
        self.assertEqual(verify.check_pattern_pages(self.docs, ["one", "two"]),
                         ["p/one.html lacks its reading copy (the hub link)"])

    def test_pattern_page_with_an_external_stylesheet_fails(self):
        self.built()
        page = self.docs / "p" / "one.html"
        page.write_text(page.read_text().replace("../style.css", "https://example.com/s.css"))
        self.assertEqual(verify.check_pattern_pages(self.docs, ["one", "two"]),
                         ["p/one.html: <link> loads https://example.com/s.css"])

    def test_missing_pattern_page_fails(self):
        self.built()
        (self.docs / "p" / "two.html").unlink()
        self.assertEqual(verify.check_pattern_pages(self.docs, ["one", "two"]), ["p/two.html is missing"])

    def test_orphan_pattern_page_fails(self):
        self.built()
        (self.docs / "p" / "stray.html").write_text("<html></html>")
        self.assertEqual(verify.check_pattern_pages(self.docs, ["one", "two"]), ["p/stray.html has no pattern"])

    def test_pattern_page_whose_hub_target_is_gone_fails(self):
        self.built()
        index = self.docs / "index.html"
        index.write_text(index.read_text().replace('id="u-two"', 'id="gone"'))
        self.assertEqual(verify.check_pattern_pages(self.docs, ["one", "two"]),
                         ["p/two.html links to u-two, which index.html lacks"])

    def test_outbound_text_link_is_allowed(self):
        self.built()
        index = self.docs / "index.html"
        index.write_text(index.read_text().replace("<main", '<a href="https://example.com">x</a><main', 1))
        self.assertEqual(verify.check_no_external_loads(self.docs), [])

    def test_external_css_import(self):
        self.built()
        (self.docs / "style.css").write_text('@import url("https://example.com/f.css");')
        self.assertEqual(len(verify.check_no_external_loads(self.docs)), 1)

    def test_leak_check_flags_a_deny_word_without_naming_it(self):
        self.built()
        deny = self.root / "deny.txt"
        deny.write_text("# comment\n\nCODE_LABEL_NOT_THERE\nx/one.py\n")
        problems = verify.check_leaks(self.docs, self.data, deny)
        self.assertTrue(problems)
        self.assertTrue(all("deny-list line 4" in p for p in problems))
        self.assertTrue(all("x/one.py" not in p for p in problems))

    def test_leak_check_skipped_without_deny_list(self):
        self.built()
        self.assertEqual(verify.run(self.root, deny=str(self.root / "absent.txt"), require_deny=False), 0)

    def test_leak_check_fails_closed_when_required(self):
        self.built()
        empty = self.root / "empty.txt"
        empty.write_text("# only a comment\n\n")
        for deny in (self.root / "absent.txt", empty):
            with self.subTest(deny=deny.name):
                self.assertEqual(verify.run(self.root, deny=str(deny), require_deny=True), 1)
        good = self.root / "deny.txt"
        good.write_text("zzz-never-present\n")
        self.assertEqual(verify.run(self.root, deny=str(good), require_deny=True), 0)

    def test_leak_check_scans_the_whole_tree_but_git_and_caches(self):
        self.built()
        (self.root / "patterns" / "p" / "__pycache__").mkdir(parents=True)
        (self.root / "patterns" / "p" / "__pycache__" / "x.pyc").write_bytes(b"\xff\xfe\x00")
        (self.root / "harness").mkdir()
        (self.root / "harness" / "model.py").write_text("# mentions sentinelword here\n")
        deny = self.root / "deny.txt"
        deny.write_text("sentinelword\n")
        out = verify.run(self.root, deny=str(deny), require_deny=True)
        self.assertEqual(out, 1)
        (self.root / "harness" / "model.py").write_text("# clean\n")
        self.assertEqual(verify.run(self.root, deny=str(deny), require_deny=True), 0)
        (self.root / "README.md").write_text("root file naming sentinelword\n")
        self.assertEqual(verify.run(self.root, deny=str(deny), require_deny=True), 1)
        (self.root / "README.md").write_text("clean\n")
        (self.root / ".git").mkdir()
        (self.root / ".git" / "HEAD").write_text("sentinelword\n")
        self.assertEqual(verify.run(self.root, deny=str(deny), require_deny=True), 0)
        # `make promptfoo` writes git-ignored local results that echo prompts and paths.
        (self.root / ".promptfoo" / "routing").mkdir(parents=True)
        (self.root / ".promptfoo" / "routing" / "results.json").write_text("sentinelword\n")
        self.assertEqual(verify.run(self.root, deny=str(deny), require_deny=True), 0)

    def edit_manifest(self, mutate):
        import json
        path = self.data / "manifest.json"
        manifest = json.loads(path.read_text())
        mutate(manifest)
        path.write_text(json.dumps(manifest))

    def test_video_hash_mismatch(self):
        (self.data / "video/aag-demo.mp4").write_bytes(b"changed")
        problems = verify.check_manifest(self.data)
        self.assertEqual(len(problems), 2)
        self.assertIn("sha256", problems[0])
        self.assertIn("bytes", problems[1])

    def test_captions_hash_mismatch(self):
        (self.data / "video/captions.vtt").write_text("WEBVTT\nother")
        self.assertEqual(len(verify.check_manifest(self.data)), 1)
        self.assertIn("captions_sha256", verify.check_manifest(self.data)[0])

    def test_stray_video_folder_without_manifest_key(self):
        self.edit_manifest(lambda m: m.pop("video"))
        self.assertEqual(
            verify.check_manifest(self.data),
            ["data has a video/ folder but the manifest has no video key"],
        )

    def test_unknown_trace_source(self):
        edit_bundle(self.root, lambda b: b["units"][0]["traces"]["with"].update(source="invented"))
        self.assertEqual(verify.check_trace_sources(self.data), ["one with: unknown trace source invented"])

    def test_verdicts_match_the_words_the_site_shows(self):
        good = [
            {"id": "w", "result": {"verdict": "win", "with": 9, "without": 3, "cost_with": 1, "cost_without": 1}},
            {"id": "t", "result": {"verdict": "tie", "with": 5, "without": 5, "cost_with": 1, "cost_without": 1}},
            {"id": "l", "result": {"verdict": "loss", "with": 5, "without": 5, "cost_with": 2, "cost_without": 1}},
            {"id": "n"},
        ]
        self.assertEqual(verify.verdict_problems(good), [])
        bad = [
            {"id": "w", "result": {"verdict": "win", "with": 3, "without": 3, "cost_with": 1, "cost_without": 1}},
            {"id": "t", "result": {"verdict": "tie", "with": 4, "without": 5, "cost_with": 1, "cost_without": 1}},
            {"id": "l", "result": {"verdict": "loss", "with": 4, "without": 5, "cost_with": 2, "cost_without": 1}},
            {"id": "c", "result": {"verdict": "loss", "with": 5, "without": 5, "cost_with": 1, "cost_without": 1}},
        ]
        self.assertEqual(verify.verdict_problems(bad), [
            "w: verdict win shown as 'more passes', but with 3 is not above without 3",
            "t: verdict tie shown as 'same passes', but with 4 and without 5 differ",
            "l: verdict loss shown as 'same passes, costs more', but with 4 and without 5 differ",
            "c: verdict loss shown as 'same passes, costs more', but cost with 1 is not above cost without 1",
        ])

    def test_known_trace_sources_pass(self):
        self.assertEqual(verify.check_trace_sources(self.data), [])

    def test_track_and_poster_urls_are_checked_for_external_loads(self):
        self.built()
        index = self.docs / "index.html"
        index.write_text(index.read_text().replace('src="video/captions.vtt"', 'src="https://example.com/c.vtt"')
                         .replace('poster="demo-poster.png"', 'poster="https://example.com/p.png"'))
        self.assertEqual(
            sorted(verify.check_no_external_loads(self.docs)),
            ["<track> loads https://example.com/c.vtt", "<video> loads https://example.com/p.png"],
        )

    def test_leak_check_skips_the_mp4_but_scans_the_vtt(self):
        self.built()
        deny = self.root / "deny.txt"
        deny.write_text("FAKEVIDEO\n")
        self.assertEqual(verify.check_leaks(self.docs, self.data, deny), [])
        deny.write_text("caption one\n")
        problems = verify.check_leaks(self.docs, self.data, deny)
        self.assertTrue(problems)
        self.assertTrue(all(p.endswith("captions.vtt matches deny-list line 1") for p in problems))

    def test_leak_check_reports_unreadable_non_mp4_binary(self):
        self.built()
        (self.docs / "blob.bin").write_bytes(b"\xff\xfe\x00\x80")
        deny = self.root / "deny.txt"
        deny.write_text("zzz\n")
        self.assertEqual(verify.check_leaks(self.docs, self.data, deny), [f"{self.docs / 'blob.bin'} is binary, not scanned"])


    def test_leak_check_passes_a_png_without_text_chunks_and_flags_one_with_them(self):
        self.built()
        deny = self.root / "deny.txt"
        deny.write_text("zzz\n")
        (self.docs / "shot.png").write_bytes(png_bytes(b"IDAT"))
        self.assertEqual(verify.check_leaks(self.docs, self.data, deny), [])
        (self.docs / "shot.png").write_bytes(png_bytes(b"tEXt", b"IDAT"))
        self.assertEqual(
            verify.check_leaks(self.docs, self.data, deny),
            [f"{self.docs / 'shot.png'} carries text metadata (tEXt); strip it"],
        )

    def test_leak_check_reports_a_malformed_png(self):
        self.built()
        deny = self.root / "deny.txt"
        deny.write_text("zzz\n")
        signature = b"\x89PNG\r\n\x1a\n"
        malformed = {
            "truncated": png_bytes(b"IDAT")[:-3],
            "signature only": signature,
            "no IEND": png_bytes(b"IDAT")[:-16],
            "huge length": signature + (2**31).to_bytes(4, "big") + b"IHDR",
            "not a png": b"GIF89a" + bytes(20),
        }
        for name, data in malformed.items():
            with self.subTest(name):
                (self.docs / "shot.png").write_bytes(data)
                self.assertEqual(
                    verify.check_leaks(self.docs, self.data, deny),
                    [f"{self.docs / 'shot.png'} is not a well-formed PNG, not scanned"],
                )


def png_bytes(*kinds):
    """A PNG signature, then IHDR, one 4-byte chunk of each kind and IEND (CRC not checked by the scan)."""
    body = b"".join(len(b"data").to_bytes(4, "big") + k + b"data" + b"\0\0\0\0" for k in (b"IHDR", *kinds, b"IEND"))
    return b"\x89PNG\r\n\x1a\n" + body


class ConfigsVerifyTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = make_site(self._tmp.name)
        add_configs(self.root)
        self.docs = self.root / "docs"
        self.configs = self.root / "data" / "configs"
        self.deny_path = str(self.root / "none.txt")

    def tearDown(self):
        self._tmp.cleanup()

    def run_verify(self):
        build.write(self.root)
        return verify.run(self.root, deny=self.deny_path, require_deny=False)

    def test_good_configs_pass_every_check(self):
        self.assertEqual(self.run_verify(), 0)

    def test_zero_concept_export_passes(self):
        edit_configs(self.root, lambda b: b.update(concepts=[]))
        manifest = self.configs / "manifest.json"
        manifest.write_text(manifest.read_text().replace('"concepts": 2', '"concepts": 0'))
        self.assertEqual(self.run_verify(), 1)  # paths.json still lists the two concepts
        edit_json(self.root / "paths.json", lambda d: d.update(practices=[]))
        self.assertEqual(self.run_verify(), 0)

    def test_missing_configs_folder_passes(self):
        import shutil
        shutil.rmtree(self.configs)
        self.assertEqual(self.run_verify(), 0)

    def test_hash_mismatch(self):
        edit_configs(self.root, lambda b: b.update(source="changed"), rehash=False)
        problems = verify.check_manifest(self.configs, "concepts")
        self.assertEqual(len(problems), 1)
        self.assertIn("bundle_sha256", problems[0])
        self.assertEqual(self.run_verify(), 1)

    def test_concept_count_mismatch(self):
        edit_configs(self.root, lambda b: b["concepts"].pop())
        self.assertEqual(verify.check_manifest(self.configs, "concepts"), ["manifest concepts 2 != 1 concepts in bundle"])

    def test_unreviewed_concept_fails(self):
        edit_configs(self.root, lambda b: b["concepts"][0].update(reviewed=None))
        self.assertEqual(
            verify.check_concepts(self.configs),
            ["concept alpha-rule: not reviewed (needs reviewed.by and reviewed.date)"],
        )
        with self.assertRaises(ValueError):
            build.write(self.root)

    def test_missing_reviewed_key_fails(self):
        edit_configs(self.root, lambda b: b["concepts"][1].pop("reviewed"))
        self.assertEqual(len(verify.check_concepts(self.configs)), 1)

    def test_incomplete_and_duplicate_concepts_fail(self):
        def plant(b):
            b["concepts"][0].update(title=" ", practice=[])
            b["concepts"][1]["id"] = "alpha-rule"
        edit_configs(self.root, plant)
        problems = verify.check_concepts(self.configs)
        self.assertIn("concept alpha-rule: empty title", problems)
        self.assertIn("concept alpha-rule: empty practice", problems)
        self.assertIn("concept alpha-rule: duplicate id", problems)

    def test_bad_concept_check_two_correct(self):
        def plant(b):
            b["concepts"][1]["checks"][2]["options"][1]["correct"] = True
        edit_configs(self.root, plant)
        self.assertEqual(
            verify.check_quiz_schema(self.root, self.configs),
            ["cfg beta-rule check 2: 2 correct options, expected 1"],
        )
        self.assertEqual(self.run_verify(), 1)

    EXERCISE = {"repo": "https://example.org/starter", "tag": "step-01", "check": "make check"}

    def test_exercise_with_no_checks_passes(self):
        edit_configs(self.root, lambda b: b["concepts"][0].update(exercise=dict(self.EXERCISE), checks=[]))
        self.assertEqual(verify.check_concepts(self.configs), [])
        self.assertEqual(self.run_verify(), 0)

    def test_no_checks_without_exercise_fails(self):
        edit_configs(self.root, lambda b: b["concepts"][0].update(checks=[]))
        self.assertEqual(verify.check_concepts(self.configs), ["concept alpha-rule: no checks and no exercise"])
        self.assertEqual(self.run_verify(), 1)

    def test_bad_exercise_shapes_fail(self):
        host = "concept alpha-rule: exercise repo must be an https URL with a host"
        cases = [
            ("concept alpha-rule: exercise needs exactly check, repo, tag", {"repo": "https://x", "tag": "t"}),
            ("concept alpha-rule: empty exercise tag", {**self.EXERCISE, "tag": " "}),
            (host, {**self.EXERCISE, "repo": "http://x"}),
            (host, {**self.EXERCISE, "repo": "https://"}),
        ]
        for expected, exercise in cases:
            with self.subTest(exercise=exercise):
                edit_configs(self.root, lambda b, e=exercise: b["concepts"][0].update(exercise=e))
                self.assertEqual(verify.check_concepts(self.configs), [expected])

    def test_practice_must_be_text(self):
        for practice in ([1, 2, 3], "one string", ["ok", " "]):
            with self.subTest(practice=practice):
                edit_configs(self.root, lambda b, p=practice: b["concepts"][0].update(practice=p))
                self.assertEqual(
                    verify.check_concepts(self.configs), ["concept alpha-rule: practice must be a list of non-empty text"]
                )

    def test_unknown_concept_key_and_empty_skill_fail(self):
        edit_configs(self.root, lambda b: b["concepts"][0].update(order=1, skill=""))
        self.assertEqual(
            verify.check_concepts(self.configs),
            ["concept alpha-rule: unknown key order", "concept alpha-rule: empty skill"],
        )

    def test_practice_order_must_list_every_concept_once(self):
        self.assertEqual(verify.check_practice_order(self.root, self.configs), [])
        edit_json(self.root / "paths.json", lambda d: d.update(practices=["alpha-rule", "alpha-rule", "ghost"]))
        self.assertEqual(
            verify.check_practice_order(self.root, self.configs),
            [
                "paths.json practices: lists unknown concept ghost",
                "paths.json practices: alpha-rule listed 2 times",
                "paths.json practices: concept beta-rule is not listed",
            ],
        )
        self.assertEqual(self.run_verify(), 1)

    def test_missing_concept_container(self):
        build.write(self.root)
        index = self.docs / "index.html"
        index.write_text(index.read_text().replace('id="c-beta-rule"', 'id="gone"'))
        self.assertEqual(
            verify.check_anchors(self.docs, ["one", "two"], self.configs),
            ['no container id="c-beta-rule" in index.html'],
        )

    def test_leak_word_in_configs_fails_without_naming_it(self):
        deny = self.root / "deny.txt"
        deny.write_text("zzz-never-present\n")
        build.write(self.root)
        self.assertEqual(verify.check_leaks(self.docs, self.root / "data" / "aag", deny, [self.configs]), [])
        edit_configs(self.root, lambda b: b["concepts"][0].update(evidence="has sentinelword inside"))
        deny.write_text("sentinelword\n")
        problems = verify.check_leaks(self.docs, self.root / "data" / "aag", deny, [self.configs])
        self.assertEqual(len(problems), 1)
        self.assertIn("configs", problems[0])
        self.assertNotIn("sentinelword", problems[0])
        self.assertEqual(verify.run(self.root, deny=str(deny)), 1)


class CheckTracesTest(unittest.TestCase):
    """A throwaway site whose pattern `one` has an example; its trace is built to pass, then broken one way."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = make_site(self._tmp.name)
        self.folder = self.root / "patterns" / "one"
        self.trace_path = self.folder / "trace.json"
        example = (self.folder / "example.py").read_bytes()
        self.trace = {
            "schema": 1, "source": "scripted", "model": "claude-cli:haiku", "example_sha256": hashlib.sha256(example).hexdigest(),
            "stdout": "example of one\n", "outcome": "example of one",
            "steps": [{"n": 1, "actor": "model", "name": "run", "output": "x"}, {"n": 2, "actor": "code", "name": "run", "output": "y"}],
        }
        self.write()

    def tearDown(self):
        self._tmp.cleanup()

    def write(self):
        self.trace_path.write_text(json.dumps(self.trace), encoding="utf-8")

    def test_good_trace_passes(self):
        self.assertEqual(verify.check_traces(self.root), [])

    def write_extra(self, label="codex-gpt-6-luna", **changes):
        path = self.folder / f"trace-{label}.json"
        path.write_text(json.dumps({**self.trace, "model": "codex-cli:gpt-6-luna", **changes}), encoding="utf-8")
        return path

    def test_good_extra_run_passes(self):
        self.write_extra()
        self.assertEqual(verify.check_traces(self.root), [])

    def test_extra_run_with_a_bad_label_fails(self):
        self.write_extra("Bad_Label")
        self.assertEqual(verify.check_traces(self.root), ["trace one trace-Bad_Label.json: label must match [a-z0-9-]+"])

    def test_extra_run_without_a_primary_fails(self):
        self.trace_path.unlink()
        self.write_extra()
        self.assertEqual(verify.check_traces(self.root), [
            "trace one: extra runs without a primary trace.json", "trace one: missing, run make trace P=one"])

    def test_two_runs_of_one_model_fail(self):
        self.write_extra(model="claude-cli:haiku")
        self.assertEqual(verify.check_traces(self.root), [
            "trace one trace-codex-gpt-6-luna.json: same model claude-cli:haiku as trace.json"])

    def test_stale_extra_run_names_its_file(self):
        self.write_extra(example_sha256="0" * 64)
        self.assertEqual(verify.check_traces(self.root), [
            "trace one trace-codex-gpt-6-luna.json: trace stale: run make trace P=one"])

    def test_extra_run_stdout_must_match_expect_and_counts_in_the_total(self):
        self.write_extra(stdout="nothing\n")
        self.assertEqual(verify.check_traces(self.root), [
            "trace one trace-codex-gpt-6-luna.json: stdout does not match the example's expect pattern"])
        self.write_extra()
        with unittest.mock.patch.object(verify, "TRACES_TOTAL_MAX", 10):
            self.assertTrue(verify.check_traces(self.root)[-1].startswith("traces: "))

    def test_trace_skip_must_be_a_list_of_names(self):
        label = "pattern one"
        spec = {"file": "example.py", "run": "x", "expect": "e"}
        self.assertEqual(verify.check_example(self.folder / "pattern.json", label, dict(spec, trace_skip=["words"])), [])
        self.assertEqual(verify.check_example(self.folder / "pattern.json", label, dict(spec, trace_skip="words")),
                         ["pattern one: example trace_skip must be a list of function names"])

    def test_trace_from_must_name_a_top_level_function_of_the_example(self):
        label = "pattern one"
        path = self.folder / "pattern.json"
        spec = {"file": "example.py", "run": "x", "expect": "e"}
        (self.folder / "example.py").write_text("def go():\n    pass\n\n\nclass K:\n    def meth(self):\n        pass\n")
        self.assertEqual(verify.check_example(path, label, dict(spec, trace_from="go")), [])
        for bad in ("meth", "missing", "", 3):
            self.assertEqual(len(verify.check_example(path, label, dict(spec, trace_from=bad))), 1, bad)

    def test_example_without_a_trace_fails(self):
        self.trace_path.unlink()
        self.assertEqual(verify.check_traces(self.root), ["trace one: missing, run make trace P=one"])

    def test_changed_example_makes_the_trace_stale(self):
        (self.folder / "example.py").write_text('print("example of one, changed")\n')
        self.assertEqual(verify.check_traces(self.root), ["trace one: trace stale: run make trace P=one"])

    def test_text_field_over_2000_characters_fails(self):
        self.trace["steps"][0]["output"] = "x" * 2001
        self.write()
        self.assertEqual(verify.check_traces(self.root), ["trace one: step 1 output is over 2000 characters"])

    def test_unknown_key_at_top_level_and_in_a_step_fails(self):
        self.trace["extra"] = 1
        self.trace["steps"][1]["secret"] = "k"
        self.write()
        self.assertEqual(verify.check_traces(self.root), [
            "trace one: unknown keys ['extra']", "trace one: step 2 has unknown keys ['secret']"])

    def test_model_label_that_is_a_url_fails(self):
        self.trace["model"] = "openai:http://host/v1"
        self.write()
        self.assertEqual(verify.check_traces(self.root), ["trace one: model must be an adapter label such as claude-cli:haiku"])

    def test_unknown_source_fails(self):
        self.trace["source"] = "imagined"
        self.write()
        self.assertEqual(verify.check_traces(self.root), ["trace one: unknown trace source 'imagined'"])

    def test_trace_without_an_example_fails(self):
        shutil.copy(self.trace_path, self.root / "patterns" / "two" / "trace.json")
        self.assertEqual(verify.check_traces(self.root), ["trace two: no example next to it"])

    def test_non_contiguous_step_numbers_fail(self):
        self.trace["steps"][1]["n"] = 3
        self.write()
        self.assertEqual(verify.check_traces(self.root), ["trace one: steps must be numbered 1..2 in order"])

    def test_stdout_that_misses_expect_fails(self):
        self.trace["stdout"] = "something else\n"
        self.write()
        self.assertEqual(verify.check_traces(self.root), ["trace one: stdout does not match the example's expect pattern"])

    def test_file_over_40_kb_fails(self):
        self.trace["steps"] += [{"n": n, "actor": "code", "name": "f", "output": "z" * 1500} for n in range(3, 40)]
        self.write()
        self.assertEqual(verify.check_traces(self.root), [f"trace one: file is {self.trace_path.stat().st_size} bytes, over 40960"])

    def problems_for(self, mutate):
        mutate(self.trace)
        self.write()
        return verify.check_traces(self.root)

    def test_top_level_list_is_a_problem_not_a_crash(self):
        self.trace_path.write_text("[]")
        self.assertEqual(verify.check_traces(self.root), ["trace one: the trace must be a JSON object"])

    def test_unhashable_source_is_a_problem_not_a_crash(self):
        self.assertEqual(self.problems_for(lambda t: t.update(source=[])), ["trace one: unknown trace source []"])

    def test_steps_that_are_not_a_list_are_a_problem_not_a_crash(self):
        problems = self.problems_for(lambda t: t.update(steps=5))
        self.assertTrue(problems)
        self.assertTrue(all(p.startswith("trace one: ") for p in problems))

    def test_step_that_is_not_an_object_is_a_problem_not_a_crash(self):
        self.assertEqual(self.problems_for(lambda t: t.update(steps=[1])), [
            "trace one: step 1 is not an object", "trace one: steps must be numbered 1..1 in order"])

    def test_absolute_paths_and_addresses_in_any_text_fail(self):
        for text in (MAC_HOME + "x/file", "see /home/x", "/private/var/t", "C:\\Users", "<X object at 0x10a2b3c4d>"):
            with self.subTest(text=text):
                self.assertEqual(self.problems_for(lambda t: t["steps"][0].update(output=text)), [
                    "trace one: step 1 output holds an absolute path or a memory address"])
        self.trace["steps"][0]["output"] = "x"
        self.assertEqual(self.problems_for(lambda t: t.update(stdout="example of one " + MAC_HOME + "x\n")), [
            "trace one: stdout holds an absolute path or a memory address"])

    def test_a_real_email_address_in_any_text_fails_without_being_repeated(self):
        message = "holds an email address (only example.com and other example domains may appear)"
        for text in ("to someone@mail.dev.", '{"account_email": "a.b+c@sub.company.co"}', "?email=someone%40mail.dev",
                     "someone@notexample.com", "someone@example.com.evil.io", "someone@mail… [truncated 40 chars]"):
            with self.subTest(text=text):
                self.assertEqual(self.problems_for(lambda t: t["steps"][0].update(input=text)),
                                 [f"trace one: step 1 input {message}"])
        self.trace["steps"][0]["input"] = "x"
        self.assertIn(f"trace one: stdout {message}",
                      self.problems_for(lambda t: t.update(stdout="example of one someone@mail.dev\n")))

    def test_every_text_field_of_every_step_is_searched_for_addresses(self):
        for field in (*verify.TRACE_TEXT_FIELDS, *verify.STEP_TEXT_FIELDS):
            with self.subTest(field=field):
                text = "ok user@example.com then someone@mail.dev"
                trace = {field: text} if field in verify.TRACE_TEXT_FIELDS else {"steps": [{"n": 1}, {"n": 2, field: text}]}
                problems = verify.trace_text_problems("trace one", trace)
                self.assertEqual(len(problems), 1, problems)
                self.assertNotIn("mail.dev", problems[0])

    def test_addresses_with_odd_surroundings_are_still_found(self):
        for text in ("someone@mail.dev-", "someone@mail.dev-2026", "someone@mail.dev.5", "some\\@mail.dev",
                     "a\\nsomeone@mail.dev", "jos\u00e9@mail.dev", "first.last+tag_1@mail.dev",
                     "someone@\u2026 [truncated 9 chars]"):
            with self.subTest(text=text):
                self.assertTrue(verify.holds_real_email(text))

    def test_example_addresses_and_things_that_only_look_like_one_pass(self):
        for text in ("user@example.com", "X@Example.ORG.", "a@mail.example.net", "a@host.test", "a@b.invalid",
                     "left-pad@1.3.0", "@dataclass", "50%40 of them", "me@localhost", "git@github.com:o/r.git",
                     "logo@2x.png", "'x = 1\\n@functools.wraps(f)\\ndef g():'", "a\\\\n@pytest.fixture",
                     "user@example.com-"):
            with self.subTest(text=text):
                self.assertEqual(self.problems_for(lambda t: t["steps"][0].update(output=text)), [])

    def test_a_long_run_of_address_characters_is_searched_quickly(self):
        start = time.monotonic()
        self.assertFalse(verify.holds_real_email("word." * 40000))
        self.assertLess(time.monotonic() - start, 2)

    def test_tokens_must_be_non_negative_ints_under_input_and_output(self):
        self.assertEqual(self.problems_for(lambda t: t["steps"][0].update(tokens={"input": 3, "output": 0})), [])
        message = "trace one: step 1 tokens must be a dict of input/output non-negative integers"
        for bad in ({"input": -1}, {"input": 1.5}, {"input": 1, "cached": 2}, [1, 2], {"output": True}):
            with self.subTest(tokens=bad):
                self.assertEqual(self.problems_for(lambda t: t["steps"][0].update(tokens=bad)), [message])


if __name__ == "__main__":
    unittest.main()
