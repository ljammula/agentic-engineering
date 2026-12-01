import unittest

from patterns.retrieval import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class RetrievalTest(unittest.TestCase):
    def test_retrieve_ranks_the_stay_limit_first(self):
        ids = example.retrieve("How many nights may a visitor stay at the Grebe Hostel?", example.CORPUS)
        self.assertEqual(len(ids), 3)
        self.assertEqual(ids[0], "d2")

    def test_happy_path_puts_only_retrieved_documents_in_the_prompt(self):
        fake = FakeComplete(["  A visitor may stay at most 4 nights [d2].  "])
        out = example.run(fake, "How many nights may a visitor stay at the Grebe Hostel?")
        self.assertEqual(out, "A visitor may stay at most 4 nights [d2].")
        prompt = fake.calls[0][1]
        self.assertIn("[d2] A visitor to the Quillfeather Observatory may stay at most 4 nights", prompt)
        self.assertNotIn("Puffin", prompt)
        self.assertEqual(prompt.count("\n[d"), 3)

    def test_answer_with_no_citation_is_rejected(self):
        with self.assertRaises(example.CitationError):
            example.run(FakeComplete(["Four nights."]), "How many nights may a visitor stay at the Grebe Hostel?")

    def test_answer_citing_a_document_not_retrieved_is_rejected(self):
        with self.assertRaises(example.CitationError) as ctx:
            example.run(FakeComplete(["Four nights [d8]."]), "How many nights may a visitor stay at the Grebe Hostel?")
        self.assertIn("d8", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
