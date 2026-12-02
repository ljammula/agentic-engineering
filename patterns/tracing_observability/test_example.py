import json
import os
import tempfile
import unittest

from patterns.tracing_observability import example


class TracingTest(unittest.TestCase):
    def test_exact_answer_and_spans(self):
        replies = iter(['{"date":"14 May"}', "The launch date is 14 May."])
        times = iter([10, 15, 20, 29])
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "trace.jsonl")
            spans, answer = example.run(lambda system, prompt: next(replies), "launch: 14 May",
                                       path, lambda: next(times), "trace-1")
            self.assertEqual(answer, "The launch date is 14 May.")
            self.assertEqual([s["name"] for s in spans], ["extract", "summarise"])
            stdout = spans[0]["name"] + "\n  " + spans[1]["name"] + "\nanswer=" + answer
            self.assertEqual(stdout, "extract\n  summarise\nanswer=The launch date is 14 May.")
            self.assertEqual([(s["start_ms"], s["end_ms"]) for s in spans], [(10, 15), (20, 29)])
            self.assertEqual([s["parent_id"] for s in spans], [None, "1"])
            with open(path, encoding="utf-8") as stream:
                saved = [json.loads(line) for line in stream]
            self.assertEqual(saved, spans)
            self.assertTrue(all(s["trace_id"] == "trace-1" and s["error"] is None for s in spans))
            self.assertEqual([s["reply_length"] for s in spans], [17, 26])

    def test_bad_extract_json_is_rejected_and_traced(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "trace.jsonl")
            with self.assertRaisesRegex(example.TraceError, "must be JSON"):
                example.run(lambda system, prompt: "nope", "note", path, iter([1, 2]).__next__, "t")
            with open(path, encoding="utf-8") as stream:
                span = json.loads(stream.read())
            self.assertEqual(span["error"], None)  # the completion succeeded; parsing failed afterward

    def test_missing_or_empty_date_is_rejected(self):
        for reply in ('{}', '{"date":""}', '{"date":3}', '{"date":"May","extra":1}'):
            with self.subTest(reply=reply), self.assertRaises(example.TraceError):
                example.run(lambda system, prompt: reply, "note", os.devnull, iter([1, 2]).__next__, "t")

    def test_wrong_summary_is_rejected(self):
        replies = iter(['{"date":"14 May"}', "The launch date is 15 May."])
        with self.assertRaisesRegex(example.TraceError, "did not preserve"):
            example.run(lambda system, prompt: next(replies), "note", os.devnull, iter([1, 2, 3, 4]).__next__, "t")

    def test_model_exception_is_written_to_span(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "trace.jsonl")
            def fail(system, prompt):
                raise RuntimeError("offline")
            with self.assertRaisesRegex(RuntimeError, "offline"):
                example.run(fail, "note", path, iter([1, 2]).__next__, "t")
            with open(path, encoding="utf-8") as stream:
                span = json.loads(stream.read())
            self.assertEqual(span["error"], "RuntimeError: offline")


if __name__ == "__main__":
    unittest.main()
