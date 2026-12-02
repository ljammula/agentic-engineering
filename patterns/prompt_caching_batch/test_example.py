import json
import unittest

from patterns.prompt_caching_batch import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class PromptCachingBatchTest(unittest.TestCase):
    def test_happy_path_exact_answers_single_call_and_stable_prefix(self):
        fake = FakeComplete(['[{"id":"a","answer":"2020"},{"id":"b","answer":"2021"},'
                             '{"id":"c","answer":"2022"}]'])
        calls, answers = example.run(fake)
        self.assertEqual((calls, answers), (1, ["2020", "2021", "2022"]))
        stdout = "calls=" + str(calls) + "\nanswers=" + ", ".join(answers)
        self.assertEqual(stdout, "calls=1\nanswers=2020, 2021, 2022")
        self.assertTrue(fake.calls[0][1].startswith(example.SHARED))

    def test_missing_invalid_and_out_of_order_batch_items_are_reasked(self):
        fake = FakeComplete([
            '[{"id":"b","answer":"2021"},{"id":"a","answer":"wrong"},{"id":"c","answer":"2022"}]',
            '{"id":"a","answer":"2020"}',
            '{"id":"b","answer":"2021"}',
        ])
        calls, answers = example.run(fake)
        self.assertEqual((calls, answers), (3, ["2020", "2021", "2022"]))
        self.assertTrue(fake.calls[0][1].startswith(example.SHARED))
        self.assertTrue(fake.calls[1][1].startswith(example.SHARED))

    def test_bad_batch_shape_reasks_each_question(self):
        replies = ['{"id":"a","answer":"2020"}'] + [
            '{"id":"%s","answer":"%s"}' % (key, value)
            for key, value in example.EXPECTED.items()
        ]
        fake = FakeComplete(replies)
        self.assertEqual(example.run(fake), (4, ["2020", "2021", "2022"]))

    def test_invalid_items_and_unhashable_ids_are_ignored_then_reasked(self):
        fake = FakeComplete([
            '[null,{}, {"id":[],"answer":"2022"}]',
            '{"id":"a","answer":"2020"}',
            '{"id":"b","answer":"2021"}',
            '{"id":"c","answer":"2022"}',
        ])
        self.assertEqual(example.run(fake), (4, ["2020", "2021", "2022"]))

    def test_bad_individual_reply_fails(self):
        fake = FakeComplete(['[]', '{"id":"a","answer":"wrong"}'])
        with self.assertRaisesRegex(example.BatchError, "invalid individual answer"):
            example.run(fake)

    def test_json_parser_rejects_missing_array(self):
        with self.assertRaisesRegex(ValueError, "expected a JSON array"):
            example.json_value("no array here")


if __name__ == "__main__":
    unittest.main()
