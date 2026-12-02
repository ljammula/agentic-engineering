import re
import unittest

from patterns.retrieval import compare, example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class CompareTest(unittest.TestCase):
    def test_forty_documents_and_fifteen_questions_with_unique_ids(self):
        self.assertEqual(list(compare.CORPUS), [f"d{i}" for i in range(1, 41)])
        self.assertEqual(len({c["id"] for c in compare.CASES}), 15)
        self.assertEqual(len({c["doc"] for c in compare.CASES}), 15)

    def test_each_fact_is_in_exactly_its_document_and_in_no_other(self):
        for case in compare.CASES:
            holders = [i for i, text in compare.CORPUS.items() if re.search(case["answer"], text, re.IGNORECASE)]
            self.assertEqual(holders, [case["doc"]], case["id"])

    def test_the_facts_are_the_ones_the_questions_ask_for(self):
        literal = {  # case id -> the fact, written here from the question and checked against the document text
            "rt01": "06:30", "rt02": "2,300 kilograms", "rt03": "14 people", "rt04": "14 weeks", "rt05": "56 spaces",
            "rt06": "18 florins", "rt07": "last Friday", "rt08": "1,850", "rt09": "1887", "rt10": "41 members",
            "rt11": "11.6 kilometres", "rt12": "3 metres deep", "rt13": "9 florins", "rt14": "412 millimetres",
            "rt15": "140 tonnes",
        }
        for case in compare.CASES:
            self.assertIn(literal[case["id"]], compare.CORPUS[case["doc"]], case["id"])

    def test_without_puts_every_document_in_one_prompt(self):
        fake = FakeComplete(["The bell rings at 06:30 [d3]."])
        case = compare.CASES[0]
        self.assertEqual(compare.without(fake, case), "The bell rings at 06:30 [d3].")
        system, prompt = fake.calls[0]
        self.assertEqual(system, example.SYSTEM)
        self.assertEqual(prompt.count("\n[d"), 40)
        self.assertIn("[d40] Pellowick had 5,930 residents", prompt)
        self.assertTrue(prompt.endswith(f"Question: {case['question']}"))

    def test_with_pattern_gives_the_model_only_retrieved_documents_and_checks_citations(self):
        case = compare.CASES[0]
        fake = FakeComplete(["06:30 [d3]"])
        self.assertEqual(compare.with_pattern(fake, case), "06:30 [d3]")
        self.assertEqual(fake.calls[0][1].count("\n["), 3)  # exactly the top three documents
        self.assertIn("[d3] The Tuesday market", fake.calls[0][1])
        with self.assertRaises(example.CitationError):
            compare.with_pattern(FakeComplete(["06:30"]), case)

    def test_correct_looks_for_the_fact_and_ignores_citation_markers(self):
        case = {"answer": r"\b3 ?(m\b|metre)"}
        self.assertTrue(compare.correct("It is 3 metres deep [d2].", case))
        self.assertFalse(compare.correct("The wrong document says 6 metres [d3].", case))
        self.assertFalse(compare.correct("Not stated [d3].", case))
        self.assertTrue(compare.correct("14 PEOPLE", {"answer": "14 people"}))


if __name__ == "__main__":
    unittest.main()
