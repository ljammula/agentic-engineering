"""Council of models: several models propose on their own, rank each other's proposals blind, and a chair merges.

    1. propose  every member answers the question alone, at the same time, seeing no other answer
    2. hide     code labels the proposals A, B, C in a shuffled order and strips the members' names from them
    3. rank     every member ranks the proposals it did not write; a ballot that is not a full ranking is dropped
    4. count    code adds the ballots up (Borda: on a ballot of k, first place scores k-1, last scores 0)
    5. merge    the chair gets the proposals in score order, still unnamed, and writes one answer from the
                strongest one and the best points of the rest

Members from different model families catch more than seats on one model, which share its blind spots.
`run` takes {name: complete(system, prompt) -> str}, one per member.
"""
import json
import os
import random
import re
import sys
from concurrent.futures import ThreadPoolExecutor

QUESTION = ("Our support queue's first reply to a customer takes 9 hours on average. Propose the one change that "
            "would cut that most, with how you would check it worked. At most three sentences.")
PROPOSE_SYSTEM = "Answer the question on your own. Be concrete. At most three sentences."
RANK_SYSTEM = (
    "You are one judge on a panel. Rank the labelled proposals from best to worst for how well they answer the "
    "question: correct, concrete, checkable. Reply with JSON only: {\"ranking\": [\"<label>\", ...]}, every "
    "label exactly once."
)
CHAIR_SYSTEM = (
    "You chair the panel. The proposals are in the panel's order, best first. Write one answer of at most three "
    "sentences: build on the top proposal and add any strong point the others make that it lacks."
)


class NoQuorum(ValueError):
    """Too few members, or no ballot could be read; the council has no result."""


def at_once(fn, items, workers):
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        return list(pool.map(fn, items))


def hide_names(text, names):
    """Text with every member name (and model family, when given as a name) replaced by "[member]"."""
    for name in sorted(set(names), key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(name)}\b", "[member]", text, flags=re.IGNORECASE)
    return text


def read_ranking(text, labels):
    """The ranking in a reply when it lists exactly `labels`, each once; otherwise None (the ballot is lost)."""
    start = text.find("{")
    while start != -1:
        try:
            found, _ = json.JSONDecoder().raw_decode(text[start:])
            ranking = found.get("ranking") if isinstance(found, dict) else None
            return ranking if isinstance(ranking, list) and sorted(ranking) == sorted(labels) else None
        except json.JSONDecodeError:
            start = text.find("{", start + 1)
    return None


def ballot_prompt(question, shown):
    listed = "\n\n".join(f"Proposal {label}:\n{text}" for label, text in shown)
    return f"Question: {question}\n\n{listed}"


def borda(ballots, labels):
    """{label: points}; on a ballot of k labels first place scores k-1 and last scores 0."""
    points = {label: 0 for label in labels}
    for ranking in ballots:
        for place, label in enumerate(ranking):
            points[label] += len(ranking) - 1 - place
    return points


def run(members, question=QUESTION, chair=None, seed=0, workers=None, hide=()):
    """Return (answer, points by label, author by label, ballots counted). `chair` defaults to the first member;
    `hide` adds words to strip from proposals besides the member names, such as model family names."""
    names = list(members)
    if len(names) < 3:
        raise NoQuorum("a council needs at least 3 members")
    workers = workers or len(names)
    proposals = at_once(lambda n: members[n](PROPOSE_SYSTEM, f"Question: {question}"), names, workers)
    labels = [chr(ord("A") + i) for i in range(len(names))]
    order = names[:]
    random.Random(seed).shuffle(order)
    author = dict(zip(labels, order))
    text = {label: hide_names(proposals[names.index(author[label])].strip(), names + list(hide)) for label in labels}

    def judge(name):
        # A member never ranks its own proposal: models favour their own text even with the name removed.
        shown = [(label, text[label]) for label in labels if author[label] != name]
        return read_ranking(members[name](RANK_SYSTEM, ballot_prompt(question, shown)), [l for l, _ in shown])

    ballots = [b for b in at_once(judge, names, workers) if b]
    if not ballots:
        raise NoQuorum("no ballot could be read")
    points = borda(ballots, labels)
    ranked = sorted(labels, key=lambda label: (-points[label], label))
    briefing = ballot_prompt(question, [(label, text[label]) for label in ranked])
    answer = members[chair or names[0]](CHAIR_SYSTEM, briefing).strip()
    return answer, points, author, len(ballots)


def _model_complete(setting):
    """Adapt the repo's model layer to complete() for one member's AE_MODEL setting."""
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (here, os.path.join(here, "harness"), os.path.join(here, "..", "..", "harness")):
        if os.path.isfile(os.path.join(candidate, "model.py")):
            sys.path.insert(0, candidate)
            break
    from model import Request, model_from_env

    model = model_from_env({**os.environ, "AE_MODEL": setting})
    return lambda system, prompt: model.complete(Request(system=system, prompt=prompt)).text


if __name__ == "__main__":
    # AE_COUNCIL lists one AE_MODEL setting per member (comma-separated, best from different families);
    # unset, the council is three seats on AE_MODEL. A scripted model answers in call order, so it runs one at a time.
    settings = [s for s in os.environ.get("AE_COUNCIL", "").split(",") if s] or [os.environ.get("AE_MODEL", "")] * 3
    seats = {f"seat{i}": _model_complete(s) for i, s in enumerate(settings, 1)}
    families = {re.split(r"[-:]", s)[0] for s in settings} - {"openai", "scripted"}
    scripted = os.environ.get("AE_MODEL", "").startswith("scripted:")
    final, score, who, counted = run(seats, workers=1 if scripted else None, hide=sorted(families))
    print(f"ballots={counted} points={json.dumps(score, sort_keys=True)}")
    print(final)
