import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pattern_pages  # noqa: E402

SITE = "https://example.org/hub/"
GOLDEN = (
    '<!doctype html>\n'
    '<html lang="en">\n'
    '<head>\n'
    '<meta charset="utf-8">\n'
    '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
    '<meta name="color-scheme" content="light dark">\n'
    '<title>Native one - Agentic engineering, measured</title>\n'
    '<meta name="description" content="Sum.">\n'
    '<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' viewBox=\'0 0 16 16\'%3E%3Crect width=\'16\' height=\'16\' rx=\'3\' fill=\'%230d1117\'/%3E%3Cpath d=\'M3 12V8h2v4zm4 0V5h2v7zm4 0V3h2v9z\' fill=\'%2379c0ff\'/%3E%3C/svg%3E">\n'
    '<meta property="og:type" content="website">\n'
    '<meta property="og:title" content="Native one - Agentic engineering, measured">\n'
    '<meta property="og:description" content="Sum.">\n'
    '<meta property="og:url" content="https://example.org/hub/p/one.html">\n'
    '<meta property="og:image" content="https://example.org/hub/og.png">\n'
    '<meta property="og:image:width" content="1200">\n'
    '<meta property="og:image:height" content="630">\n'
    '<meta name="twitter:card" content="summary_large_image">\n'
    '<link rel="stylesheet" href="../style.css">\n'
    '</head>\n'
    '<body>\n'
    '<main class="pattern-page">\n'
    '<p><a href="../index.html#map">All patterns</a></p>\n'
    '<h1>Native one</h1>\n'
    '<p class="unit-summary">Sum.</p>\n'
    '<section><h2>Problem</h2><p>Prob.</p></section>\n'
    '<section><h2>Flow</h2><ol><li>a --&gt; b</li><li>b --&gt; c</li></ol></section>\n'
    '<section><h2>Use it when</h2><p>when</p></section>\n'
    '<section><h2>Not for</h2><p>never</p></section>\n'
    '<section><h2>Cost</h2><p>cheap</p></section>\n'
    '<section><h2>References</h2><ul class="linklist"><li><a href="https://example.org/r" rel="noopener">Ref</a> <span class="muted">(post, 2024)</span></li></ul></section>\n'
    '<p><a class="hub-link" href="../index.html#u-one">Open in the hub: concept, quiz, recorded run and measured results</a></p>\n'
    '</main>\n'
    '</body>\n'
    '</html>\n'
)

BAD = '<b>"x"&</b>'


def entry(**over):
    base = {
        "id": "one", "title": "Native one", "summary": "Sum.", "problem": "Prob.",
        "flow": ["a --> b", "b --> c"], "use_when": "when", "not_for": "never", "cost": "cheap",
        "references": [{"title": "Ref", "url": "https://example.org/r", "kind": "post", "year": 2024}],
    }
    return {**base, **over}


LESSON = {"data": '{"units":[{"id":"one"}]}', "diagram": '<div class="dg-wrap">D</div>', "sprite": '<svg class="dg-sprite"></svg>'}


class RenderTest(unittest.TestCase):
    def test_without_a_lesson_the_page_is_unchanged(self):
        self.assertEqual(pattern_pages.render(entry(), SITE), GOLDEN)
        self.assertEqual(pattern_pages.render(entry(), SITE, None), GOLDEN)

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


class LessonTest(unittest.TestCase):
    def setUp(self):
        self.page = pattern_pages.render(entry(), SITE, LESSON)

    def test_body_declares_the_page_kind_and_base(self):
        self.assertIn('<body data-page="pattern" data-base="../">', self.page)

    def test_the_way_back_stays_outside_the_reading_copy(self):
        page = self.page
        back = page.index('<a href="../index.html#map">All patterns</a>')
        self.assertLess(back, page.index('<div id="reading-copy">'))
        self.assertEqual(page.count("All patterns</a>"), 1)

    def test_reading_copy_is_wrapped_and_visible(self):
        copy = self.page.split('<div id="reading-copy">')[1].split("</div>")[0]
        self.assertNotIn("hidden", self.page.split('<div id="reading-copy">')[0][-5:])
        for text in ("<h1>Native one</h1>", "<h2>Problem</h2>", "<h2>References</h2>", 'href="../index.html#u-one"'):
            self.assertIn(text, copy)

    def test_hidden_article_follows_the_copy_and_holds_the_diagram(self):
        article = ('<article class="unit lesson-page" id="u-one" data-unit="one" hidden>'
                   '<div class="dg-wrap">D</div></article>')
        self.assertIn(article, self.page)
        self.assertLess(self.page.index("</main>"), self.page.index(article))

    def test_data_block_and_scripts_come_in_order(self):
        data = '<script type="application/json" id="data">{"units":[{"id":"one"}]}</script>'
        names = ("quiz", "search", "review", "compare", "diagram", "player", "player_view", "explain", "app")
        tags = [f'<script src="../{n}.js"></script>' for n in names]
        positions = [self.page.index(t) for t in [data] + tags]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(self.page.count("<script"), 1 + len(names))
        self.assertNotIn("hero", self.page.split(data)[1])


if __name__ == "__main__":
    unittest.main()
