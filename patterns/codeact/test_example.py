import os
import unittest
import unittest.mock
from unittest.mock import patch

from patterns.codeact import example


class FakeComplete:
    def __init__(self, replies):
        self.replies, self.prompts = list(replies), []

    def __call__(self, system, prompt):
        self.prompts.append(prompt)
        return self.replies.pop(0)


class CodeActTest(unittest.TestCase):
    def test_happy_path_returns_exact_independent_total(self):
        code = "shipments = [(4, 'Oslo'), (8, 'Rome'), (6, 'Oslo'), (5, 'Oslo'), (7, 'Oslo'), (3, 'Oslo')]\nprint(sum(shipments[i][0] for i in range(6) if shipments[i][1] == 'Oslo'))"
        fake = FakeComplete([f"```python\n{code}\n```", "Final Answer: 25"])
        self.assertEqual(example.run(fake), "25")
        self.assertIn("Shipments", fake.prompts[0])
        self.assertIn("Observation: 25", fake.prompts[1])

    def test_each_action_guard_rejects_unsafe_or_malformed_code(self):
        for reply in ["print(1)", "```python\nimport os\nprint(1)\n```",
                      "```python\nprint(x._secret)\n```", "```python\nopen('x')\n```",
                      "```python\nwhile True: pass\n```", "```python\nfor x in items: print(x)\n```",
                      "```python\nfor x in range(5000): print(x)\n```",
                      "```python\nfor x in range(-1): print(x)\n```",
                      "```python\nprint(__import__('os'))\n```",
                      "```python\nfrom os import path\nprint(1)\n```",
                      "```python\nexec('print(1)')\n```", "```python\nprint(eval('1'))\n```",
                      "```python\nprint(compile('1', 'x', 'eval'))\n```",
                      "```python\nprint(globals())\n```",
                      "```python\nprint(getattr(1, 'real'))\n```",
                      "```python\nprint('a'.upper())\n```",
                      "```python\nprint((lambda: 1)())\n```",
                      "```python\nprint(range(5, 10))\n```",
                      "```python\nprint(sum(x for x in [1, 2]))\n```"]:
            with self.subTest(reply=reply):
                with self.assertRaises(example.ActionError):
                    example.execute(example.extract(reply))

    @patch("patterns.codeact.example.subprocess.run")
    def test_child_process_is_isolated(self, run):
        run.return_value = unittest.mock.Mock(returncode=0, stdout="7\n")
        self.assertEqual(example.execute("print(7)"), "7")
        args, kwargs = run.call_args
        self.assertEqual(args[0], [example.sys.executable, "-I", "-S", "-c", "print(7)"])
        self.assertEqual((kwargs["env"], kwargs["timeout"]), ({}, 5))
        self.assertNotEqual(kwargs["cwd"], os.getcwd())

    @patch("patterns.codeact.example.subprocess.run", side_effect=example.subprocess.TimeoutExpired("python", 5))
    def test_child_process_timeout_becomes_an_observation(self, _run):
        self.assertEqual(example.execute("print(1)"), "error: action timed out after 5 seconds")

    def test_turn_cap_rejects_repeated_invalid_actions(self):
        fake = FakeComplete(["bad"] * example.MAX_TURNS)
        with self.assertRaises(RuntimeError):
            example.run(fake)
        self.assertEqual(len(fake.prompts), 4)


if __name__ == "__main__":
    unittest.main()
