import unittest

from patterns.agent_loop import compare

# Each expected value is recomputed here from the numbers in the case's facts, independently of its literal answer.
EXPECTED = {
    "al01": 4862 * 735 - 128450,
    "al02": 38417 * 465 - 912340,
    "al03": 21586 * 312 - 407215,
    "al04": 52430 * 164 - 1873000,
    "al05": 1250 * 3748 - 1935420,
    "al06": 41750 * 86 - 2381900,
    "al07": 94218 * 2736 - 4896012,
    "al08": 28640 * 473 - 586230,
    "al09": 7315 * 428 - 391750,
    "al10": 63280 * 391 - 1204600,
    "al11": 18240 * 842 - 2865400,
    "al12": 3846 * 9275 - 1782340,
    "al13": 69300 * 487 - 218475,
    "al14": 14260 * 625 - 3458750,
    "al15": 17925 * 684 - 934510,
    "al16": 86400 * 235 - 4912800,
    "al17": 26390 * 725 - 3140670,
    "al18": 5128 * 346 - 612470,
    "al19": 19840 * 18 - 47260,
    "al20": 48750 * 380 - 7384500,
    # Hard tier: a*b - c*d + e, each value read from the fact of that role by name.
    "al21": 94245 * 635 - 4149 * 989 + 521809,
    "al22": 43337 * 557 - 8726 * 994 + 616223,
    "al23": 11523 * 281 - 4489 * 306 + 230837,
    "al24": 95207 * 459 - 4143 * 405 + 406242,
    "al25": 60326 * 500 - 9538 * 880 + 700652,
    "al26": 35971 * 701 - 6314 * 115 + 184838,
    "al27": 43009 * 984 - 9182 * 828 + 416964,
    "al28": 17148 * 998 - 1254 * 276 + 463814,
    "al29": 23270 * 292 - 3569 * 752 + 113447,
    "al30": 35530 * 634 - 2417 * 310 + 532221,
    "al31": 97298 * 582 - 3830 * 174 + 335664,
    "al32": 64782 * 161 - 6128 * 618 + 758082,
    "al33": 58680 * 418 - 3503 * 355 + 299726,
    "al34": 80645 * 668 - 2950 * 357 + 961350,
    "al35": 38907 * 476 - 7845 * 733 + 587688,
    "al36": 41153 * 856 - 4523 * 333 + 186529,
    "al37": 30663 * 553 - 1336 * 818 + 147361,
    "al38": 61919 * 114 - 1351 * 139 + 415584,
    "al39": 96357 * 685 - 8385 * 475 + 810810,
    "al40": 44170 * 921 - 4495 * 522 + 795009,
}


# Hard-tier roles by fact-name stem, in the order a, b, c, d, e of a*b - c*d + e. One stem matches one fact.
HARD_ROLES = [
    ("jars sold at", "cents per jar sold at", "jars returned to", "cents refunded per returned jar", "cents paid by"),
    ("households served by", "liters per household per month", "households on the free allowance",
     "free liters per allowance household", "billed to the"),
    ("boxes packed at", "screws per box", "pallets recalled from", "screws per recalled pallet", "loose screws sold"),
    ("flights flown by", "passenger miles per flight", "cancelled bookings at", "passenger miles per cancelled booking",
     "charter flights"),
    ("hectares harvested at", "kilograms of grain per hectare", "sacks spoiled in", "kilograms per spoiled sack",
     "bought from neighbours"),
    ("copies printed by", "pages per copy", "proof sets made at", "pages per proof set", "pages printed for the"),
]


def hard_values(case):
    """a, b, c, d, e read from the case's facts by role, or None when no family matches exactly once per role."""
    for stems in HARD_ROLES:
        hits = [[v for name, v in case["facts"].items() if stem in name] for stem in stems]
        if all(len(h) == 1 for h in hits):
            return [int(h[0]) for h in hits]
    return None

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

    def test_each_easy_case_has_three_facts_whose_first_two_multiply_and_third_subtracts(self):
        for case in [c for c in compare.CASES if c["tier"] == "easy"]:
            first, second, third = (int(v) for v in case["facts"].values())
            self.assertEqual(len(case["facts"]), 3, case["id"])
            self.assertEqual(first * second - third, case["answer"], case["id"])
            self.assertGreaterEqual(len(str(first)), 4, case["id"])
            self.assertTrue(all(name == name.lower() for name in case["facts"]), case["id"])

    def test_each_hard_case_has_five_facts_two_distractors_and_fits_the_step_cap(self):
        hard = [c for c in compare.CASES if c["tier"] == "hard"]
        self.assertEqual(len(hard), 20)
        for case in hard:
            self.assertEqual(len(case["facts"]), 7, case["id"])
            values = hard_values(case)
            self.assertIsNotNone(values, case["id"])
            a, b, c, d, e = values
            self.assertEqual(a * b - c * d + e, case["answer"], case["id"])
            self.assertTrue(all(name == name.lower() for name in case["facts"]), case["id"])
        # 5 lookups + 1 calculator call + 1 Final Answer, with 2 to spare.
        self.assertEqual(compare.MAX_STEPS, 5 + 1 + 1 + 2)
        self.assertIn(f"up to {compare.MAX_STEPS} steps", compare.WITH)

    def test_ids_are_unique_and_there_are_forty_in_two_tiers(self):
        self.assertEqual(len({c["id"] for c in compare.CASES}), 40)
        self.assertEqual([c["tier"] for c in compare.CASES], ["easy"] * 20 + ["hard"] * 20)

    def test_without_puts_the_facts_in_one_prompt(self):
        fake = FakeComplete(["quick\nAnswer: 3445120"])
        case = compare.CASES[0]
        self.assertEqual(compare.without(fake, case), "quick\nAnswer: 3445120")
        system, prompt = fake.calls[0]
        self.assertEqual(system, compare.SYSTEM)
        self.assertIn("- crates stored in the orlen depot: 4862", prompt)
        self.assertIn("Question: How many grams of good produce", prompt)
        self.assertTrue(compare.correct("Answer: 3,445,120", case))
        self.assertFalse(compare.correct("Answer: 3445121", case))

    def test_with_pattern_looks_up_the_cases_own_facts_and_uses_the_calculator(self):
        case = compare.CASES[0]
        fake = FakeComplete([
            "Action: lookup[crates stored in the orlen depot]",
            "Action: lookup[grams of produce per crate]",
            "Action: lookup[grams of spoiled produce in the orlen depot]",
            "Action: calculator[4862 * 735 - 128450]",
            "Final Answer: 3,445,120 grams are left.",
        ])
        answer = compare.with_pattern(fake, case)
        self.assertEqual(answer, "Answer: 3445120")
        self.assertTrue(compare.correct(answer, case))
        self.assertIn("Observation: 4862", fake.calls[1][1])
        self.assertIn("Observation: 3445120", fake.calls[4][1])
        self.assertIn("crates stored in the orlen depot", fake.calls[0][0])

    def test_the_question_asks_for_a_bare_number_and_working_in_the_final_answer_is_wrong(self):
        case = compare.CASES[0]
        messy = FakeComplete(["Final Answer: 3,442,? Wait compute: 4,862 x 735 = 3,573,570 ... leaves **3,445,120 grams**."])
        answer = compare.with_pattern(messy, case)
        self.assertIn("Give the Final Answer as one number only, with no working.", messy.calls[0][1])
        self.assertEqual(answer, "Answer: 3442")
        self.assertFalse(compare.correct(answer, case))
        clean = FakeComplete(["Final Answer: 3445120"])
        self.assertTrue(compare.correct(compare.with_pattern(clean, case), case))

    def test_first_number_and_extract_answer(self):
        self.assertEqual(compare.first_number("**3,445,120 grams**, from 4862 x 735 - 128450."), "3445120")
        self.assertEqual(compare.first_number("It is 2.5 liters"), "2.5")
        self.assertIsNone(compare.first_number("no digits"))
        self.assertIsNone(compare.extract_answer("3445120 without an answer line"))


if __name__ == "__main__":
    unittest.main()
