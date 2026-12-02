"""A bounded native-tool loop with constrained arguments and corrective errors."""
import datetime
import os
import sys

MAX_TURNS = 5
ROOMS = ("Cedar", "Maple", "Harbor")
SYSTEM = "Book the requested room. If a tool returns a correction, fix the call."


class ToolLoopError(RuntimeError):
    """No text answer arrived before the turn limit."""


def book_room(room, date, start, minutes):
    """Validate every field before returning a booking confirmation."""
    if room not in ROOMS:
        raise ValueError(f"room must be one of {', '.join(ROOMS)}, got {room!r}")
    if not isinstance(date, str):
        raise ValueError(f"date must be YYYY-MM-DD, got {date!r}")
    try:
        parsed = datetime.datetime.strptime(date, "%Y-%m-%d")
    except ValueError as err:
        raise ValueError(f"date must be YYYY-MM-DD, got {date!r}") from err
    if parsed.strftime("%Y-%m-%d") != date:
        raise ValueError(f"date must be YYYY-MM-DD, got {date!r}")
    if not isinstance(start, str) or len(start) != 5 or start[2] != ":" or not start[:2].isdigit() or not start[3:].isdigit():
        raise ValueError(f"start must be HH:MM in 24-hour time, got {start!r}")
    hour, minute = int(start[:2]), int(start[3:])
    if hour > 23 or minute > 59:
        raise ValueError(f"start must be HH:MM in 24-hour time, got {start!r}")
    if isinstance(minutes, bool) or not isinstance(minutes, int) or not 15 <= minutes <= 240:
        raise ValueError(f"minutes must be an integer from 15 to 240, got {minutes!r}")
    return f"Booked {room} on {date} at {start} for {minutes} minutes."


def tool_specs(tool_class):
    return [tool_class("book_room", "Book one room for a date, start time and duration.", {
        "type": "object", "properties": {
            "room": {"type": "string", "enum": list(ROOMS)},
            "date": {"type": "string", "format": "date", "description": "YYYY-MM-DD"},
            "start": {"type": "string", "pattern": "^[0-2][0-9]:[0-5][0-9]$"},
            "minutes": {"type": "integer", "minimum": 15, "maximum": 240}
        }, "required": ["room", "date", "start", "minutes"], "additionalProperties": False
    })]


def run_call(call):
    if call.name != "book_room":
        return f"error: unknown tool {call.name!r}; use book_room"
    if not isinstance(call.arguments, dict):
        return "error: arguments must be an object with room, date, start, minutes"
    required = {"room", "date", "start", "minutes"}
    missing, extra = required - set(call.arguments), set(call.arguments) - required
    if missing:
        return f"error: missing arguments {', '.join(sorted(missing))}; required: room, date, start, minutes"
    if extra:
        return f"error: unexpected arguments {', '.join(sorted(extra))}; use only room, date, start, minutes"
    try:
        return book_room(**call.arguments)
    except (TypeError, ValueError) as err:
        return f"error: {err}"


def run(model, question):
    module = _load_model_module()
    tools = tool_specs(module.Tool)
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    for _ in range(MAX_TURNS):
        turn = model.complete_tools(messages, tools)
        if not turn.calls:
            return turn.text.strip()
        messages.append(turn.message)
        for call in turn.calls:
            messages.append({"role": "tool", "tool_call_id": call.id, "content": run_call(call)})
    raise ToolLoopError(f"no text answer after {MAX_TURNS} turns")


def _load_model_module():
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (here, os.path.join(here, "harness"), os.path.join(here, "..", "..", "harness")):
        if os.path.isfile(os.path.join(candidate, "model.py")):
            sys.path.insert(0, candidate)
            break
    import model
    return model


if __name__ == "__main__":
    module = _load_model_module()
    chosen = module.model_from_env()
    if not module.supports_tools(chosen):
        print("SKIP: tool_interface_design needs a tool-calling model")
        sys.exit(0)
    print(run(chosen, sys.argv[1] if len(sys.argv) > 1 else "Book Cedar on 2026-12-10 at 09:00 for 30 minutes."))
