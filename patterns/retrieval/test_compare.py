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
    def test_fifteen_easy_and_twenty_hard_questions_with_unique_ids(self):
        self.assertEqual(list(compare.CORPUS), [f"d{i}" for i in range(1, 41)])
        self.assertEqual(list(compare.HARD_CORPUS), [f"d{i}" for i in range(1, 601)])
        self.assertEqual([c["id"] for c in compare.CASES], [f"rt{i:02d}" for i in range(1, 36)])
        self.assertEqual([c["tier"] for c in compare.CASES], ["easy"] * 15 + ["hard"] * 20)
        self.assertEqual(len({(c["tier"], c["doc"]) for c in compare.CASES}), 35)

    def test_each_fact_is_in_exactly_its_document_and_in_no_other(self):
        for case in compare.CASES:
            corpus = compare.corpus(case)
            holders = [i for i, text in corpus.items() if re.search(case["answer"], text, re.IGNORECASE)]
            self.assertEqual(holders, [case["doc"]], case["id"])

    def test_hard_documents_differ_from_their_siblings_only_in_town_and_number(self):
        for case in (c for c in compare.CASES if c["tier"] == "hard"):
            town = re.search(r"the (\w+) ", case["question"]).group(1)
            text = compare.HARD_CORPUS[case["doc"]]
            self.assertIn(f"The {town} ", text, case["id"])
            shape = re.sub(r"The \w+ |[\d,]+", "", text)
            siblings = [t for t in compare.HARD_CORPUS.values() if re.sub(r"The \w+ |[\d,]+", "", t) == shape]
            self.assertEqual(len(siblings), 25, case["id"])

    def test_bm25_keeps_every_hard_answer_document_in_the_top_three(self):
        # the tier tests the whole-corpus arm, not a retrieval miss: the with arm always gets the right document
        for case in (c for c in compare.CASES if c["tier"] == "hard"):
            self.assertIn(case["doc"], example.retrieve(case["question"], compare.HARD_CORPUS), case["id"])

    def test_the_facts_are_the_ones_the_questions_ask_for(self):
        literal = {  # case id -> the fact, written here from the question and checked against the document text
            "rt01": "06:30", "rt02": "2,300 kilograms", "rt03": "14 people", "rt04": "14 weeks", "rt05": "56 spaces",
            "rt06": "18 florins", "rt07": "last Friday", "rt08": "1,850", "rt09": "1887", "rt10": "41 members",
            "rt11": "11.6 kilometres", "rt12": "3 metres deep", "rt13": "9 florins", "rt14": "412 millimetres",
            "rt15": "140 tonnes",
        }
        for case in (c for c in compare.CASES if c["tier"] == "easy"):
            self.assertIn(literal[case["id"]], compare.CORPUS[case["doc"]], case["id"])

    def test_a_hard_answer_is_the_only_number_in_the_document_that_holds_every_word_of_the_question(self):
        skip = {"many", "does", "did", "have", "sell"}  # question words, and the one verb whose stem changes (sold)
        for case in (c for c in compare.CASES if c["tier"] == "hard"):
            text = compare.HARD_CORPUS[case["doc"]]
            words = [w for w in re.findall(r"[A-Za-z]{4,}", case["question"]) if w.lower() not in skip]
            for word in words:  # a 4-letter stem, so carry/carries and count/counted match
                self.assertIn(word.lower()[:4], text.lower(), (case["id"], word))
            numbers = re.findall(r"\d[\d,]*", text)
            self.assertEqual(len(numbers), 1, case["id"])
            self.assertRegex(numbers[0], f"^{case['answer']}$", case["id"])

    def test_without_puts_every_document_in_one_prompt(self):
        fake = FakeComplete(["The bell rings at 06:30 [d3]."])
        case = compare.CASES[0]
        self.assertEqual(compare.without(fake, case), "The bell rings at 06:30 [d3].")
        system, prompt = fake.calls[0]
        self.assertEqual(system, example.SYSTEM)
        self.assertEqual(prompt.count("\n[d"), 40)
        self.assertIn("[d40] Pellowick had 5,930 residents", prompt)
        self.assertTrue(prompt.endswith(f"Question: {case['question']}"))

    def test_without_puts_the_hard_corpus_in_one_prompt_for_a_hard_case(self):
        fake = FakeComplete(["n/a"])
        case = next(c for c in compare.CASES if c["tier"] == "hard")
        compare.without(fake, case)
        self.assertEqual(fake.calls[0][1].count("\n[d"), 600)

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
