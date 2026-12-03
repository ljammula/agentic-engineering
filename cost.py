"""Price data and cost arithmetic: API list-price cost of a recorded arm, and cost per correct answer."""
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

PRICE_KEYS = ("input", "cached_input", "output")


def load_prices(root):
    """prices.json at the repo root, keyed by result label; empty when the file is absent."""
    path = Path(root) / "prices.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def arm_cost(arm, price):
    """USD for one arm's tokens; prices are USD per million tokens."""
    total = (arm["input_tokens"] * price["input"] + arm["cached_input_tokens"] * price["cached_input"]
             + arm["output_tokens"] * price["output"])
    return total / 1_000_000


def priced(result, price):
    """A copy of a result with its price and each arm's `cost_usd` (None without a price)."""
    runs = [{**run, "arms": {name: {**arm, "cost_usd": None if price is None else arm_cost(arm, price)}
                             for name, arm in run["arms"].items()}} for run in result["runs"]]
    return {**result, "price": price, "runs": runs}


def cost_per_correct(arm):
    """One run's cost per correct answer; None when the arm has no cost or no correct answer."""
    cost = arm.get("cost_usd")
    return None if cost is None or not arm["correct"] else cost / arm["correct"]


def format_usd(value):
    """Two significant figures, no exponent, trailing zeros dropped: 0.0057, 0.00016, 1.2, 12."""
    if value == 0:
        return "0"
    exact = Decimal(value)
    rounded = exact.quantize(Decimal(1).scaleb(exact.adjusted() - 1), rounding=ROUND_HALF_UP)
    text = format(rounded, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text
