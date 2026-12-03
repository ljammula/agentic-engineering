import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pattern_pages  # noqa: E402

SITE = "https://example.org/hub/"
BAD = '<b>"x"&</b>'


def entry(**over):
    base = {
        "id": "one", "title": "Native one", "summary": "Sum.", "problem": "Prob.",
        "flow": ["a --> b", "b --> c"], "use_when": "when", "not_for": "never", "cost": "cheap",
        "references": [{"title": "Ref", "url": "https://example.org/r", "kind": "post", "year": 2024}],
    }
    return {**base, **over}


class RenderTest(unittest.TestCase):
    def test_every_field_is_escaped(self):
        e = entry(title=BAD, summary=BAD, problem=BAD, flow=[BAD], use_when=BAD, not_for=BAD, cost=BAD,
                  references=[{"title": BAD, "url": 'https://x.org/"a', "kind": BAD, "year": 1}])
        page = pattern_pages.render(e, SITE)
        self.assertNotIn("<b>", page)
        self.assertNotIn('https://x.org/"a', page)
        self.assertIn("&lt;b&gt;&quot;x&quot;&amp;&lt;/b&gt;", page)

    def test_no_script_or_inline_handler(self):
        page = pattern_pages.render(entry(), SITE)
        self.assertNotIn("<script", page)
        self.assertNotIn(" onclick", page)

    def test_share_meta_has_the_right_urls(self):
        page = pattern_pages.render(entry(), SITE)
        self.assertIn("<title>Native one - Agentic engineering, measured</title>", page)
        self.assertIn('<meta property="og:url" content="https://example.org/hub/p/one.html">', page)
        self.assertIn('<meta property="og:image" content="https://example.org/hub/og.png">', page)
        self.assertIn('<meta name="description" content="Sum.">', page)
        self.assertIn('<meta name="twitter:card" content="summary_large_image">', page)
        self.assertIn('<link rel="stylesheet" href="../style.css">', page)
        self.assertTrue(page.startswith("<!doctype html>"))

    def test_links_back_into_the_hub(self):
        page = pattern_pages.render(entry(), SITE)
        self.assertIn('href="../index.html#u-one"', page)
        self.assertIn('href="../index.html#map"', page)

    def test_references_open_safely(self):
        self.assertIn('<a href="https://example.org/r" rel="noopener">Ref</a>', pattern_pages.render(entry(), SITE))

    def test_flow_is_an_ordered_list(self):
        self.assertIn("<ol><li>a --&gt; b</li><li>b --&gt; c</li></ol>", pattern_pages.render(entry(), SITE))

    def test_empty_sections_are_omitted(self):
        page = pattern_pages.render(entry(use_when="", cost=None, references=[], flow=[]), SITE)
        for heading in ("Use it when", "Cost", "References", "Flow"):
            self.assertNotIn(f"<h2>{heading}</h2>", page)
        self.assertIn("<h2>Problem</h2>", page)


if __name__ == "__main__":
    unittest.main()
