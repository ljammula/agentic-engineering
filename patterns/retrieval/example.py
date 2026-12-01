"""Retrieval (RAG): fetch the relevant documents first, then answer from them with citations.

    1. retrieve  code ranks a small corpus against the question (BM25) and keeps the top 3
    2. answer    the model answers from those documents only, citing ids like [d3]
    3. check     code rejects an answer that cites nothing, or cites a document it was not given

The corpus is about a made-up island, so the model cannot answer from memory.
`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import math
import os
import re
import sys

CORPUS = {
    "d1": "The Marnoth ferry leaves Tarrow Quay at 07:40 and 16:15 on weekdays; one crossing takes 55 minutes.",
    "d2": "A visitor to the Quillfeather Observatory may stay at most 4 nights in the Grebe Hostel; "
          "a longer stay needs written leave from the warden.",
    "d3": "The Quillfeather telescope is a 62 cm reflector, cleaned with dry nitrogen every second Thursday.",
    "d4": "Grebe Hostel check-in opens at 15:00 and the door code changes every Monday at noon.",
    "d5": "Drinking water on Marnoth comes from the Sallow cistern, which holds 40,000 litres and is tested weekly.",
    "d6": "Dark-sky rule: no white light outdoors after 21:00; use red torches only.",
    "d7": "The island shop at Tarrow sells batteries and bread, and closes at 17:30 except on Sundays.",
    "d8": "Puffin season closes the north path from April 1 to July 31.",
    "d9": "When wind exceeds 60 km/h the ferry does not run; the observatory radio on channel 9 gives updates.",
    "d10": "Observatory staff meet each Friday at 10:00 in the Heron Room.",
}
TOP_K = 3
SYSTEM = (
    "Answer the question using only the documents given. Cite the id of each document you used "
    "in square brackets, like [d3]. If they do not contain the answer, say so."
)


class CitationError(ValueError):
    """The answer cites nothing, or cites a document that was not retrieved."""


def tokens(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def retrieve(question, corpus, k=TOP_K):
    """The ids of the k documents with the best BM25 score for the question (ties by id order)."""
    docs = {i: tokens(t) for i, t in corpus.items()}
    avg = sum(len(d) for d in docs.values()) / len(docs)
    scores = {}
    for doc_id, words in docs.items():
        score = 0.0
        for term in set(tokens(question)):
            tf = words.count(term)
            if not tf:
                continue
            df = sum(1 for d in docs.values() if term in d)
            idf = math.log(1 + (len(docs) - df + 0.5) / (df + 0.5))
            score += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * len(words) / avg))
        scores[doc_id] = score
    return sorted(corpus, key=lambda i: -scores[i])[:k]


def check_citations(answer, retrieved):
    """Return the cited ids, or raise CitationError."""
    cited = re.findall(r"\[(d\d+)\]", answer)
    if not cited:
        raise CitationError("the answer cites no document")
    unknown = sorted(set(cited) - set(retrieved))
    if unknown:
        raise CitationError(f"the answer cites documents that were not retrieved: {unknown}")
    return cited


def run(complete, question, corpus=CORPUS):
    """Answer the question from the top documents; return the answer text with its citations checked."""
    retrieved = retrieve(question, corpus)
    documents = "\n".join(f"[{i}] {corpus[i]}" for i in retrieved)
    answer = complete(SYSTEM, f"Documents:\n{documents}\n\nQuestion: {question}").strip()
    check_citations(answer, retrieved)
    return answer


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
    question = sys.argv[1] if len(sys.argv) > 1 else "How many nights may a visitor stay at the Grebe Hostel?"
    print(run(_model_complete(), question))
