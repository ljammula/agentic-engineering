import unittest

from patterns.computer_use import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def __call__(self, system, prompt):
        self.prompts.append(prompt)
        return self.replies.pop(0)


class ComputerUseTest(unittest.TestCase):
    def test_happy_path_submits_ada_on_team(self):
        fake = FakeComplete([
            '{"action":"type","target":"name","text":"Ada Park"}',
            '{"action":"select","target":"plan","text":"Team"}',
            '{"action":"click","target":"submit"}',
            '{"action":"done","target":"submit"}',
        ])
        state = example.run(fake)
        self.assertEqual(state, {"name": "Ada Park", "plan": "Team", "submitted": True})
        stdout = "name=" + state["name"] + "\nplan=" + state["plan"] + "\nsubmitted=" + str(state["submitted"]).lower()
        self.assertEqual(stdout, "name=Ada Park\nplan=Team\nsubmitted=true")
        self.assertIn("- name field [name]", fake.prompts[0])
        self.assertIn("Ada Park", fake.prompts[1])
        self.assertIn("Team", fake.prompts[2])

    def test_parse_action_guards(self):
        bad = ["nothing", "{bad}", '{"action":"fly","target":"name"}',
               '{"action":"type","target":"name"}',
               '{"action":"select","target":"plan"}',
               '{"action":"type","target":"name","text":3}',
               '{"action":"click","target":"submit","text":"extra"}']
        for reply in bad:
            with self.subTest(reply=reply), self.assertRaises(example.ActionError):
                example.parse_action(reply)

    def test_unknown_id_is_rejected(self):
        with self.assertRaisesRegex(example.ActionError, "unknown target"):
            example.apply_action({"name": "", "plan": "", "submitted": False},
                                 {"action": "type", "target": "missing", "text": "Ada"})

    def test_typing_into_button_is_rejected(self):
        with self.assertRaisesRegex(example.ActionError, "type requires"):
            example.apply_action({"name": "", "plan": "", "submitted": False},
                                 {"action": "type", "target": "submit", "text": "Ada"})

    def test_non_dropdown_option_is_rejected(self):
        with self.assertRaisesRegex(example.ActionError, "option is not"):
            example.apply_action({"name": "", "plan": "", "submitted": False},
                                 {"action": "select", "target": "plan", "text": "Gold"})

    def test_empty_typing_and_wrong_select_target_are_rejected(self):
        state = {"name": "", "plan": "", "submitted": False}
        with self.assertRaisesRegex(example.ActionError, "non-empty"):
            example.apply_action(state, {"action": "type", "target": "name", "text": " "})
        with self.assertRaisesRegex(example.ActionError, "select requires"):
            example.apply_action(state, {"action": "select", "target": "name", "text": "Team"})

    def test_cannot_submit_incomplete_form_or_claim_done_early(self):
        state = {"name": "", "plan": "", "submitted": False}
        with self.assertRaisesRegex(example.ActionError, "complete the form"):
            example.apply_action(state, {"action": "click", "target": "submit"})
        with self.assertRaisesRegex(example.ActionError, "done requires"):
            example.apply_action(state, {"action": "done", "target": "submit"})

    def test_invalid_action_gets_error_observation_then_loop_recovers(self):
        fake = FakeComplete([
            '{"action":"type","target":"submit","text":"Ada"}',
            '{"action":"type","target":"name","text":"Ada Park"}',
            '{"action":"select","target":"plan","text":"Team"}',
            '{"action":"click","target":"submit"}',
            '{"action":"done","target":"submit"}',
        ])
        self.assertEqual(example.run(fake)["submitted"], True)
        self.assertIn("Error: type requires", fake.prompts[1])

    def test_step_cap_stops_unfinished_loop(self):
        with self.assertRaisesRegex(example.ActionError, "step limit"):
            example.run(lambda system, prompt: '{"action":"type","target":"name","text":"Ada"}', max_steps=1)


if __name__ == "__main__":
    unittest.main()
