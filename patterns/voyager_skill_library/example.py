"""Voyager-style checked skills, executed in a teaching sandbox.

Each candidate is AST-checked and run in a child process using `-I -S`, an
empty cwd and environment, and a five-second timeout. This is not a security
boundary; production needs a container or VM.
"""
import ast
import json
import os
import re
import subprocess
import sys
import tempfile

TASKS = [
    ("is_palindrome", "Check whether a string reads the same backward", [["level", True], ["lamp", False]]),
    ("word_count", "Count whitespace-separated words in text", [["one two three", 3], ["", 0]]),
    ("sentence_words", "Count words in a sentence using the stored word counter", [["one two three", 3]]),
]
ALLOWED = (ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.Assign,
           ast.If, ast.For, ast.Name, ast.Load, ast.Store, ast.Constant, ast.List, ast.Slice,
           ast.Tuple, ast.Dict, ast.Subscript, ast.BinOp, ast.Add, ast.Sub, ast.Mult,
           ast.UnaryOp, ast.USub, ast.UAdd, ast.Compare, ast.Eq, ast.NotEq, ast.Gt,
           ast.GtE, ast.Lt, ast.LtE, ast.BoolOp, ast.And, ast.Or, ast.Call, ast.Attribute,
           ast.comprehension, ast.keyword, ast.Expr)


class SkillError(ValueError):
    """A skill is malformed, unsafe, or failed its cases."""


def extract(reply):
    blocks = re.findall(r"```(?:python)?\s*(.*?)```", reply, re.S | re.I)
    if len(blocks) != 1:
        raise SkillError("reply must contain exactly one Python code block")
    return blocks[0].strip()


def validate(source, expected, available=()):
    try:
        tree = ast.parse(source)
    except SyntaxError as err:
        raise SkillError("invalid Python syntax") from err
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef) or tree.body[0].name != expected:
        raise SkillError(f"expected exactly one function named {expected}")
    allowed_calls = {"len", "range", "sum", "min", "max", "sorted", "reversed", "str", "int", "bool", "split"} | set(available)
    for node in ast.walk(tree):
        if not isinstance(node, ALLOWED):
            raise SkillError(f"disallowed syntax: {type(node).__name__}")
        if isinstance(node, ast.Name) and node.id.startswith("_"):
            raise SkillError("names starting with underscore are disallowed")
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            raise SkillError("attributes starting with underscore are disallowed")
        if isinstance(node, ast.Call):
            function = node.func.id if isinstance(node.func, ast.Name) else None
            if isinstance(node.func, ast.Attribute) and not node.func.attr.startswith("_"):
                function = node.func.attr
            if function not in allowed_calls:
                raise SkillError("call is not a builtin or retrieved skill")
        if isinstance(node, ast.For):
            iterator = node.iter
            if not (isinstance(iterator, ast.Call) and isinstance(iterator.func, ast.Name)
                    and iterator.func.id == "range" and len(iterator.args) == 1
                    and isinstance(iterator.args[0], ast.Constant) and type(iterator.args[0].value) is int
                    and 0 <= iterator.args[0].value <= 1000):
                raise SkillError("for loops must iterate over bounded range()")
    if len(tree.body[0].args.args) != 1:
        raise SkillError("skill must take exactly one argument")
    return source


def run_cases(source, name, cases, prior_source="", available=()):
    validate(source, name, available)
    if prior_source:
        for old_name in available:
            validate(_source_for(prior_source, old_name), old_name, ())
    harness = f"\nprint(repr([{name}(case[0]) for case in {cases!r}]))"
    program = prior_source + "\n" + source + harness
    with tempfile.TemporaryDirectory() as cwd:
        try:
            done = subprocess.run([sys.executable, "-I", "-S", "-c", program], cwd=cwd,
                                  env={}, capture_output=True, text=True, timeout=5, check=False)
        except subprocess.TimeoutExpired:
            raise SkillError("skill timed out after 5 seconds")
    if done.returncode != 0:
        raise SkillError("skill execution failed")
    try:
        actual = ast.literal_eval(done.stdout.strip())
    except (ValueError, SyntaxError) as err:
        raise SkillError("skill returned an unreadable result") from err
    expected = [case[1] for case in cases]
    if actual != expected:
        raise SkillError(f"skill cases failed: expected {expected!r}, got {actual!r}")
    return actual


def _source_for(source, name):
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(source, node)
    raise SkillError(f"missing stored skill {name}")


def retrieve(skills, description):
    words = set(re.findall(r"[a-z]+", description.lower()))
    ranked = sorted(skills, key=lambda skill: len(words & set(re.findall(r"[a-z]+", skill["description"].lower()))), reverse=True)
    return ranked[:1]


def run(complete, library_path=None):
    temporary = tempfile.TemporaryDirectory() if library_path is None else None
    path = os.path.join(temporary.name, "skills.json") if temporary else library_path
    try:
        if os.path.exists(path):
            with open(path, encoding="utf-8") as saved:
                skills = json.load(saved)
        else:
            skills = []
        for name, description, cases in TASKS:
            relevant = retrieve(skills, description)
            prior = "\n".join(skill["source"] for skill in relevant)
            available = [skill["name"] for skill in relevant]
            prompt = f"Write one pure function `def {name}(arg): ...` for: {description}. Cases: {cases!r}.\n"
            if prior:
                prompt += "Previously checked skill source:\n" + prior
            source = extract(complete("Return exactly one Python code block containing the function.", prompt))
            result = run_cases(source, name, cases, prior, available)
            skills.append({"name": name, "description": description, "source": source})
            with open(path, "w", encoding="utf-8") as out:
                json.dump(skills, out)
        return f"stored={','.join(skill['name'] for skill in skills)}\n{result[0]}"
    finally:
        if temporary:
            temporary.cleanup()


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
    print(run(_model_complete(), sys.argv[1] if len(sys.argv) > 1 else None))
