"""Agent loop (ReAct): the model chooses each next step, code runs it and bounds the loop.

    Thought / Action: tool[input]  ->  code runs the tool  ->  Observation  ->  repeat
    Final Answer: <text>           ->  stop

Code parses every turn, runs only tools in a fixed registry, and stops at MAX_STEPS,
which is an error, not an answer. `run` takes any `complete(system, prompt) -> str`.
"""
import ast
import operator
import os
import re
import sys

MAX_STEPS = 6
FACTS = {
    "height of mount alder in meters": "1840",
    "depth of lake quill in meters": "460",
    "length of the harbour road in meters": "3200",
}


def system_prompt(facts):
    """The system prompt for a fact table: the model sees the fact names, never the values."""
    return (
        "Answer the question using tools. You cannot run tools yourself: write the Action line as plain text, "
        "and the program that reads your reply runs the tool and appends the Observation. Each turn write either\n"
        "Thought: <reasoning>\nAction: <tool>[<input>]\n"
        "or\nFinal Answer: <answer>\n"
        "Tools: calculator[arithmetic using numbers and + - * / ( )], lookup[name of a fact].\n"
        f"Known facts: {', '.join(facts)}.\n"
        "Write one Action per turn and then stop; you will be given the Observation.\n"
        "Look up one fact name per lookup. Do all arithmetic with the calculator, never in your head. "
        "When you are done, write the line Final Answer: <answer>."
    )


SYSTEM = system_prompt(FACTS)
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


class StepCapError(RuntimeError):
    """The loop used every step without a Final Answer."""


def _eval(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _eval(node.operand)
        return -value if isinstance(node.op, ast.USub) else value
    raise ValueError("only numbers and + - * / ( ) are allowed")


def calculator(text):
    """Evaluate plain arithmetic; reject anything else."""
    result = _eval(ast.parse(text.strip(), mode="eval").body)
    return str(int(result)) if float(result).is_integer() else str(round(result, 6))


def lookup(text, facts=None):
    """Return a stored fact by name (from `facts`, default the module FACTS)."""
    return (FACTS if facts is None else facts).get(text.strip().lower(), "no such fact")


TOOLS = {"calculator": lambda text, facts: calculator(text), "lookup": lookup}


def parse_turn(reply):
    """Return ("final", text), ("action", (tool, input)) or ("bad", None). Final Answer wins over Action."""
    final = re.search(r"Final Answer:\s*(.+)", reply, re.S)
    if final:
        return "final", final.group(1).strip()
    action = re.search(r"Action:\s*([A-Za-z_]+)\[(.*?)\]\s*$", reply, re.M)
    return ("action", (action.group(1), action.group(2))) if action else ("bad", None)


def observe(tool, argument, facts=None):
    """Run one tool from the registry; failures become an Observation, not a crash."""
    if tool not in TOOLS:
        return f"unknown tool {tool!r}; use one of {', '.join(TOOLS)}"
    try:
        return TOOLS[tool](argument, facts)
    except (ValueError, SyntaxError, ZeroDivisionError) as err:
        return f"error: {err}"


def run(complete, question, facts=None, max_steps=MAX_STEPS):
    """Loop until a Final Answer; raise StepCapError after max_steps turns. `facts` defaults to FACTS."""
    system = SYSTEM if facts is None else system_prompt(facts)
    transcript = f"Question: {question}\n"
    for _ in range(max_steps):
        reply = complete(system, transcript).strip()
        kind, value = parse_turn(reply)
        if kind == "final":
            return value
        # Keep only the model's turn up to its Action: it must not write its own Observation.
        turn = reply.split("Observation:")[0].rstrip()
        result = observe(*value, facts) if kind == "action" else "could not parse; write Action: tool[input], or if you are done, Final Answer: <answer>"
        transcript += f"{turn}\nObservation: {result}\n"
    raise StepCapError(f"no Final Answer in {max_steps} steps")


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
    ask = sys.argv[1] if len(sys.argv) > 1 else (
        "How many meters is it from the summit of Mount Alder down to the bottom of Lake Quill?"
    )
    print(run(_model_complete(), ask))
