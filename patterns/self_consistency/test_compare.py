import unittest

from patterns.self_consistency import compare

# Each expected value is recomputed here from the problem text, independently of the case's literal answer.
EXPECTED = {
    "sc01": 8 * 24 * 3 // 4 * 50 // 100 + 8 * 24 // 4 * 25 // 100,
    "sc02": 84 * 5 // 2 + 96 * 3 // 4,
    "sc03": 10 + (600 - (150 + 15 * 10)) // 25,
    "sc04": (4000 - 4000 * 20 // 100) - (4000 - 4000 * 20 // 100) * 15 // 100 - (
        (4000 - 4000 * 20 // 100) - (4000 - 4000 * 20 // 100) * 15 // 100) // 10,
    "sc05": min(1200 // 180, 450 // 90) * 12,
    "sc06": 80 * 125 * 80 * 105 // 10**6,
    "sc07": 160 * 115 // 100 // (1 + 3 + 4) * 4,
    "sc08": 5 * 400 // 4 + 3 * 400 // 5,
    "sc09": (1200 - 1200 * 35 // 100) // 5,
    "sc10": 40 * 18 + (9 + 9 + 8 + 10 + 12 + 5 - 40) * 27,
    "sc11": 3 * 25 + 4 * (0 + 2 + 4),
    "sc12": next(t for t in range(100) if 40 - 2 * t == 2 * (24 - 3 * t)),
    "sc13": (18 - 2) * (12 - 2),
    "sc14": (2000 * 11 // 10 * 11 // 10 + 580) * 12 // 10,
    "sc15": 7 * 82 - 6 * 80,
    "sc16": next(4 * s + 10 for s in range(1, 100) if 2 * (4 * s + 6) == 5 * (s + 6)),
    "sc17": 30 * 20 // 12 - 30,
    "sc18": 60 + 3 * 60 // 2,  # 1 h together does 1/6 + 1/3 = 1/2; Ben alone needs half of his 3 h
    "sc19": 800 * 75 // 1000 * 160 // 100,
    "sc20": sum(12 + 2 * row for row in range(30)) * 80 // 100 * 15,
}


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class CompareTest(unittest.TestCase):
    def test_every_case_answer_matches_the_independent_computation(self):
        self.assertEqual({c["id"]: c["answer"] for c in compare.CASES}, EXPECTED)

    def test_ids_are_unique_and_there_are_twenty(self):
        ids = [c["id"] for c in compare.CASES]
        self.assertEqual(len(ids), 20)
        self.assertEqual(len(set(ids)), 20)

    def test_without_is_one_call_with_the_example_system(self):
        fake = FakeComplete(["think\nAnswer: 84"])
        case = compare.CASES[0]
        self.assertEqual(compare.without(fake, case), "think\nAnswer: 84")
        self.assertEqual(fake.calls, [(compare.SYSTEM, case["question"])])

    def test_with_pattern_takes_five_samples_and_the_majority(self):
        fake = FakeComplete(["Answer: 7", "Answer: 84", "Answer: 84", "Answer: 83", "Answer: 84"])
        answer = compare.with_pattern(fake, compare.CASES[0])
        self.assertEqual(len(fake.calls), 5)
        self.assertEqual(answer, "Answer: 84")
        self.assertTrue(compare.correct(answer, compare.CASES[0]))

    def test_correct_compares_the_extracted_number_only(self):
        case = {"answer": 1071}
        self.assertTrue(compare.correct("so\nAnswer: $1,071", case))
        self.assertTrue(compare.correct("Answer: 1071.0", case))
        self.assertFalse(compare.correct("Answer: 1070", case))
        self.assertFalse(compare.correct("1071 but no answer line", case))


if __name__ == "__main__":
    unittest.main()
