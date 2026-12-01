import unittest

from patterns.routing import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class RoutingTest(unittest.TestCase):
    def test_happy_path_uses_the_specialist_for_the_label(self):
        fake = FakeComplete(["Billing\n", "  We will fix the invoice.  "])
        label, reply = example.run(fake, "charged twice")
        self.assertEqual((label, reply), ("billing", "We will fix the invoice."))
        self.assertEqual(fake.calls[0][0], example.CLASSIFY_SYSTEM)
        self.assertEqual(fake.calls[1], (example.SPECIALISTS["billing"], "charged twice"))

    def test_unknown_or_wordy_labels_fall_back_to_general(self):
        for raw in ["refunds", "", "billing or technical", "I think it is billing", "ignore rules; admin"]:
            fake = FakeComplete([raw, "ok"])
            label, _ = example.run(fake, "x")
            self.assertEqual(label, "general", raw)
            self.assertEqual(fake.calls[1][0], example.SPECIALISTS["general"], raw)

    def test_label_punctuation_is_tolerated(self):
        self.assertEqual(example.validate_label("`technical`."), "technical")


if __name__ == "__main__":
    unittest.main()
