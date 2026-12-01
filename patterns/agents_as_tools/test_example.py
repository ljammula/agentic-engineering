import unittest

from harness.model import Reply, ToolCall, ToolTurn
from patterns.agents_as_tools import example


def call_turn(*calls):
    message = {"role": "assistant", "content": None, "tool_calls": [{"id": c.id} for c in calls]}
    return ToolTurn(text="", calls=list(calls), message=message, model="fake")


def text_turn(text):
    return ToolTurn(text=text, calls=[], message={"role": "assistant", "content": text}, model="fake")


class FakeToolModel:
    def __init__(self, turns, specialist_replies=()):
        self.turns = list(turns)
        self.specialist_replies = list(specialist_replies)
        self.seen = []
        self.requests = []

    def complete(self, request):
        self.requests.append(request)
        return Reply(text=self.specialist_replies.pop(0), model="fake")

    def complete_tools(self, messages, tools, timeout_s=180.0):
        self.seen.append(([dict(m) for m in messages], [t.name for t in tools]))
        return self.turns.pop(0)


class AgentsAsToolsTest(unittest.TestCase):
    def test_happy_path_runs_each_specialist_and_manager_writes_the_answer(self):
        model = FakeToolModel(
            [
                call_turn(ToolCall("c1", "french_translator", {"input": "Hello"}),
                          ToolCall("c2", "spanish_translator", {"input": "Hello"})),
                text_turn(" French: Bonjour. Spanish: Hola. "),
            ],
            [" Bonjour ", "Hola"],
        )
        self.assertEqual(example.run(model, "Hello in French and Spanish"), "French: Bonjour. Spanish: Hola.")
        self.assertEqual(model.seen[0][1], ["french_translator", "spanish_translator"])
        self.assertEqual((model.requests[0].system, model.requests[0].prompt),
                         (example.SPECIALISTS["french_translator"][1], "Hello"))
        self.assertEqual(model.requests[1].system, example.SPECIALISTS["spanish_translator"][1])
        tools = [m for m in model.seen[1][0] if m["role"] == "tool"]
        self.assertEqual([(m["tool_call_id"], m["content"]) for m in tools], [("c1", "Bonjour"), ("c2", "Hola")])

    def test_unknown_tool_and_bad_input_become_error_messages(self):
        model = FakeToolModel([
            call_turn(ToolCall("a", "german_translator", {"input": "x"}),
                      ToolCall("b", "french_translator", {}),
                      ToolCall("c", "french_translator", {"input": "  "})),
            text_turn("gave up"),
        ])
        self.assertEqual(example.run(model, "q"), "gave up")
        tools = [m["content"] for m in model.seen[1][0] if m["role"] == "tool"]
        self.assertIn("unknown tool 'german_translator'", tools[0])
        self.assertTrue(tools[1].startswith("error: `input`") and tools[2].startswith("error: `input`"))
        self.assertEqual(model.requests, [])

    def test_turn_cap_stops_a_manager_that_never_answers(self):
        turns = [call_turn(ToolCall(f"c{i}", "french_translator", {"input": "x"})) for i in range(5)]
        model = FakeToolModel(turns, ["x"] * 5)
        with self.assertRaises(example.ManagerLoopError):
            example.run(model, "q")
        self.assertEqual(len(model.seen), example.MAX_TURNS)


if __name__ == "__main__":
    unittest.main()
