import json
import unittest

from patterns.prompt_chain import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class PromptChainTest(unittest.TestCase):
    def test_happy_path_passes_validated_fields_to_step_two(self):
        fake = FakeComplete([
            '{"item": " oak desk lamp ", "quantity": 3, "city": "Leeds"}',
            "  Three oak desk lamps are on the way to Leeds.  ",
        ])
        out = example.run(fake, "three oak desk lamps to Leeds please")
        self.assertEqual(out, "Three oak desk lamps are on the way to Leeds.")
        self.assertEqual(len(fake.calls), 2)
        self.assertEqual(fake.calls[0][1], "three oak desk lamps to Leeds please")
        self.assertEqual(
            json.loads(fake.calls[1][1]), {"item": "oak desk lamp", "quantity": 3, "city": "Leeds"}
        )
        self.assertNotIn("please", fake.calls[1][1])

    def test_gate_rejects_bad_output_and_skips_step_two(self):
        bad = [
            "Sure! Here you go: {}",
            '{"item": "lamp", "quantity": "3", "city": "Leeds"}',
            '{"item": "lamp", "quantity": 0, "city": "Leeds"}',
            '{"item": "lamp", "quantity": 3, "city": "Leeds", "refund": true}',
        ]
        for reply in bad:
            fake = FakeComplete([reply, "never used"])
            with self.assertRaises(example.GateError, msg=reply):
                example.run(fake, "anything")
            self.assertEqual(len(fake.calls), 1, reply)


if __name__ == "__main__":
    unittest.main()
