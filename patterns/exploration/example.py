"""Exploration and discovery: the model chooses where to look next; code bounds the search and keeps the record.

    1. goal    code opens the start page and fixes a budget of BUDGET pages
    2. search  at each page the model reports a finding (or none) and names the next page to open; code
               accepts only an unvisited page linked from the page it is on, and stops when the budget is
               spent, there is no lead, or the model says it is done
    3. findings  each finding is stored with the page it came from; the page is set by code, never by the model

`explore` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import os
import sys

BUDGET = 4
START = "index"
GOAL = "Find every service that calls the payments service."
SYSTEM = (
    "You explore a wiki to reach a goal, one page at a time. You are shown the goal, the page you are on and "
    "the pages it links to. Reply with JSON only: "
    '{"finding": <one sentence the page gives toward the goal, or null>, "next": <one linked page, or null to stop>}.'
)
WIKI = {
    "index": ("Service catalogue: payments, orders, search, reports.", ["payments", "orders", "search", "reports"]),
    "payments": ("Payments charges cards. Callers are listed on the orders and reports pages.", ["orders", "reports", "index"]),
    "orders": ("Orders calls payments to charge a card at checkout.", ["payments", "notifications"]),
    "search": ("Search indexes products. It does not call payments.", ["index"]),
    "reports": ("Reports calls payments nightly to export settlements.", ["payments"]),
    "notifications": ("Notifications sends email. It calls orders, not payments.", ["orders"]),
}


class StepError(ValueError):
    """The model's reply is not a step."""


def fetch_page(wiki, name):
    """Return (text, links) for a page, or raise KeyError."""
    return wiki[name]


def parse_step(reply):
    """Return (finding or None, next page or None) from the model's reply, or raise StepError."""
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end < start:
        raise StepError(f"no JSON object in {reply[:60]!r}")
    try:
        step = json.loads(reply[start:end + 1])
    except json.JSONDecodeError as err:
        raise StepError(str(err)) from err
    if not isinstance(step, dict) or set(step) != {"finding", "next"}:
        raise StepError(f"not a step: {step!r}")
    finding, nxt = step["finding"], step["next"]
    if finding is not None and not (isinstance(finding, str) and finding.strip()):
        raise StepError(f"finding must be text or null: {finding!r}")
    if nxt is not None and not (isinstance(nxt, str) and nxt.strip()):
        raise StepError(f"next must be a page name or null: {nxt!r}")
    return finding, nxt


def explore(complete, wiki, goal, start, budget):
    """Return {"findings": [{"page", "text"}], "visited": [pages in order], "stop": reason}.

    At most `budget` pages are opened and none twice; the page a finding came from is the page code opened."""
    visited, findings, page = [], [], start
    while True:
        text, links = fetch_page(wiki, page)
        visited.append(page)
        unvisited = [name for name in links if name not in visited]
        prompt = f"Goal: {goal}\nPage: {page}\nText: {text}\nLinked pages not yet visited: {', '.join(unvisited) or 'none'}"
        try:
            finding, nxt = parse_step(complete(SYSTEM, prompt))
        except StepError:
            return {"findings": findings, "visited": visited, "stop": "bad reply"}
        if finding:
            findings.append({"page": page, "text": finding.strip()})
        if nxt is None:
            return {"findings": findings, "visited": visited, "stop": "done"}
        if nxt not in unvisited:
            return {"findings": findings, "visited": visited, "stop": "bad lead"}
        if len(visited) >= budget:
            return {"findings": findings, "visited": visited, "stop": "budget exhausted"}
        page = nxt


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
    result = explore(_model_complete(), WIKI, GOAL, START, BUDGET)
    for name in result["visited"]:
        print(f"visit {name}")
    for finding in result["findings"]:
        print(f"finding [{finding['page']}]: {finding['text']}")
    print(f"stop: {result['stop']}")
    print(f"visited: {len(result['visited'])}/{BUDGET}")
    assert len(result["visited"]) <= BUDGET and len(set(result["visited"])) == len(result["visited"])
    assert all(f["page"] in result["visited"] for f in result["findings"])
