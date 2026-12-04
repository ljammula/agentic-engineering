"""Exploration and discovery: code lists candidate pages, the model proposes findings, a scorer in code ranks them.

    1. goal       code opens the start page and fixes a budget of BUDGET pages visited
    2. candidates from the current page, code lists the next pages: links that exist in the wiki and are
                  unvisited; a dangling link is dropped and never fetched
    3. propose    the model proposes one finding (or none) for each candidate page code visits
    4. score      `score` is the evaluator, and it is code: how many distinct goal keywords the page text
                  contains. The model never scores. A weak scorer makes the search optimise the wrong thing
    5. keep       code keeps the KEEP best-scoring findings and follows the best-scoring candidate (the
                  first of equals); the search stops when the budget is spent or no candidate is left.
                  When the budget cannot cover every candidate, the first ones in link order are visited

`explore` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import os
import re
import sys

BUDGET = 6
KEEP = 3
START = "index"
GOAL = "Find every service that calls the payments service."
STOPWORDS = frozenset({"find", "every", "the", "that", "and", "for", "with", "all", "any", "are", "what", "which"})
SYSTEM = (
    "You explore a wiki to reach a goal, one page at a time. You are shown the goal and one page. "
    'Reply with a JSON object only: {"finding": <one sentence the page gives toward the goal, or null>}.'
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
    """The model's reply is not a finding."""


def fetch_page(wiki, name):
    """Return (text, links) for a page, or raise KeyError."""
    return wiki[name]


def parse_finding(reply):
    """Return the finding text, or None for "no finding", from the model's reply, or raise StepError."""
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end < start:
        raise StepError(f"no JSON object in {reply[:60]!r}")
    try:
        step = json.loads(reply[start:end + 1])
    except json.JSONDecodeError as err:
        raise StepError(str(err)) from err
    if not isinstance(step, dict) or set(step) != {"finding"}:
        raise StepError(f"not a finding: {step!r}")
    finding = step["finding"]
    if finding is not None and not (isinstance(finding, str) and finding.strip()):
        raise StepError(f"finding must be text or null: {finding!r}")
    return finding.strip() if finding else None


def _words(text):
    return set(re.findall(r"[a-z]+", text.lower()))


def score(goal, page_text):
    """The evaluator: the number of distinct goal keywords (3+ letters, not a stopword) in the page text."""
    keywords = {w for w in _words(goal) if len(w) > 2 and w not in STOPWORDS}
    return len(keywords & _words(page_text))


def candidates(wiki, links, visited):
    """Next pages from a page's links: in the wiki, unvisited, once each. A dangling link is dropped."""
    seen = []
    for name in links:
        if name in wiki and name not in visited and name not in seen:
            seen.append(name)
    return seen


def explore(complete, wiki, goal, start, budget, keep=KEEP):
    """Return {"findings": [{"page", "text", "score"}], "visited": [pages in order], "stop": reason}.

    At most `budget` pages are fetched, none twice (budget 0 fetches nothing). `findings` are the `keep`
    best-scoring ones, best first, ties in visit order. A reply that is not a finding, or a failed
    call, counts as no finding for that page. `stop` is "budget exhausted" or "no candidates"."""
    visited, found = [], []

    def visit(page):
        text, links = fetch_page(wiki, page)
        visited.append(page)
        points = score(goal, text)
        try:
            finding = parse_finding(complete(SYSTEM, f"Goal: {goal}\nPage: {page}\nText: {text}"))
        except Exception:  # StepError, or a failed model call: no finding, the visit still counts
            finding = None
        if finding:
            found.append({"page": page, "text": finding, "score": points})
        return points, links

    def result(stop):
        best = sorted(found, key=lambda f: -f["score"])[:keep]  # stable: ties stay in visit order
        return {"findings": best, "visited": visited, "stop": stop}

    if budget < 1:
        return result("budget exhausted")
    _, links = visit(start)
    while True:
        batch = candidates(wiki, links, visited)
        if not batch:
            return result("no candidates")
        room = budget - len(visited)
        if room < 1:
            return result("budget exhausted")
        results = [(*visit(page), page) for page in batch[:room]]
        best = max(results, key=lambda r: r[0])  # max keeps the first of equals
        links = best[1]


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
        print(f"finding [{finding['page']}] ({finding['score']}): {finding['text']}")
    print(f"stop: {result['stop']}")
    print(f"visited: {len(result['visited'])}/{BUDGET}")
    assert len(result["visited"]) <= BUDGET and len(set(result["visited"])) == len(result["visited"])
    assert all(f["page"] in result["visited"] for f in result["findings"]) and len(result["findings"]) <= KEEP
