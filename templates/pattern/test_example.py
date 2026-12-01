import unittest

from patterns.__ID__ import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class ExampleTest(unittest.TestCase):
    def test_happy_path(self):
        fake = FakeComplete(["  a reply  "])
        self.assertEqual(example.run(fake, "input"), "a reply")
        self.fail("TODO: assert the exact expected output and what the model was sent")

    def test_guard_rejects_bad_model_output(self):
        with self.assertRaises(example.GuardError):
            example.run(FakeComplete(["  "]), "input")


if __name__ == "__main__":
    unittest.main()
