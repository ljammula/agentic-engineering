import datetime
import json
import unittest

from patterns.structured_outputs import compare

D = datetime.date
# Each expected value is rebuilt here from the text of the case, independently of the case's literal record.
EXPECTED = {
    "so01": ("Intro to Beekeeping", D(2027, 4, 3), 12, False),
    "so02": ("Cloud Costs 101", D(2027, 7, 16), 2 * 12, True),
    "so03": ("Leap Year Party", D(2028, 3, 1) - datetime.timedelta(days=1), 150, False),
    "so04": ("Pottery Night", D(2027, 7, 9), 45, False),
    "so05": ("Data Science Meetup", D(2027, 6, 1) + datetime.timedelta(weeks=2), 100 + 20, True),
    "so06": ("Poetry Slam Finals", D(2027, 9, 30), 80, False),
    "so07": ("Remote Onboarding Workshop", D(2027, 12, 1), 30, True),
    "so08": ("Chess for Kids", next(D(2027, 5, d) for d in range(1, 8) if D(2027, 5, d).weekday() == 5), 16, False),
    "so09": ("Tax Q&A", D(2027, 3, 5), 3 * 20, True),
    "so10": ("Winter Choir Concert", D(2028, 1, 12), 100, False),
    "so11": ("Open Source Sprint", D(2027, 8, 9), 40, True),
    "so12": ("Marathon Training Kickoff", D(2027, 11, 14), 60, False),
    "so13": ("Sourdough Basics", D(2027, 10, 8), 50 - 2, False),
    "so14": ("Python for Biologists", D(2027, 12, 25) + datetime.timedelta(days=1), 35, True),
    "so15": ("Board Game Cafe Night", D(2027, 8, 21), 6 * 3, False),
    "so16": ("Photography Walk", D(2027, 9, 5), 25, False),
    "so17": ("Quarterly Town Hall", D(2027, 10, 15), 200, True),
    "so18": ("Knitting Circle", D(2027, 6, 2), 9, False),
    "so19": ("Hackathon Weekend", D(2027, 11, 20), 64, True),
    "so20": ("Wine Tasting Evening", D(2027, 6, 11), 8 * 6, False),
}
# Weekdays named in the texts, checked against the calendar.
WEEKDAYS = {"so04": 4, "so12": 6, "so18": 2, "so19": 5}


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


def record(case):
    return json.dumps(case["expected"])


class CompareTest(unittest.TestCase):
    def test_every_expected_record_matches_the_independent_computation(self):
        built = {cid: {"title": t, "date": d.isoformat(), "seats": s, "online": o} for cid, (t, d, s, o) in EXPECTED.items()}
        self.assertEqual({c["id"]: c["expected"] for c in compare.CASES}, built)

    def test_named_weekdays_are_right(self):
        for cid, weekday in WEEKDAYS.items():
            self.assertEqual(EXPECTED[cid][1].weekday(), weekday, cid)

    def test_ids_are_unique_and_there_are_twenty(self):
        ids = [c["id"] for c in compare.CASES]
        self.assertEqual(len(ids), 20)
        self.assertEqual(len(set(ids)), 20)

    def test_without_is_one_call_with_the_example_system(self):
        case = compare.CASES[0]
        fake = FakeComplete(["whatever"])
        self.assertEqual(compare.without(fake, case), "whatever")
        self.assertEqual(fake.calls, [(compare.SYSTEM, case["text"])])

    def test_without_arm_failures_are_wrong(self):
        case = compare.CASES[1]
        bad_date = dict(case["expected"], date="2027-16-07")
        wrong_value = dict(case["expected"], seats=12)
        string_seats = dict(case["expected"], seats="24")
        for reply in ("no json here", json.dumps(bad_date), json.dumps(wrong_value), json.dumps(string_seats), ""):
            self.assertFalse(compare.correct(reply, case), reply)

    def test_correct_accepts_fenced_json_that_equals_the_record(self):
        case = compare.CASES[1]
        self.assertTrue(compare.correct("```json\n" + record(case) + "\n```", case))

    def test_correct_rejects_a_boolean_for_seats(self):
        case = {"expected": {"title": "T", "date": "2027-01-01", "seats": 1, "online": True}}
        self.assertFalse(compare.correct(json.dumps(dict(case["expected"], seats=True)), case))

    def test_with_pattern_re_asks_once_and_recovers(self):
        case = compare.CASES[1]
        fake = FakeComplete([json.dumps(dict(case["expected"], date="July 16")), record(case)])
        answer = compare.with_pattern(fake, case)
        self.assertEqual(len(fake.calls), 2)
        self.assertIn("date must look like YYYY-MM-DD", fake.calls[1][1])
        self.assertTrue(compare.correct(answer, case))

    def test_with_pattern_second_failure_is_wrong_not_an_exception(self):
        case = compare.CASES[1]
        fake = FakeComplete(["nope", "still nope"])
        answer = compare.with_pattern(fake, case)
        self.assertTrue(answer.startswith("GuardError"))
        self.assertFalse(compare.correct(answer, case))

    def test_with_pattern_valid_but_wrong_record_is_wrong(self):
        case = compare.CASES[1]
        fake = FakeComplete([json.dumps(dict(case["expected"], online=False))])
        self.assertFalse(compare.correct(compare.with_pattern(fake, case), case))


if __name__ == "__main__":
    unittest.main()
