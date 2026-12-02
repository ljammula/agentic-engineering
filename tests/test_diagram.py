import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import diagram  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
REFLECTION = [
    "draft --> [1 evaluate] --> grounded | ungrounded",
    "ungrounded --> [2 optimize] --> redraft (once)",
    "redraft --> [3 escalate] --> still ungrounded: person",
]
REFLECTION_DIAGRAM = {"1": {"actor": "model"}, "2": {"actor": "model"}, "3": {"actor": "person"}}


def real_patterns():
    return {p.parent.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(REPO.glob("patterns/*/pattern.json"))}


class StagesTest(unittest.TestCase):
    def test_numbered_stages_in_order_with_their_line(self):
        self.assertEqual(
            diagram.stages(REFLECTION),
            [{"n": 1, "verb": "evaluate", "line": 0}, {"n": 2, "verb": "optimize", "line": 1}, {"n": 3, "verb": "escalate", "line": 2}],
        )

    def test_two_stages_on_one_line(self):
        flow = ["text --> [1 read text] --> [2 extract] --> Claim", "Claim --> [3 check] --> [4 include] --> proposal"]
        got = [(s["n"], s["verb"], s["line"]) for s in diagram.stages(flow)]
        self.assertEqual(got, [(1, "read text", 0), (2, "extract", 0), (3, "check", 1), (4, "include", 1)])

    def test_fallback_uses_middle_segments(self):
        flow = ["goal --> open-ended search --> findings"]
        self.assertEqual(diagram.stages(flow), [{"n": 1, "verb": "open-ended search", "line": 0}])
        self.assertTrue(diagram.uses_fallback(flow))

    def test_fallback_prefers_bracketed_segments(self):
        flow = ["screen --> [observe] --> tree", "action --> [apply] --> updated screen --> repeat"]
        self.assertEqual([s["verb"] for s in diagram.stages(flow)], ["observe", "apply"])

    def test_non_numeric_brackets_do_not_count_as_numbered(self):
        self.assertTrue(diagram.uses_fallback(["input --> [step 1] --> out"]))
        self.assertFalse(diagram.uses_fallback(REFLECTION))

    def test_every_real_flow_has_contiguous_stages(self):
        for pid, p in real_patterns().items():
            numbers = [s["n"] for s in diagram.stages(p["flow"])]
            self.assertEqual(numbers, list(range(1, len(numbers) + 1)), pid)


class LayoutTest(unittest.TestCase):
    def test_lanes_in_fixed_order_only_those_used(self):
        lay = diagram.layout(REFLECTION, REFLECTION_DIAGRAM)
        self.assertEqual(lay["lanes"], ["person", "model"])

    def test_nodes_go_left_to_right_in_their_lane(self):
        lay = diagram.layout(REFLECTION, REFLECTION_DIAGRAM)
        step = diagram.NODE_W + diagram.GAP
        first_x = diagram.GAP
        self.assertEqual([(n["n"], n["actor"], n["x"]) for n in lay["nodes"]],
                         [(1, "model", first_x), (2, "model", first_x + step), (3, "person", first_x + 2 * step)])
        lane_h = diagram.MIN_NODE_H + diagram.LANE_PAD  # short labels: the minimum node height
        top = diagram.LANE_PAD // 2
        self.assertEqual([n["y"] for n in lay["nodes"]], [lane_h + top, lane_h + top, top])

    def test_edges_join_consecutive_stages(self):
        lay = diagram.layout(REFLECTION, REFLECTION_DIAGRAM)
        self.assertEqual(lay["edges"], [{"from": 1, "to": 2}, {"from": 2, "to": 3}])

    def test_single_stage_has_no_edges(self):
        lay = diagram.layout(["goal --> open-ended search --> findings"], {"1": {"actor": "model"}})
        self.assertEqual((lay["lanes"], lay["edges"]), (["model"], []))


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.unit = {"id": "reflection", "flow": REFLECTION, "diagram": REFLECTION_DIAGRAM}
        self.svg = diagram.render_diagram(self.unit)

    def test_title_names_every_stage_and_actor(self):
        self.assertIn("3 stages: 1 evaluate by the model, 2 optimize by the model, 3 escalate by a person", self.svg)
        self.assertIn('role="img" aria-labelledby="dg-reflection-t"', self.svg)

    def test_one_node_per_stage(self):
        self.assertEqual(self.svg.count('class="dg-node"'), 3)
        for n in (1, 2, 3):
            self.assertIn(f'data-stage="{n}"', self.svg)

    def test_shape_per_actor(self):
        flow = ["a --> [1 a] --> [2 b] --> [3 c] --> [4 d] --> [5 e] --> z"]
        acts = ["person", "model", "code", "tool", "gate"]
        lay = diagram.layout(flow, {str(i + 1): {"actor": a} for i, a in enumerate(acts)})
        svg = diagram.render_svg(lay, "t")
        self.assertEqual(svg.count("<ellipse"), 1)  # person
        self.assertEqual(svg.count('<rect class="dg-shape dg-model" x="') , 1)  # model
        self.assertEqual(svg.count("<polygon"), 1)  # gate
        self.assertEqual(svg.count('class="dg-fold"'), 1)  # tool
        self.assertEqual(svg.count("<rect"), 5 + 2)  # five lane bands, the model and the code node

    def test_edges_have_arrowheads(self):
        self.assertEqual(self.svg.count('marker-end="url(#dg-reflection-arrow)"'), 2)

    def test_active_stage_is_marked_only_when_given(self):
        self.assertNotIn("aria-current", self.svg)
        lay = diagram.layout(REFLECTION, REFLECTION_DIAGRAM)
        self.assertEqual(diagram.render_svg(lay, "t", active=2).count('aria-current="step"'), 1)

    def test_more_than_four_stages_scroll_in_a_labelled_region(self):
        flow = [f"x --> [{i} s{i}] --> y" for i in range(1, 6)]
        unit = {"id": "five", "flow": flow, "diagram": {str(i): {"actor": "code"} for i in range(1, 6)}}
        wrap = diagram.render_diagram(unit)
        self.assertIn('role="region" tabindex="0" aria-label=', wrap)

    def test_long_verb_is_wrapped_never_cut(self):
        verb = "give this principal only its tools and nothing else besides what the spec names"
        lay = diagram.layout([f"a --> [1 {verb}] --> b"], {"1": {"actor": "gate"}})
        svg = diagram.render_svg(lay, "t")
        self.assertNotIn("\u2026", svg)
        self.assertEqual(" ".join(diagram.wrap(verb)), verb)
        self.assertGreater(diagram.node_height([(verb, "gate")]), diagram.MIN_NODE_H)

    def test_wrap_keeps_every_word_and_splits_overlong_words(self):
        self.assertEqual(diagram.wrap("evaluate"), ["evaluate"])
        text = "one two three four five six seven eight nine ten eleven twelve"
        self.assertEqual(" ".join(diagram.wrap(text)), text)
        self.assertEqual("".join(diagram.wrap("x" * 50)), "x" * 50)

    def test_nodes_in_one_diagram_share_a_height(self):
        lay = diagram.layout(["a --> [1 ok] --> [2 a long label that needs several wrapped lines here] --> b"],
                             {"1": {"actor": "code"}, "2": {"actor": "code"}})
        height = diagram.node_height([(n["verb"], n["actor"]) for n in lay["nodes"]])
        self.assertEqual(diagram.render_svg(lay, "t").count(f'height="{height}"'), 2)

    def test_bands_are_svg_rects_as_wide_as_the_viewbox_even_for_a_short_flow(self):
        lay = diagram.layout(["a --> [1 ok] --> [2 b] --> z"], {"1": {"actor": "code"}, "2": {"actor": "model"}})
        width, height = diagram._size(lay)
        self.assertGreaterEqual(width, diagram.MIN_W)
        svg = diagram.render_svg(lay, "t")
        self.assertIn(f'viewBox="0 0 {width} {height}" width="{width}" height="{height}"', svg)
        self.assertEqual(svg.count(f'<rect class="dg-band dg-band-'), 2)
        self.assertEqual(svg.count(f'width="{width}" height="{height // 2}"/>'), 2)

    def test_lane_labels_are_an_html_column_one_lane_tall_each(self):
        unit = {"id": "x", "flow": ["a --> [1 ok] --> [2 b] --> z"], "diagram": {"1": {"actor": "code"}, "2": {"actor": "model"}}}
        wrap = diagram.render_diagram(unit)
        lane_h = diagram.MIN_NODE_H + diagram.LANE_PAD
        self.assertEqual(wrap.count(f'style="height:{lane_h}px"'), 2)
        labels = wrap.split('class="dg-labels"')[1].split("</div></div>")[0]
        self.assertIn("<span>Model</span>", labels)
        self.assertLess(wrap.index("dg-labels"), wrap.index("<svg class=\"dg-svg\""))
        self.assertNotIn("dg-lane", wrap.split("<svg class=\"dg-svg\"")[1])  # no labels inside the scroller
        self.assertIn('role="region" tabindex="0"', wrap)

    def test_glyph_symbols_use_the_diagram_shapes(self):
        sprite = diagram.sprite()
        self.assertEqual(sprite.count("<ellipse"), 1)
        self.assertEqual(sprite.count("<polygon"), 1)
        self.assertEqual(sprite.count('class="dg-fold"'), 1)
        self.assertEqual(sprite.count("<rect"), 2)  # model rounded, code sharp
        self.assertEqual(sprite.count(" rx="), 2)  # the ellipse and the one rounded rect

    def test_strip_and_sprite(self):
        strip = diagram.render_strip(self.unit)
        self.assertIn('aria-hidden="true"', strip)
        self.assertEqual(strip.count("<use "), 3)
        self.assertIn('href="#glyph-person"', strip)
        self.assertEqual(diagram.sprite().count("<symbol"), 5)
        self.assertEqual(diagram.render_strip({"id": "x", "flow": []}), "")


class RealPatternsTest(unittest.TestCase):
    def test_no_real_label_needs_more_than_four_lines(self):
        for pid, p in real_patterns().items():
            for s in diagram.stages(p["flow"]):
                actor = p["diagram"][str(s["n"])]["actor"]
                self.assertLessEqual(len(diagram.wrap(s["verb"], diagram.chars_for(actor))), 4, (pid, s["verb"]))

    def test_every_real_pattern_renders_one_node_per_stage(self):
        for pid, p in real_patterns().items():
            unit = {"id": pid, "flow": p["flow"], "diagram": p["diagram"]}
            svg = diagram.render_diagram(unit)
            self.assertEqual(svg.count('class="dg-node"'), len(diagram.stages(p["flow"])), pid)

    def test_fallback_patterns_are_the_three_known(self):
        got = sorted(pid for pid, p in real_patterns().items() if diagram.uses_fallback(p["flow"]))
        self.assertEqual(got, ["computer_use", "exploration", "tracing_observability"])


if __name__ == "__main__":
    unittest.main()
