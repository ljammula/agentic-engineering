"""Agents as tools: a manager agent calls specialist agents as tools and keeps control of the answer.

    1. expose   each specialist is a tool the manager can call with an `input` string
    2. run      a tool call runs that specialist on its own prompt and returns its text as the tool result
    3. answer   the manager reads the results and writes the final answer; the turn cap bounds the loop

An unknown tool name or a missing `input` comes back to the manager as an error message, not a crash.
Needs a model with native tool calling: `run` takes a ToolModel (`AE_MODEL=openai:<model>`).
"""
import os
import sys

MAX_TURNS = 5
MANAGER = "You are a manager. Do not translate yourself: call the specialist tools, then reply with their results."
SPECIALISTS = {
    "french_translator": ("Translate the text into French.", "You translate into French. Reply with the translation only."),
    "spanish_translator": ("Translate the text into Spanish.", "You translate into Spanish. Reply with the translation only."),
}


class ManagerLoopError(RuntimeError):
    """The manager kept calling tools past the turn cap."""


def _load_model_module():
    """The repo's model layer (harness/model.py, or model.py beside this file)."""
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (here, os.path.join(here, "harness"), os.path.join(here, "..", "..", "harness")):
        if os.path.isfile(os.path.join(candidate, "model.py")):
            sys.path.insert(0, candidate)
            break
    import model

    return model


def specialist_tools(tool_class):
    schema = {"type": "object", "properties": {"input": {"type": "string"}}, "required": ["input"]}
    return [tool_class(name, description, schema) for name, (description, _) in SPECIALISTS.items()]


def run_specialist(model, request_class, call):
    """Run one specialist on the call's input; a bad call is returned as text for the manager to read."""
    if call.name not in SPECIALISTS:
        return f"error: unknown tool {call.name!r}; use one of {sorted(SPECIALISTS)}"
    text = call.arguments.get("input")
    if not isinstance(text, str) or not text.strip():
        return "error: `input` must be a non-empty string"
    return model.complete(request_class(system=SPECIALISTS[call.name][1], prompt=text)).text.strip()


def run(model, request):
    """Loop until the manager answers in text; more than MAX_TURNS tool turns is an error."""
    module = _load_model_module()
    tools = specialist_tools(module.Tool)
    messages = [{"role": "system", "content": MANAGER}, {"role": "user", "content": request}]
    for _ in range(MAX_TURNS):
        turn = model.complete_tools(messages, tools)
        if not turn.calls:
            return turn.text.strip()
        messages.append(turn.message)
        messages += [
            {"role": "tool", "tool_call_id": c.id, "content": run_specialist(model, module.Request, c)}
            for c in turn.calls
        ]
    raise ManagerLoopError(f"no text answer after {MAX_TURNS} tool turns")


if __name__ == "__main__":
    module = _load_model_module()
    chosen = module.model_from_env()
    if not module.supports_tools(chosen):
        print("SKIP: agents_as_tools needs a tool-calling model (AE_MODEL=openai:<model>)")
        sys.exit(0)
    print(run(chosen, sys.argv[1] if len(sys.argv) > 1 else 'Give me "Good morning, my friend" in French and in Spanish.'))
