"""CodeAct: validate model-written Python, then run it in a teaching sandbox.

The subprocess uses an empty cwd, no inherited environment, `-I -S`, and a
five-second timeout. This is not a security boundary; production needs a
container or VM.
"""
import ast
import os
import re
import subprocess
import sys
import tempfile

MAX_TURNS = 4
SYSTEM = "For each action reply with one ```python code block``` ending in print(...). " \
         "Use only builtins and the literal shipments in the prompt. Then answer Final Answer: <value>."
SHIPMENTS = [("A", 4, "Oslo"), ("B", 8, "Rome"), ("C", 6, "Oslo"),
             ("D", 3, "Lima"), ("E", 5, "Oslo"), ("F", 2, "Rome"),
             ("G", 7, "Oslo"), ("H", 1, "Lima"), ("I", 9, "Rome"),
             ("J", 3, "Oslo"), ("K", 4, "Lima"), ("L", 6, "Rome")]
ALLOWED = (ast.Module, ast.Expr, ast.Assign, ast.AugAssign, ast.For, ast.If,
           ast.Name, ast.Load, ast.Store, ast.Constant, ast.List, ast.Tuple,
           ast.Dict, ast.Subscript, ast.BinOp, ast.Add, ast.Sub, ast.Mult,
           ast.UnaryOp, ast.USub, ast.UAdd, ast.Compare, ast.Eq, ast.NotEq,
           ast.Gt, ast.GtE, ast.Lt, ast.LtE, ast.BoolOp, ast.And, ast.Or,
           ast.Call, ast.GeneratorExp, ast.comprehension, ast.keyword)


class ActionError(ValueError):
    """The action is not in the permitted Python subset."""


def extract(reply):
    blocks = re.findall(r"```(?:python)?\s*(.*?)```", reply, re.S | re.I)
    if len(blocks) != 1:
        raise ActionError("reply must contain exactly one Python code block")
    return blocks[0].strip()


def validate(source):
    try:
        tree = ast.parse(source)
    except SyntaxError as err:
        raise ActionError("invalid Python syntax") from err
    for node in ast.walk(tree):
        if not isinstance(node, ALLOWED):
            raise ActionError(f"disallowed syntax: {type(node).__name__}")
        if isinstance(node, ast.Name) and node.id.startswith("_"):
            raise ActionError("names starting with underscore are disallowed")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in {"range", "sum", "print"}:
                raise ActionError("only range, sum, and print calls are allowed")
            if node.func.id == "range":
                if len(node.args) != 1 or not isinstance(node.args[0], ast.Constant) or type(node.args[0].value) is not int or not 0 <= node.args[0].value <= 1000:
                    raise ActionError("range needs one integer bound from 0 to 1000")
        if isinstance(node, (ast.For, ast.comprehension)):
            iterator = node.iter
            if not isinstance(iterator, ast.Call) or not isinstance(iterator.func, ast.Name) or iterator.func.id != "range":
                raise ActionError("for loops must iterate over bounded range()")
    if not tree.body or not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "print" for n in ast.walk(tree)):
        raise ActionError("action must print its result")
    return source


def execute(source):
    validate(source)
    with tempfile.TemporaryDirectory() as cwd:
        try:
            done = subprocess.run([sys.executable, "-I", "-S", "-c", source], cwd=cwd,
                                  env={}, capture_output=True, text=True, timeout=5, check=False)
        except subprocess.TimeoutExpired:
            return "error: action timed out after 5 seconds"
    return done.stdout.strip() if done.returncode == 0 else f"error: action failed ({done.returncode})"


def run(complete, question="total weight shipped to Oslo, in kg"):
    transcript = f"Question: {question}\nShipments (name, weight_kg, destination): {SHIPMENTS}\n"
    for _ in range(MAX_TURNS):
        reply = complete(SYSTEM, transcript).strip()
        final = re.search(r"Final Answer:\s*(\d+)\s*$", reply)
        if final:
            return final.group(1)
        try:
            observation = execute(extract(reply))
        except ActionError as err:
            observation = f"error: {err}"
        transcript += f"Action: {reply}\nObservation: {observation}\n"
    raise RuntimeError(f"no Final Answer in {MAX_TURNS} turns")


def _model_complete():
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (here, os.path.join(here, "harness"), os.path.join(here, "..", "..", "harness")):
        if os.path.isfile(os.path.join(candidate, "model.py")):
            sys.path.insert(0, candidate)
            break
    from model import Request, model_from_env
    model = model_from_env()
    return lambda system, prompt: model.complete(Request(system=system, prompt=prompt)).text


if __name__ == "__main__":
    print(run(_model_complete(), sys.argv[1] if len(sys.argv) > 1 else "total weight shipped to Oslo, in kg"))
