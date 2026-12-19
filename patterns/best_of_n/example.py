"""Best of N: run the same task N times in parallel and let a test suite pick the winner.

    1. sample   N independent attempts at the same task, run at once (here: one expression in `n`)
    2. test     code runs every attempt on a test suite the model never sees
    3. pick     the attempt that passes the most tests wins (ties: the shorter one); below a full pass it is
                returned as not passing

Unlike self-consistency, nothing is voted on: an outside check decides, so one right attempt beats three wrong
ones that agree. `run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import ast
import operator
import os
import sys
from concurrent.futures import ThreadPoolExecutor

N = 4
TASK = ("Number of pages needed to list n items at 10 items per page (n is a whole number, n >= 0). "
        "An empty list still shows one page.")
SYSTEM = (
    "You write one Python arithmetic expression in the variable n that solves the task. Use only integers, "
    "+ - * // %, parentheses, max() and min(). Reply with the expression only."
)
# The suite stays in code: the attempts never see it, so they cannot be written to pass it.
TESTS = ((0, 1), (1, 1), (9, 1), (10, 1), (11, 2), (20, 2), (21, 3), (95, 10))
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}
FUNCTIONS = {"max": max, "min": min}


class UnsafeExpression(ValueError):
    """The attempt is not a plain arithmetic expression in n, so code will not run it."""


def evaluate(expression, n):
    """The value of `expression` at n, allowing only integers, n, + - * // %, unary minus, max() and min()."""
    def value(node):
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return node.value
        if isinstance(node, ast.Name) and node.id == "n":
            return n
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


def score(expression, tests=TESTS):
    """Tests passed; an attempt that cannot run scores 0."""
    try:
        return sum(evaluate(expression, given) == want for given, want in tests)
    except (UnsafeExpression, ZeroDivisionError):
        return 0


def sample(complete, task, n=N, workers=N):
    """N attempts, each with its own prompt so a model with no temperature setting still varies."""
    prompts = [f"Task: {task}\nAttempt {k} of {n}: work it out independently." for k in range(1, n + 1)]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        return [reply.strip().strip("`").strip() for reply in pool.map(lambda p: complete(SYSTEM, p), prompts)]


def pick(attempts, tests=TESTS):
    """(winner, its score, every score in attempt order): most tests passed, then shortest, then first."""
    scores = [score(a, tests) for a in attempts]
    best = min(range(len(attempts)), key=lambda i: (-scores[i], len(attempts[i]), i))
    return attempts[best], scores[best], scores


def run(complete, task=TASK, n=N, workers=N, tests=TESTS):
    """Return (passed, winner, scores)."""
    winner, best, scores = pick(sample(complete, task, n, workers), tests)
    return best == len(tests), winner, scores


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
    # A scripted model answers in call order, so it gets the attempts one at a time.
    scripted = os.environ.get("AE_MODEL", "").startswith("scripted:")
    ok, best, all_scores = run(_model_complete(), workers=1 if scripted else N)
    print(f"passed={str(ok).lower()} scores={all_scores}")
    print(best)
