import unittest

from patterns.self_rag import example

Q = "In what year was the Orrin Mill in Vesper Bay built?"


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class SelfRagTest(unittest.TestCase):
    def test_top_docs_ranks_by_overlap(self):
        self.assertEqual(example.top_docs(Q, example.CORPUS)[0], "d2")
        self.assertEqual(example.top_docs("What is 7 times 8?", example.CORPUS), [])

    def test_retrieval_path_returns_cited_answer(self):
        docs = example.top_docs(Q, example.CORPUS)
        labels = ["relevant"] + ["irrelevant"] * (len(docs) - 1)
        fake = FakeComplete(["yes"] + labels + ["Built in 1874 [d2].", "SUPPORTED"])
        self.assertEqual(example.run(fake, Q), (True, "Built in 1874 [d2]."))
        self.assertIn("[d2] The Orrin Mill", fake.calls[len(docs) + 1][1])
        self.assertNotIn("Mill Road", fake.calls[len(docs) + 1][1])

    def test_no_retrieval_skips_the_corpus(self):
        fake = FakeComplete(["No.", "56"])
        self.assertEqual(example.run(fake, "What is 7 times 8?"), (False, "56"))
        self.assertEqual(len(fake.calls), 2)

    def test_unknown_grade_counts_as_irrelevant(self):
        docs = example.top_docs(Q, example.CORPUS)
        fake = FakeComplete(["yes"] + ["maybe"] * len(docs))
        self.assertEqual(example.run(fake, Q), (True, example.NO_INFO))

    def test_not_supported_retries_once_then_gives_up(self):
        docs = example.top_docs(Q, example.CORPUS)
        labels = ["relevant"] + ["irrelevant"] * (len(docs) - 1)
        fake = FakeComplete(["yes"] + labels + ["1900 [d2]", "NOT", "1875 [d2]", "NOT"])
        self.assertEqual(example.run(fake, Q), (True, example.NO_INFO))
        self.assertIn("judged not supported", fake.calls[-2][1])

    def test_retry_can_succeed(self):
        docs = example.top_docs(Q, example.CORPUS)
        labels = ["relevant"] + ["irrelevant"] * (len(docs) - 1)
        fake = FakeComplete(["yes"] + labels + ["1900 [d2]", "NOT", "1874 [d2]", "SUPPORTED"])
        self.assertEqual(example.run(fake, Q), (True, "1874 [d2]"))

    def test_bad_decision_rejected(self):
        with self.assertRaises(example.GuardError):
            example.run(FakeComplete(["RETRIEVE yes please"]), Q)

    def test_citation_outside_relevant_docs_rejected(self):
        docs = example.top_docs(Q, example.CORPUS)
        labels = ["relevant"] + ["irrelevant"] * (len(docs) - 1)
        with self.assertRaises(example.GuardError):
            example.run(FakeComplete(["yes"] + labels + ["1874 [d9]"]), Q)

    def test_uncited_answer_rejected(self):
        docs = example.top_docs(Q, example.CORPUS)
        labels = ["relevant"] + ["irrelevant"] * (len(docs) - 1)
        with self.assertRaises(example.GuardError):
            example.run(FakeComplete(["yes"] + labels + ["1874"]), Q)


if __name__ == "__main__":
    unittest.main()
