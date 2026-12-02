"""The promptfoo side of `make promptfoo`: a python provider that runs one case on one arm, and the grader.

promptfoo is only a viewer over a pattern's patterns/<id>/compare.py cases; `make compare` stays the authority for
gain claims. A failed run is reported by exception class only, as in compare_run: no message or setting."""
from pathlib import Path

from compare_load import load_compare
from compare_run import Meter
from model import model_from_env

ROOT = Path(__file__).resolve().parent


def make_model():
    """The model AE_MODEL names (tests replace this with a fake)."""
    return model_from_env()


def find_case(module, case_id):
    return next(case for case in module.CASES if case["id"] == case_id)


def load_case(context):
    """(compare module, case) for the test's `pattern` and `case` vars."""
    module = load_compare(ROOT, context["vars"]["pattern"])
    return module, find_case(module, context["vars"]["case"])


def call_api(prompt, options, context):
    """Run the case on the provider's arm (`without` or `with`) and return the answer and what it cost."""
    del prompt
    try:
        module, case = load_case(context)
        arm = module.without if options["config"]["arm"] == "without" else module.with_pattern
        meter = Meter(make_model())
        answer = arm(meter.complete, case)
    except Exception as exc:  # only the class name leaves this function
        return {"error": type(exc).__name__}
    return {"output": answer,
            "tokenUsage": {"prompt": meter.input_tokens, "completion": meter.output_tokens,
                           "total": meter.input_tokens + meter.output_tokens},
            "metadata": {"calls": meter.calls}}


def assert_correct(output, context):
    """promptfoo assertion: the pattern's own `correct` judges the answer."""
    module, case = load_case(context)
    right = bool(module.correct(output, case))
    return {"pass": right, "score": 1.0 if right else 0.0,
            "reason": "correct" if right else "wrong answer"}
