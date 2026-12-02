"""The promptfoo side of `make promptfoo`: a python provider that runs one case on one arm, and the grader.

promptfoo is only a viewer over a pattern's patterns/<id>/compare.py cases; `make compare` stays the authority for
gain claims. A failed run is reported by exception class only, as in compare_run: no message or setting."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "harness"))
from compare_load import load_compare  # noqa: E402
from compare_run import Meter  # noqa: E402
from model import model_from_env  # noqa: E402


def make_model():
    """The model AE_MODEL names (tests replace this with a fake)."""
    return model_from_env()


def find_case(module, case_id):
    return next(case for case in module.CASES if case["id"] == case_id)


def load_case(context):
    """(compare module, case) for the test's `pattern` and `case` vars."""
    module = load_compare(ROOT, context["vars"]["pattern"])
    return module, find_case(module, context["vars"]["case"])


def arm_function(module, arm):
    """The compare module's function for `without` or `with`; any other name is a config error."""
    functions = {"without": module.without, "with": module.with_pattern}
    if arm not in functions:
        raise ValueError(f"unknown arm {arm!r}")
    return functions[arm]


def call_api(prompt, options, context):
    """Run the case on the provider's arm (`without` or `with`) and return the answer and what it cost."""
    del prompt
    try:
        module, case = load_case(context)
        arm = arm_function(module, options["config"]["arm"])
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
