"""Builder and verifier: one agent builds, a second one in a fresh context checks the result.

    1. test     the verifier gets only the spec, never the builder's prompt, reasoning or claims, and writes
                its own test cases before any build exists
    2. build    the builder writes a solution from the spec (here: one arithmetic expression in `w`)
    3. check    code runs the build on the verifier's cases; failing cases go back to the builder
    4. stop     after MAX_ROUNDS the last build is returned as not passing, for a person

The builder never marks its own work done: only the verifier's cases decide.
`run` takes two `complete(system, prompt) -> str` functions, so the verifier can be a different model.
"""
import ast
import json
import operator
import os
import sys

MAX_ROUNDS = 3
SPEC = (
    "Shipping cost in cents for a parcel of w grams (w is a whole number, w >= 1): 500 cents covers the first "
    "1000 g, then add 100 cents for each started 500 g above 1000 g."
)
BUILD_SYSTEM = (
    "You write one Python arithmetic expression in the variable w that meets the spec. Use only integers, "
    "+ - * // %, parentheses, max() and min(). Reply with the expression only. If failing cases are given, fix them."
)
VERIFY_SYSTEM = (
    "You test a solution you did not write and will not see. From the spec alone, work out 6 test cases that "
    "would catch a wrong solution, including the edges. Reply with JSON only: "
    '{"cases": [{"w": <int>, "expect": <int>}, ...]}.'
)
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}
FUNCTIONS = {"max": max, "min": min}


class UnsafeExpression(ValueError):
    """The build is not a plain arithmetic expression in w, so code will not run it."""


def evaluate(expression, w):
    """The value of `expression` at w, allowing only integers, w, + - * // %, unary minus, max() and min()."""
    def value(node):
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return node.value
        if isinstance(node, ast.Name) and node.id == "w":
            return w
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            return OPS[type(node.op)](value(node.left), value(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return -value(node.operand) if isinstance(node.op, ast.USub) else value(node.operand)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS
                and node.args and not node.keywords):
            return FUNCTIONS[node.func.id](*(value(a) for a in node.args))
        raise UnsafeExpression(f"not allowed: {type(node).__name__}")

    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as err:
        raise UnsafeExpression(f"not an expression: {err.msg}") from err
    return value(tree.body)


def extract_json(text):
    """The first {...} object in text, or None."""
    start = text.find("{")
    while start != -1:
        try:
            found, _ = json.JSONDecoder().raw_decode(text[start:])
            return found if isinstance(found, dict) else None
        except json.JSONDecodeError:
            start = text.find("{", start + 1)
    return None


def write_cases(verify_complete, spec):
    """The verifier's test cases, from the spec only. None readable raises: no tests, no pass."""
    found = extract_json(verify_complete(VERIFY_SYSTEM, f"Spec: {spec}")) or {}
    cases = [c for c in found.get("cases", []) if isinstance(c, dict)
             and type(c.get("w")) is int and type(c.get("expect")) is int]
    if not cases:
        raise ValueError("the verifier wrote no readable test cases")
    return cases


def failures(expression, cases):
    """The cases the build fails, as lines the builder can act on; empty means every case passes."""
    try:
        results = [(c, evaluate(expression, c["w"])) for c in cases]
    except (UnsafeExpression, ZeroDivisionError) as err:
        return [f"could not run: {err}"]
    return [f"w={c['w']}: expected {c['expect']}, got {got}" for c, got in results if got != c["expect"]]


def build(build_complete, spec, feedback=""):
    """The builder's expression; it sees the spec and failing cases, never the verifier's full test list."""
    prompt = f"Spec: {spec}" + (f"\nYour last expression failed these cases:\n{feedback}" if feedback else "")
    return build_complete(BUILD_SYSTEM, prompt).strip().strip("`").strip()


def run(build_complete, verify_complete, spec=SPEC):
    """Return (passed, rounds, expression, problems)."""
    cases = write_cases(verify_complete, spec)
    feedback, expression, problems = "", "", []
    for rounds in range(1, MAX_ROUNDS + 1):
        expression = build(build_complete, spec, feedback)
        problems = failures(expression, cases)
        if not problems:
            return True, rounds, expression, []
        feedback = "\n".join(problems)
    return False, MAX_ROUNDS, expression, problems


def _model_complete(setting=None):
    """Adapt the repo's model layer to complete(); `setting` replaces AE_MODEL for one role."""
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (here, os.path.join(here, "harness"), os.path.join(here, "..", "..", "harness")):
        if os.path.isfile(os.path.join(candidate, "model.py")):
            sys.path.insert(0, candidate)
            break
    from model import Request, model_from_env

    model = model_from_env({**os.environ, "AE_MODEL": setting} if setting else None)
    return lambda system, prompt: model.complete(Request(system=system, prompt=prompt)).text


if __name__ == "__main__":
    # AE_VERIFIER_MODEL gives the verifier its own model (best: another family); unset, it shares AE_MODEL.
    builder = _model_complete()
    verifier = _model_complete(os.environ["AE_VERIFIER_MODEL"]) if os.environ.get("AE_VERIFIER_MODEL") else builder
    ok, used, text, left = run(builder, verifier)
    print(f"passed={str(ok).lower()} rounds={used}")
    print(text)
    for line in left:
        print(f"failing: {line}")
