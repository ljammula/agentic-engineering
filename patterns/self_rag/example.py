"""self_rag: decide whether to retrieve, grade each passage, answer with citations, check support.

    1. decide   the model says yes/no: does this question need the corpus? (code accepts only those words)
    2. grade    the model labels each of the top-4 passages relevant/irrelevant (unknown label = irrelevant)
    3. answer   from the relevant passages only, citing ids that code checks against what it supplied
    4. verify   the model says SUPPORTED or NOT; if NOT, one retry with a note, else "not enough information"

Self-RAG (Asai et al. 2023) trains the model to emit reflection tokens. This is the prompted approximation:
the same four judgements, asked as separate calls and parsed by code. `run` takes any `complete(system, prompt)`.
"""
import os
import re
import sys

CORPUS = {
    "d1": "Vesper Bay is a harbour town of about 9,000 people on the Calder coast.",
    "d2": "The Orrin Mill in Vesper Bay was built in 1874 and ground oats until 1951.",
    "d3": "The Vesper Bay lighthouse is 31 metres tall and was first lit in 1902.",
    "d4": "A ferry from Vesper Bay to Skerry Isle runs twice a day in summer.",
    "d5": "Mill Road is the main street of Vesper Bay and ends at the fish market.",
    "d6": "The fish market opens at 5 a.m. and sells mostly herring and crab.",
    "d7": "Skerry Isle has no cars and about 40 residents.",
    "d8": "The Calder coast is known for strong tides and shifting sandbars.",
    "d9": "Vesper Bay's lifeboat station opened in 1888 and is run by volunteers.",
    "d10": "The town museum is in the old customs house and is free on Sundays.",
    "d11": "The harbour wall was rebuilt in 1961 after a winter storm.",
    "d12": "Vesper Bay's annual herring festival takes place in the last week of August.",
}
QUESTIONS = ["In what year was the Orrin Mill in Vesper Bay built?", "What is 7 times 8?"]
NO_INFO = "not enough information"
STOP = {"the", "and", "was", "what", "which", "when", "who", "how", "for", "are", "did", "does", "has", "have", "that", "with"}
DECIDE = "Does answering this question need facts from a document collection? Reply with one word: yes or no."
GRADE = "Is the passage relevant to answering the question? Reply with one word: relevant or irrelevant."
ANSWER = (
    "Answer the question in one sentence using only the passages. End the sentence with the id of each passage "
    "you used in square brackets, like [d3]."
)
VERIFY = (
    "Ignore the bracketed ids. Does the answer say anything the passages do not state? "
    "Reply with one word: SUPPORTED if every claim is stated in the passages, NOT if any claim is not."
)


class GuardError(ValueError):
    """The model's output is not something the code will act on."""


def words(text):
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in STOP}


def top_docs(question, corpus, k=4):
    """Rank passages by shared words with the question; keep the k best that share at least one."""
    scored = sorted(((len(words(question) & words(text)), doc_id) for doc_id, text in corpus.items()), reverse=True)
    return [doc_id for score, doc_id in scored[:k] if score > 0]


def one_word(reply):
    return reply.strip().strip(".!\"'`*").lower()


def decide(complete, question):
    word = one_word(complete(DECIDE, question))
    if word not in ("yes", "no"):
        raise GuardError(f"retrieve decision must be yes or no, got {word[:30]!r}")
    return word == "yes"


def relevant_docs(complete, question, corpus):
    graded = [d for d in top_docs(question, corpus) if one_word(complete(GRADE, f"Question: {question}\nPassage: {corpus[d]}")) == "relevant"]
    return graded


def answer_once(complete, question, docs, corpus, note=""):
    """Return an answer whose cited ids are all among `docs`; raise GuardError otherwise."""
    passages = "\n".join(f"[{d}] {corpus[d]}" for d in docs)
    text = " ".join(complete(ANSWER, f"{note}Question: {question}\nPassages:\n{passages}").split())
    cited = set(re.findall(r"\[(d\d+)\]", text))
    if not cited or not cited <= set(docs):
        raise GuardError(f"answer cites {sorted(cited)}, allowed {docs}")
    return text, passages


def supported(complete, text, passages):
    return one_word(complete(VERIFY, f"Passages:\n{passages}\nAnswer: {text}")) == "supported"


def run(complete, question, corpus=CORPUS):
    """Return (retrieved, answer)."""
    if not decide(complete, question):
        return False, " ".join(complete("Answer briefly.", question).split())
    docs = relevant_docs(complete, question, corpus)
    note = ""
    for _ in range(2):
        if not docs:
            break
        text, passages = answer_once(complete, question, docs, corpus, note)
        if supported(complete, text, passages):
            return True, text
        note = "Your previous answer was judged not supported by the passages. Say only what they state.\n"
    return True, NO_INFO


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
    complete = _model_complete()
    for q in sys.argv[1:] or QUESTIONS:
        retrieved, text = run(complete, q)
        print(f"question={q}\nretrieve={'yes' if retrieved else 'no'}\nanswer={text}")
