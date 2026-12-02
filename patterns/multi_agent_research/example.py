"""multi_agent_research: a lead plans, subagents search in separate contexts in parallel, the lead cites.

    1. plan        the lead returns {"subtasks": [{"question": ...}]}, 1 to 4 of them (validated)
    2. search      each subagent runs concurrently in its own context: it sees only its question and the
                   passages code retrieved for it, and returns {"findings": [{"claim", "source"}]} (validated)
    3. synthesise  the lead answers from the findings, citing ids; a citation no finding backs is rejected

`run` takes any `complete(system, prompt) -> str`. Each subagent call carries nothing from the lead or its siblings.
"""
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

CORPUS = {
    "d1": "The Aurel Watch price is 199 dollars.",
    "d2": "The Aurel Watch battery lasts 12 hours between charges.",
    "d3": "The Aurel Watch is water resistant to 30 metres.",
    "d4": "The Aurel Watch comes with a one year warranty.",
    "d5": "The Aurel Watch pairs with phones over Bluetooth.",
    "d6": "The Brindle Band price is 249 dollars.",
    "d7": "The Brindle Band battery lasts 30 hours between charges.",
    "d8": "The Brindle Band is water resistant to 50 metres.",
    "d9": "The Brindle Band comes with a two year warranty.",
    "d10": "The Brindle Band has a replaceable silicone strap.",
    "d11": "The Corvid Loop price is 329 dollars.",
    "d12": "The Corvid Loop battery lasts 40 hours between charges.",
    "d13": "The Corvid Loop is water resistant to 100 metres.",
    "d14": "The Corvid Loop comes with a three year warranty.",
    "d15": "The Corvid Loop has a titanium case.",
}
STOP = {"the", "a", "of", "is", "to", "and", "at", "what", "which", "does", "how", "with", "its", "for", "in"}
QUESTION = "Of the Aurel Watch, Brindle Band and Corvid Loop, which is the cheapest with at least 20 hours of battery and water resistance to at least 50 metres?"
PLAN = (
    'Split the question into 1 to 4 independent research questions, one per thing to look up, each asking for every fact needed about it (such as price and each spec). Reply with JSON only: '
    '{"subtasks": [{"question": "<a self-contained question>"}]}'
)
SEARCH = (
    "Report facts from the passages only, one finding per fact, each citing exactly one passage id. Reply with JSON only: "
    '{"findings": [{"claim": "<one fact>", "source": "<passage id such as d3>"}]}'
)
SYNTH = "Answer the question in one sentence using only the findings, citing each source id in square brackets like [d3]."


class GuardError(ValueError):
    """The model's output is not something the code will act on."""


def parse_json(reply):
    start, end = reply.find("{"), reply.rfind("}")
    try:
        data = json.loads(reply[start : end + 1])
    except ValueError:
        raise GuardError("reply is not a JSON object") from None
    if not isinstance(data, dict):
        raise GuardError("reply is not a JSON object")
    return data


def parse_plan(reply):
    tasks = parse_json(reply).get("subtasks")
    questions = [t.get("question") for t in tasks if isinstance(t, dict)] if isinstance(tasks, list) else []
    if not 1 <= len(questions) <= 4 or len(questions) != len(tasks) or not all(isinstance(q, str) and q.strip() for q in questions):
        raise GuardError("plan must hold 1 to 4 subtasks, each with a question")
    return questions


def parse_findings(reply, allowed):
    found = parse_json(reply).get("findings")
    if not isinstance(found, list) or not found:
        raise GuardError("findings must be a non-empty list")
    for f in found:
        if not isinstance(f, dict) or not isinstance(f.get("claim"), str) or f.get("source") not in allowed:
            raise GuardError(f"finding {f!r} lacks a claim or cites a source it was not given")
    return [{"claim": f["claim"], "source": f["source"]} for f in found]


def words(text):
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP}


def retrieve(question, corpus, k=6):
    """The k passages sharing the most words with the question (code, not the model)."""
    scored = sorted(((len(words(question) & words(t)), d) for d, t in corpus.items()), reverse=True)
    return [d for score, d in scored[:k] if score > 0]


def subagent(complete, question, corpus):
    """One worker: only its question and its passages are in its context."""
    docs = retrieve(question, corpus)
    passages = "\n".join(f"[{d}] {corpus[d]}" for d in docs)
    return parse_findings(complete(SEARCH, f"Question: {question}\nPassages:\n{passages}"), set(docs))


def run(complete, question, corpus=CORPUS):
    """Return (answer, number of subtasks)."""
    questions = parse_plan(complete(PLAN, question))
    with ThreadPoolExecutor(max_workers=len(questions)) as pool:
        results = list(pool.map(lambda q: subagent(complete, q, corpus), questions))
    findings = [f for result in results for f in result]
    listing = "\n".join(f"[{f['source']}] {f['claim']}" for f in findings)
    answer = " ".join(complete(SYNTH, f"Question: {question}\nFindings:\n{listing}").split())
    cited = set(re.findall(r"\[(d\d+)\]", answer))
    if not cited or not cited <= {f["source"] for f in findings}:
        raise GuardError(f"answer cites {sorted(cited)}, findings back {sorted({f['source'] for f in findings})}")
    return answer, len(questions)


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
    text, count = run(_model_complete(), sys.argv[1] if len(sys.argv) > 1 else QUESTION)
    print(f"subtasks={count}\nanswer={text}")
