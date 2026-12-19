"""With and without a separate verifier, on 20 small integer rules with fiddly edges, each written as one
expression in w.

Both arms are scored by the same hidden answer key, which neither the builder nor the verifier sees. Without the
pattern the builder's first expression is final; with it a fresh-context verifier writes its own tests from the
rule first and failing cases go back to the builder (the example's run(), up to 3 builds). One model plays both
roles here, so this measures the fresh context, not a second model family.
"""
import re

from .example import build, evaluate, run

WITHOUT = "The builder writes the expression once and it is final."
WITH = ("A verifier in a fresh context writes its own tests from the rule; failing cases go back to the builder, "
        "up to 3 builds (run()).")

# (id, rule, inputs, reference), the same 20 rules as best_of_n's comparison with the variable renamed to w.
RULES = [
    ("bv01", "Pages needed to list n items at 10 per page; an empty list still shows one page.",
     (0, 1, 9, 10, 11, 20, 21, 95), lambda n: max(1, -(-n // 10))),
    ("bv02", "Egg boxes needed for n eggs at 6 per box; 0 eggs need 0 boxes.",
     (0, 1, 5, 6, 7, 12, 13, 100), lambda n: -(-n // 6)),
    ("bv03", "Parking fee in cents for n minutes: the first 30 minutes are free, then 150 cents for each started "
     "hour after them.", (0, 1, 30, 31, 90, 91, 150, 151), lambda n: 150 * -(-max(0, n - 30) // 60)),
    ("bv04", "Leftover cents after giving n cents of change as as many quarters as possible, then as many dimes "
     "as possible.", (0, 9, 10, 24, 25, 34, 35, 99), lambda n: n % 25 % 10),
    ("bv05", "Price in cents of n tickets at 1200 cents each, where every 5th ticket is free.",
     (0, 1, 4, 5, 6, 9, 10, 11), lambda n: 1200 * (n - n // 5)),
    ("bv06", "Billed minutes for a call of n minutes, billed in started 15-minute blocks with at least one block.",
     (0, 1, 14, 15, 16, 30, 31, 60), lambda n: 15 * max(1, -(-n // 15))),
    ("bv07", "Weekday index (Monday is 0, Sunday is 6) n days after a Wednesday.",
     (0, 1, 4, 5, 6, 7, 11, 100), lambda n: (2 + n) % 7),
    ("bv08", "Tables needed for n guests at 8 per table, plus one spare table whenever there is at least one guest.",
     (0, 1, 7, 8, 9, 16, 17, 40), lambda n: -(-n // 8) + min(1, n)),
    ("bv09", "Weekly pay in dollars for n hours: 20 an hour up to 40 hours, 30 an hour for each hour above 40.",
     (0, 1, 39, 40, 41, 45, 50, 60), lambda n: 20 * min(n, 40) + 30 * max(0, n - 40)),
    ("bv10", "Tax in whole dollars (rounded down) on an income of n dollars: nothing on the first 10000, 10% on "
     "the part from 10000 to 40000, 20% on the part above 40000.",
     (0, 9999, 10000, 10009, 25000, 40000, 40001, 100000),
     lambda n: (min(max(n - 10000, 0), 30000) * 10 + max(n - 40000, 0) * 20) // 100),
    ("bv11", "1 if the year n is a leap year in the Gregorian calendar, else 0 (n >= 1).",
     (1, 4, 100, 400, 1900, 2000, 2023, 2024), lambda n: int(n % 4 == 0 and n % 100 != 0 or n % 400 == 0)),
    ("bv12", "The hour shown on a 12-hour clock n hours after midnight (it shows 12, never 0).",
     (0, 1, 11, 12, 13, 23, 24, 25), lambda n: (n + 11) % 12 + 1),
    ("bv13", "The label of the n-th floor above ground (n >= 1) in a building with no floor labelled 13.",
     (1, 12, 13, 14, 20, 25, 26, 40), lambda n: n + min(1, n // 13)),
    ("bv14", "Price in cents of n items at 500 cents each, with 10% off the whole order when n is 10 or more.",
     (0, 1, 9, 10, 11, 20, 3, 100), lambda n: 500 * n - 50 * n * min(1, n // 10)),
    ("bv15", "How many whole numbers from 1 to n are multiples of 3 or of 5.",
     (0, 1, 3, 5, 14, 15, 16, 100), lambda n: n // 3 + n // 5 - n // 15),
    ("bv16", "Handshakes when each of n people shakes hands once with every other person.",
     (0, 1, 2, 3, 4, 10, 25, 100), lambda n: n * (n - 1) // 2),
    ("bv17", "n rounded to the nearest multiple of 5.",
     (0, 1, 2, 3, 7, 8, 12, 13), lambda n: (n + 2) // 5 * 5),
    ("bv18", "Calendar weeks touched by an n-day stay that starts on a Monday (0 days touch no week).",
     (0, 1, 6, 7, 8, 14, 15, 30), lambda n: -(-n // 7)),
    ("bv19", "Seats in the n-th row (n >= 1) of a theater whose first row has 12 seats and each later row has 2 "
     "more, up to a maximum of 30 seats a row.", (1, 2, 9, 10, 11, 12, 20, 50), lambda n: min(30, 10 + 2 * n)),
    ("bv20", "Sum of the whole numbers from 1 to n.", (0, 1, 2, 3, 10, 11, 99, 100), lambda n: n * (n + 1) // 2),
]
CASES = [{"id": cid, "spec": re.sub(r"\bn\b", "w", rule), "inputs": list(inputs), "answer": [ref(n) for n in inputs]}
         for cid, rule, inputs, ref in RULES]


def without(complete, case):
    return build(complete, case["spec"])


def with_pattern(complete, case):
    return run(complete, complete, case["spec"])[2]


def correct(answer, case):
    try:
        return all(evaluate(answer, w) == want for w, want in zip(case["inputs"], case["answer"]))
    except (ValueError, ZeroDivisionError):
        return False
