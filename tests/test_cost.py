import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cost  # noqa: E402

PRICE = {"model": "m", "input": 0.10, "cached_input": 0.01, "output": 0.50, "source": "https://x", "checked": "2026-12-03"}
ARM = {"correct": 4, "errors": 0, "calls": 1, "retries": 0, "input_tokens": 1_000_000,
       "cached_input_tokens": 2_000_000, "output_tokens": 100_000, "seconds": 1.0}


class CostTest(unittest.TestCase):
    def test_arm_cost_is_tokens_times_price_per_million(self):
        # 1M * 0.10 + 2M * 0.01 + 0.1M * 0.50 = 0.10 + 0.02 + 0.05
        self.assertAlmostEqual(cost.arm_cost(ARM, PRICE), 0.17)

    def test_priced_adds_cost_without_changing_the_input(self):
        result = {"label": "l", "runs": [{"arms": {"without": ARM, "with": ARM}, "per_case": []}]}
        before = copy.deepcopy(result)
        out = cost.priced(result, PRICE)
        self.assertEqual(result, before)
        self.assertAlmostEqual(out["runs"][0]["arms"]["with"]["cost_usd"], 0.17)
        self.assertEqual(out["price"], PRICE)
        self.assertEqual(out["runs"][0]["per_case"], [])

    def test_no_price_gives_a_none_cost(self):
        out = cost.priced({"runs": [{"arms": {"with": ARM}}]}, None)
        self.assertIsNone(out["price"])
        self.assertIsNone(out["runs"][0]["arms"]["with"]["cost_usd"])

    def test_cost_per_correct(self):
        self.assertAlmostEqual(cost.cost_per_correct({**ARM, "cost_usd": 0.17}), 0.0425)
        self.assertIsNone(cost.cost_per_correct({**ARM, "correct": 0, "cost_usd": 0.17}))
        self.assertIsNone(cost.cost_per_correct({**ARM, "cost_usd": None}))

    def test_format_usd(self):
        cases = {0.0057: "0.0057", 0.00016: "0.00016", 1.2: "1.2", 12: "12", 0: "0", 0.0057432: "0.0057",
                 1234: "1200", 9.96: "10", 0.125: "0.13", 1.0: "1", 0.1: "0.1", 0.000000123: "0.00000012"}
        for value, text in cases.items():
            self.assertEqual(cost.format_usd(value), text, value)

    def test_load_prices_reads_the_file_or_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(cost.load_prices(tmp), {})
            (Path(tmp) / "prices.json").write_text(json.dumps({"a": PRICE}))
            self.assertEqual(cost.load_prices(tmp), {"a": PRICE})


if __name__ == "__main__":
    unittest.main()
