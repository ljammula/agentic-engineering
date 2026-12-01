"""__ID__: one-line description of the pattern.

    1. step one   what the model does
    2. step two   what code checks before anything goes on

`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import os
import sys

SYSTEM = "TODO: the instruction for the model."


class GuardError(ValueError):
    """The model's output is not something the code will act on."""


def run(complete, text):
    """TODO: call complete(), validate its output in code, and return the result."""
    reply = complete(SYSTEM, text)
    if not reply.strip():
        raise GuardError("empty reply")
    return reply.strip()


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
    print(run(_model_complete(), sys.argv[1] if len(sys.argv) > 1 else "TODO: a default input"))
