import unittest

from patterns.prompt_caching_batch import example


class FakeComplete:
    """Canned replies in order; records every (system, prompt)."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


GOOD = ('Here you go: [{"id": "q1", "answer": 2021}, {"id": "q2", "answer": "90"}, '
        '{"id": "q3", "answer": "Dahlia"}, {"id": "q4", "answer": "Dahlia"}]')


class PromptCachingBatchTest(unittest.TestCase):
    def test_one_call_answers_every_question(self):
        fake = FakeComplete([GOOD])
        self.assertEqual(example.run(fake), (1, {"q1": "2021", "q2": "90", "q3": "Dahlia", "q4": "Dahlia"}))

    def test_every_call_starts_with_the_same_prefix(self):
        fake = FakeComplete(['[{"id": "q1", "answer": "2021"}]', '{"id": "q2", "answer": "90"}',
                             '{"id": "q3", "answer": "Dahlia"}', '{"id": "q4", "answer": "Dahlia"}'])
        example.run(fake)
        self.assertEqual(len(fake.calls), 4)
        self.assertTrue(all(prompt.startswith(example.PREFIX) for _, prompt in fake.calls))
        self.assertTrue(all(system == example.SYSTEM for system, _ in fake.calls))

    def test_unknown_repeated_and_bad_items_are_reasked(self):
        fake = FakeComplete([
            '[{"id": "q1", "answer": "2021"}, {"id": "q1", "answer": "2020"}, {"id": "q9", "answer": "x"},'
            ' {"id": "q2", "answer": ""}, {"id": "q3", "answer": true}, {"id": "q4", "answer": "Dahlia"}]',
            '{"id": "q1", "answer": "2021"}', '{"id": "q2", "answer": 90}', '{"id": "q3", "answer": "Dahlia"}',
        ])
        self.assertEqual(example.run(fake), (4, {"q4": "Dahlia", "q1": "2021", "q2": "90", "q3": "Dahlia"}))
        self.assertIn("Question q1:", fake.calls[1][1])

    def test_unparseable_batch_falls_back_to_one_call_each(self):
        fake = FakeComplete(["sorry", '{"id": "q1", "answer": "2021"}', '{"id": "q2", "answer": "90"}',
                             '{"id": "q3", "answer": "Dahlia"}', '{"id": "q4", "answer": "Dahlia"}'])
        self.assertEqual(example.run(fake)[0], 5)

    def test_retry_with_wrong_id_or_too_long_answer_raises(self):
        for retry in ('{"id": "q2", "answer": "2021"}', '{"id": "q1", "answer": "%s"}' % ("x" * 41)):
            fake = FakeComplete(["[]", retry])
            with self.assertRaisesRegex(example.BatchError, "no valid answer for q1"):
                example.run(fake)


if __name__ == "__main__":
    unittest.main()
