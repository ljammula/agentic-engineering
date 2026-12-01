"""Routing: classify first, then hand the message to a specialist prompt.

    1. classify  the model names the category of the message
    2. validate  code accepts only a known label; anything else becomes "general"
    3. answer    the specialist prompt for that label writes the reply

The model picks a label, never a prompt: the label-to-prompt table is fixed in code.
`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import os
import re
import sys

CLASSIFY_SYSTEM = (
    "Classify the customer message into exactly one category: billing, technical or general. "
    "Reply with the single category word and nothing else."
)
SPECIALISTS = {
    "billing": "You are a billing specialist. Answer about charges, invoices and payments in two sentences.",
    "technical": "You are a technical support engineer. Give two concrete troubleshooting steps.",
    "general": "You are a friendly support agent. Answer briefly and point to the right team if unsure.",
}
DEFAULT_LABEL = "general"


def validate_label(raw):
    """Return the category the model named, or DEFAULT_LABEL if it is not exactly one known label."""
    words = re.findall(r"[a-z]+", raw.lower())
    return words[0] if len(words) == 1 and words[0] in SPECIALISTS else DEFAULT_LABEL


def run(complete, message):
    """Route one message; return (label, reply)."""
    label = validate_label(complete(CLASSIFY_SYSTEM, message))
    return label, complete(SPECIALISTS[label], message).strip()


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
    text = sys.argv[1] if len(sys.argv) > 1 else (
        "I was charged twice for my subscription this month and need the duplicate invoice corrected."
    )
    chosen, answer = run(_model_complete(), text)
    print(f"route={chosen}")
    print(answer)
