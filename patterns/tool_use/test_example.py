import unittest

from harness.model import ToolCall, ToolTurn
from patterns.tool_use import example


def call_turn(*calls):
    message = {"role": "assistant", "content": None, "tool_calls": [{"id": c.id} for c in calls]}
    return ToolTurn(text="", calls=list(calls), message=message, model="fake")


def text_turn(text):
    return ToolTurn(text=text, calls=[], message={"role": "assistant", "content": text}, model="fake")


class FakeToolModel:
    def __init__(self, turns):
        self.turns = list(turns)
        self.seen = []

    def complete_tools(self, messages, tools, timeout_s=180.0):
        self.seen.append(([dict(m) for m in messages], [t.name for t in tools]))
        return self.turns.pop(0)


class ToolUseTest(unittest.TestCase):
    def test_happy_path_runs_both_tools_and_returns_the_text(self):
        model = FakeToolModel([
            call_turn(ToolCall("c1", "get_exchange_rate", {"base": "EUR", "quote": "JPY"})),
            call_turn(ToolCall("c2", "convert", {"amount": 250, "rate": 163.5})),
            text_turn(" 250 EUR is 40875.00 JPY. "),
        ])
        self.assertEqual(example.run(model, "How much is 250 EUR in JPY?"), "250 EUR is 40875.00 JPY.")
        self.assertEqual(model.seen[0][1], ["get_exchange_rate", "convert"])
        last = model.seen[2][0]
        self.assertEqual([m["role"] for m in last], ["system", "user", "assistant", "tool", "assistant", "tool"])
        self.assertEqual((last[3]["tool_call_id"], last[3]["content"]), ("c1", "163.5"))
        self.assertEqual((last[5]["tool_call_id"], last[5]["content"]), ("c2", "40875.00"))

    def test_several_calls_in_one_turn_each_get_a_tool_message(self):
        model = FakeToolModel([
            call_turn(ToolCall("a", "get_exchange_rate", {"base": "eur", "quote": "usd"}),
                      ToolCall("b", "get_exchange_rate", {"base": "usd", "quote": "jpy"})),
            text_turn("done"),
        ])
        example.run(model, "q")
        tools = [m for m in model.seen[1][0] if m["role"] == "tool"]
        self.assertEqual([(m["tool_call_id"], m["content"]) for m in tools], [("a", "1.08"), ("b", "151.4")])

    def test_unknown_tool_and_bad_arguments_become_error_messages(self):
        model = FakeToolModel([
            call_turn(ToolCall("x", "delete_everything", {}),
                      ToolCall("y", "convert", {"amount": "ten", "rate": 2}),
                      ToolCall("z", "convert", {"amount": 1}),
                      ToolCall("w", "get_exchange_rate", {"base": "JPY", "quote": "EUR"})),
            text_turn("ok"),
        ])
        self.assertEqual(example.run(model, "q"), "ok")
        results = {m["tool_call_id"]: m["content"] for m in model.seen[1][0] if m["role"] == "tool"}
        self.assertTrue(results["x"].startswith("error: unknown tool 'delete_everything'"))
        self.assertEqual(results["y"], "error: amount and rate must be numbers")
        self.assertTrue(results["z"].startswith("error: "))
        self.assertTrue(results["w"].startswith("error: no rate for JPY to EUR"))

    def test_turn_cap_is_an_error(self):
        turns = [call_turn(ToolCall(f"c{i}", "convert", {"amount": 1, "rate": 1})) for i in range(example.MAX_TURNS)]
        model = FakeToolModel(turns)
        with self.assertRaises(example.ToolLoopError):
            example.run(model, "q")
        self.assertEqual(len(model.seen), example.MAX_TURNS)


if __name__ == "__main__":
    unittest.main()
