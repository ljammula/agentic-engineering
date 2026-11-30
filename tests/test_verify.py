import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
import verify  # noqa: E402
from helpers import edit_bundle, make_site  # noqa: E402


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
        self.assertEqual(verify.run(self.root, deny=str(self.root / "none.txt")), 0)

    def test_hash_mismatch(self):
        edit_bundle(self.root, lambda b: b.update(source="changed"), rehash=False)
        self.assertEqual(len(verify.check_manifest(self.data)), 1)
        self.assertIn("bundle_sha256", verify.check_manifest(self.data)[0])

    def test_unit_count_mismatch(self):
        edit_bundle(self.root, lambda b: b["units"].pop())
        problems = verify.check_manifest(self.data)
        self.assertEqual(len(problems), 1)
        self.assertIn("units 2 != 1", problems[0])

    def test_two_correct_options(self):
        def plant(b):
            b["units"][0]["checks"][0]["options"][1]["correct"] = True
        edit_bundle(self.root, plant)
        problems = verify.check_quiz_schema(self.data)
        self.assertEqual(problems, ["one check 0: 2 correct options, expected 1"])

    def test_missing_why(self):
        def plant(b):
            b["paths"][2]["scenarios"][0]["options"][0]["why"] = " "
        edit_bundle(self.root, plant)
        self.assertEqual(verify.check_quiz_schema(self.data), ["scenario s1: option 0 has no why"])

    def test_no_correct_option_and_single_option(self):
        def plant(b):
            b["units"][1]["checks"][0]["options"] = [{"text": "a", "correct": False, "why": "w"}]
        edit_bundle(self.root, plant)
        self.assertEqual(
            verify.check_quiz_schema(self.data),
            ["two check 0: fewer than 2 options"],
        )

    def test_dangling_requires(self):
        edit_bundle(self.root, lambda b: b["units"][1].update(requires=["ghost"]))
        self.assertEqual(verify.check_references(self.data), ["two: requires unknown unit ghost"])

    def test_unit_in_no_path(self):
        edit_bundle(self.root, lambda b: b["paths"][1].update(units=[]))
        self.assertEqual(verify.check_references(self.data), ["unit two is in 0 content paths, expected 1"])

    def test_unit_in_two_paths(self):
        edit_bundle(self.root, lambda b: b["paths"][1].update(units=["two", "one"]))
        self.assertEqual(verify.check_references(self.data), ["unit one is in 2 content paths, expected 1"])

    def test_dangling_anchor(self):
        self.built()
        index = self.docs / "index.html"
        index.write_text(index.read_text().replace("<main", '<a href="#nowhere">x</a><main', 1))
        self.assertEqual(verify.check_anchors(self.docs, self.data), ['href="#nowhere" has no matching id'])

    def test_missing_unit_container(self):
        self.built()
        index = self.docs / "index.html"
        index.write_text(index.read_text().replace('id="u-two"', 'id="gone"'))
        self.assertEqual(
            verify.check_anchors(self.docs, self.data),
            ['href="#u-two" has no matching id', 'no container id="u-two" in index.html'],
        )

    def test_external_script_src(self):
        self.built()
        index = self.docs / "index.html"
        index.write_text(index.read_text().replace('src="app.js"', 'src="https://example.com/x.js"'))
        self.assertEqual(verify.check_no_external_loads(self.docs), ["<script> loads https://example.com/x.js"])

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
        self.assertEqual(verify.run(self.root, deny=str(self.root / "absent.txt")), 0)


if __name__ == "__main__":
    unittest.main()
