"""Evaluation: a fixed case set, scored in code, with a pass rate and the failures.

    1. run agent  the agent under test (a one-call ticket router) answers every case
    2. score      code scores each answer against the expected label and reports the pass rate

A malformed answer is an error, counted apart from a wrong label. The agent is judged on all
the cases, not on the three its author tried.
`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import os
import sys

LABELS = ("refund", "shipping", "account", "other")

SYSTEM = (
    "You route customer tickets. Pick exactly one label from: refund, shipping, account, other. "
    'Reply with JSON only, shaped exactly as {"label": "<label>"}.'
)

CASES = (
    {"id": "c1", "ticket": "I was charged twice, please give me my money back.", "expected": "refund"},
    {"id": "c2", "ticket": "My parcel has not moved for six days.", "expected": "shipping"},
    {"id": "c3", "ticket": "I cannot log in, the reset email never arrives.", "expected": "account"},
    {"id": "c4", "ticket": "Do you sell gift cards?", "expected": "other"},
    {"id": "c5", "ticket": "The item arrived broken, I want a refund.", "expected": "refund"},
    {"id": "c6", "ticket": "Where is my order? If it is lost I want my money back.", "expected": "shipping"},
    {"id": "c7", "ticket": "Change the email on my account, and also tell me when my parcel ships.", "expected": "account"},
    {"id": "c8", "ticket": "Thanks, the delivery was fast!", "expected": "other"},
)


def route(complete, ticket):
    """The agent under test: one call, returns the label or raises ValueError on a malformed reply."""
    reply = complete(SYSTEM, ticket)
    start = reply.find("{")
    try:
        value, _ = json.JSONDecoder().raw_decode(reply[start:]) if start != -1 else (None, 0)
    except json.JSONDecodeError:
        value = None
    if not isinstance(value, dict) or value.get("label") not in LABELS:
        raise ValueError(f"not a valid label: {reply.strip()[:60]!r}")
    return value["label"]


def score(answer, case):
    """Exact label match."""
    return answer == case["expected"]


def evaluate(complete, cases=CASES):
    """Run every case. Return {"results": [...], "passed", "failed", "errors", "total"}; one bad case never stops the run."""
    results = []
    for case in cases:
        try:
            answer = route(complete, case["ticket"])
        except Exception as err:  # a malformed reply or a failed model call is this case's error, not the run's
            results.append({"id": case["id"], "status": "error", "expected": case["expected"], "got": f"{type(err).__name__}: {err}"})
            continue
        status = "pass" if score(answer, case) else "fail"
        results.append({"id": case["id"], "status": status, "expected": case["expected"], "got": answer})
    count = lambda status: sum(r["status"] == status for r in results)
    return {"results": results, "passed": count("pass"), "failed": count("fail"), "errors": count("error"), "total": len(results)}


def report_lines(report):
    """The pass rate, then one line per case that did not pass."""
    lines = [f"pass rate: {report['passed']}/{report['total']}"]
    for r in report["results"]:
        if r["status"] != "pass":
            lines.append(f"{r['status']} {r['id']}: expected {r['expected']}, got {r['got']}")
    return lines


def _model_complete():
    """Adapt the repo's model layer (harness/model.py, or model.py beside this file) to complete()."""
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (here, os.path.join(here, "harness"), os.path.join(here, "..", "..", "harness")):
        if os.path.isfile(os.path.join(candidate, "model.py")):
            sys.path.insert(0, candidate)
            break
    from model import Request, model_from_env

    model = model_from_env()
    return lambda system, prompt: model.complete(Request(system=system, prompt=prompt)).text


if __name__ == "__main__":
    report = evaluate(_model_complete())
    print("\n".join(report_lines(report)))
    assert report["passed"] + report["failed"] + report["errors"] == len(CASES), "a case was not scored"
