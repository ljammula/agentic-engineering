"""Tool use: the model asks for a tool, code runs it, and the result goes back to the model.

    1. ask      the model gets the question and the tool list (names, descriptions, argument schemas)
    2. run      for each tool call code looks the tool up, checks the arguments and runs it
    3. repeat   results go back as tool messages until the model answers in text, or the turn cap is hit

An unknown tool or bad arguments come back to the model as an error message, never as a crash.
Needs a model with native tool calling: `run` takes a ToolModel (`AE_MODEL=openai:<model>`).
"""
import os
import sys

MAX_TURNS = 5
SYSTEM = "Answer the question. Use the tools for rates and arithmetic; never guess them."
RATES = {("EUR", "JPY"): 163.5, ("EUR", "USD"): 1.08, ("USD", "JPY"): 151.4}


class ToolLoopError(RuntimeError):
    """The model kept calling tools past the turn cap."""


def get_exchange_rate(base, quote):
    rate = RATES.get((str(base).upper(), str(quote).upper()))
    if rate is None:
        raise ValueError(f"no rate for {base} to {quote}; known pairs: {sorted('/'.join(p) for p in RATES)}")
    return str(rate)


def convert(amount, rate):
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not isinstance(rate, (int, float)):
        raise ValueError("amount and rate must be numbers")
    return f"{amount * rate:.2f}"


def _load_model_module():
    """The repo's model layer (harness/model.py, or model.py beside this file)."""
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (here, os.path.join(here, "harness"), os.path.join(here, "..", "..", "harness")):
        if os.path.isfile(os.path.join(candidate, "model.py")):
            sys.path.insert(0, candidate)
            break
    import model

    return model


def tool_specs(tool_class):
    text = {"type": "string"}
    number = {"type": "number"}
    return [
        tool_class("get_exchange_rate", "Look up how many units of `quote` one unit of `base` buys.",
                   {"type": "object", "properties": {"base": text, "quote": text}, "required": ["base", "quote"]}),
        tool_class("convert", "Multiply an amount by a rate; returns the result.",
                   {"type": "object", "properties": {"amount": number, "rate": number}, "required": ["amount", "rate"]}),
    ]


FUNCTIONS = {"get_exchange_rate": get_exchange_rate, "convert": convert}


def run_call(call):
    """Run one tool call; a failure is returned as text for the model to read."""
    function = FUNCTIONS.get(call.name)
    if function is None:
        return f"error: unknown tool {call.name!r}; use one of {sorted(FUNCTIONS)}"
    try:
        return function(**call.arguments)
    except (TypeError, ValueError) as err:
        return f"error: {err}"


def run(model, question):
    """Loop until the model answers in text; more than MAX_TURNS tool turns is an error."""
    tools = tool_specs(_load_model_module().Tool)
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    for _ in range(MAX_TURNS):
        turn = model.complete_tools(messages, tools)
        if not turn.calls:
            return turn.text.strip()
        messages.append(turn.message)
        messages += [{"role": "tool", "tool_call_id": c.id, "content": run_call(c)} for c in turn.calls]
    raise ToolLoopError(f"no text answer after {MAX_TURNS} tool turns")


if __name__ == "__main__":
    module = _load_model_module()
    chosen = module.model_from_env()
    if not module.supports_tools(chosen):
        print("SKIP: tool_use needs a tool-calling model (AE_MODEL=openai:<model>)")
        sys.exit(0)
    print(run(chosen, sys.argv[1] if len(sys.argv) > 1 else "How much is 250 EUR in JPY?"))
