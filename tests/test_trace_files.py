import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import trace_files  # noqa: E402


def trace(*pairs, model="m"):
    return {"source": "live", "model": model, "outcome": "ok",
            "steps": [{"n": i, "actor": a, "name": n} for i, (a, n) in enumerate(pairs, 1)]}


DIAGRAM = {"1": {"steps": [1]}, "2": {"steps": [2, 4]}, "3": {"steps": [3]}}


class AlternateStagesTest(unittest.TestCase):
    def test_a_name_mapped_once_and_unmapped_once_in_the_primary_lights_nothing(self):
        # reflection: the first draft (`run`) lights no stage, the redraft (`run`) lights stage 2
        primary = {"steps": [{"n": 1, "actor": "model", "name": "run"}, {"n": 2, "actor": "model", "name": "evaluate"},
                             {"n": 3, "actor": "model", "name": "run"}]}
        alt = {"steps": [{"n": 1, "actor": "model", "name": "run"}, {"n": 2, "actor": "model", "name": "evaluate"}]}
        diagram = {"1": {"steps": [2]}, "2": {"steps": [3]}}
        self.assertEqual(trace_files.alternate_stages(diagram, primary, alt), {"1": 1})

    def test_a_step_lights_the_stage_of_the_same_actor_and_name_in_the_primary(self):
        primary = trace(("model", "ask"), ("code", "check"), ("model", "fix"), ("code", "check"))
        alt = trace(("model", "ask"), ("code", "check"), ("code", "check"), ("model", "fix"))
        self.assertEqual(trace_files.alternate_stages(DIAGRAM, primary, alt), {"0": 1, "1": 2, "2": 2, "3": 3})

    def test_repeated_names_match_by_occurrence_and_past_the_count_only_a_shared_stage(self):
        # prompt_chain: two model steps named `run` in stages 2 and 4
        primary = trace(("model", "ask"), ("model", "ask"), ("code", "check"))
        diagram = {"1": {"steps": [1]}, "2": {"steps": [2]}, "3": {"steps": [3]}}
        alt = trace(("model", "ask"), ("model", "ask"), ("model", "ask"), ("code", "check"), ("code", "check"))
        self.assertEqual(trace_files.alternate_stages(diagram, primary, alt), {"0": 1, "1": 2, "3": 3, "4": 3})

    def test_an_unknown_name_and_a_different_actor_light_nothing(self):
        primary = trace(("model", "ask"), ("code", "check"))
        diagram = {"1": {"steps": [1]}, "2": {"steps": [2]}}
        alt = trace(("model", "other"), ("tool", "check"), ("code", "check"))
        self.assertEqual(trace_files.alternate_stages(diagram, primary, alt), {"2": 2})

    def test_a_primary_step_no_stage_lists_is_not_a_source(self):
        primary = trace(("model", "ask"), ("code", "done"))
        alt = trace(("code", "done"), ("model", "ask"))
        self.assertEqual(trace_files.alternate_stages({"1": {"steps": [1]}}, primary, alt), {"1": 1})

    def test_no_diagram_maps_nothing(self):
        t = trace(("model", "ask"))
        self.assertEqual(trace_files.alternate_stages(None, t, t), {})


class TraceScriptTest(unittest.TestCase):
    def test_without_alternates_the_script_is_the_primary_alone(self):
        t = trace(("model", "ask"))
        plain = trace_files.trace_script("p", t)
        self.assertEqual(trace_files.trace_script("p", t, {}, DIAGRAM), plain)
        self.assertNotIn("alternates", plain)

    def test_alternates_are_sorted_by_label_with_player_fields_and_stages(self):
        primary = trace(("model", "ask"), ("code", "check"))
        extra = {"b-run": trace(("code", "check"), model="x:b"), "a-run": trace(("model", "ask"), model="x:a")}
        extra["a-run"]["stdout"] = "not a player field"
        diagram = {"1": {"steps": [1]}, "2": {"steps": [2]}}
        text = trace_files.trace_script("p", primary, extra, diagram)
        body = json.loads(text.split('["p"]=')[1].rstrip(";\n"))
        self.assertEqual([a["label"] for a in body["alternates"]], ["a-run", "b-run"])
        self.assertEqual(body["alternates"][0], {
            "label": "a-run", "source": "live", "model": "x:a", "outcome": "ok",
            "steps": [{"n": 1, "actor": "model", "name": "ask"}], "step_stages": {"0": 1}})
        self.assertEqual(body["alternates"][1]["step_stages"], {"0": 2})


if __name__ == "__main__":
    unittest.main()
