import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
from helpers import make_site  # noqa: E402


class BuildTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = make_site(self._tmp.name)
        build.write(self.root)

    def tearDown(self):
        self._tmp.cleanup()

    def test_fresh_build_is_not_stale(self):
        self.assertEqual(build.stale(self.root), [])

    def test_check_names_a_stale_file(self):
        (self.root / "docs" / "style.css").write_text("body{}")
        self.assertEqual(build.stale(self.root), ["style.css"])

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

    def test_every_unit_has_a_container_and_card(self):
        page = (self.root / "docs" / "index.html").read_text()
        for unit in ("one", "two"):
            self.assertIn(f'id="u-{unit}"', page)
            self.assertIn(f'href="#u-{unit}"', page)

    def test_verdict_label_and_data_script(self):
        page = (self.root / "docs" / "index.html").read_text()
        self.assertIn('class="badge verdict-win">win<', page)
        self.assertIn('<script type="application/json" id="data">', page)
        self.assertNotIn("traces", page)

    def test_quiz_script_is_classic_and_exposes_window_quiz(self):
        js = (self.root / "docs" / "quiz.js").read_text()
        self.assertNotIn("export ", js)
        self.assertIn("window.Quiz = {", js)
        self.assertIn("buildDeck", js)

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


if __name__ == "__main__":
    unittest.main()
