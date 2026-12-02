import unittest

from harness.model import ToolCall, ToolTurn
from patterns.tool_interface_design import example


def call_turn(call):
    return ToolTurn(text="", calls=[call], message={"role": "assistant", "content": None}, model="fake")


def text_turn(text):
    return ToolTurn(text=text, calls=[], message={"role": "assistant", "content": text}, model="fake")


class FakeToolModel:
    def __init__(self, turns):
        self.turns, self.seen = list(turns), []

    def complete_tools(self, messages, tools, timeout_s=180.0):
        self.seen.append(([dict(message) for message in messages], tools))
        return self.turns.pop(0)


class ToolInterfaceDesignTest(unittest.TestCase):
    def test_bad_date_gets_corrective_error_then_valid_call_confirms(self):
        model = FakeToolModel([
            call_turn(ToolCall("bad", "book_room", {"room": "Cedar", "date": "12/3", "start": "09:00", "minutes": 30})),
            call_turn(ToolCall("good", "book_room", {"room": "Cedar", "date": "2026-12-10", "start": "09:00", "minutes": 30})),
            text_turn("Booked Cedar on 2026-12-10 at 09:00 for 30 minutes."),
        ])
        output = example.run(model, "Book Cedar on 2026-12-10 at 09:00 for 30 minutes.")
        self.assertEqual(output, "Booked Cedar on 2026-12-10 at 09:00 for 30 minutes.")
        first_tool = model.seen[1][0][-1]
        self.assertEqual(first_tool["content"], "error: date must be YYYY-MM-DD, got '12/3'")
        spec = model.seen[0][1][0].parameters
        self.assertEqual(spec["properties"]["room"]["enum"], list(example.ROOMS))

    def test_every_tool_argument_and_shape_guard_returns_a_correction(self):
        valid = {"room": "Cedar", "date": "2026-12-10", "start": "09:00", "minutes": 30}
        cases = [
            ("unknown tool", ToolCall("x", "delete_room", valid), "unknown tool"),
            ("non-object", ToolCall("x", "book_room", []), "arguments must be an object"),
            ("missing", ToolCall("x", "book_room", {"room": "Cedar"}), "missing arguments"),
            ("extra", ToolCall("x", "book_room", dict(valid, guest="A")), "unexpected arguments"),
            ("enum", ToolCall("x", "book_room", dict(valid, room="Pine")), "room must be one of Cedar, Maple, Harbor"),
            ("date format", ToolCall("x", "book_room", dict(valid, date="2026-2-1")), "date must be YYYY-MM-DD"),
            ("invalid date", ToolCall("x", "book_room", dict(valid, date="2026-02-30")), "date must be YYYY-MM-DD"),
            ("time format", ToolCall("x", "book_room", dict(valid, start="9am")), "start must be HH:MM"),
            ("time range", ToolCall("x", "book_room", dict(valid, start="25:00")), "start must be HH:MM"),
            ("duration low", ToolCall("x", "book_room", dict(valid, minutes=14)), "minutes must be an integer from 15 to 240"),
            ("duration high", ToolCall("x", "book_room", dict(valid, minutes=241)), "minutes must be an integer from 15 to 240"),
            ("duration type", ToolCall("x", "book_room", dict(valid, minutes=True)), "minutes must be an integer from 15 to 240"),
        ]
        for label, call, message in cases:
            with self.subTest(label=label):
                self.assertIn(message, example.run_call(call))

    def test_turn_cap_is_enforced(self):
        call = ToolCall("x", "book_room", {"room": "Cedar", "date": "2026-12-10", "start": "09:00", "minutes": 30})
        model = FakeToolModel([call_turn(call) for _ in range(example.MAX_TURNS)])
        with self.assertRaises(example.ToolLoopError):
            example.run(model, "book a room")
        self.assertEqual(len(model.seen), 5)


if __name__ == "__main__":
    unittest.main()
