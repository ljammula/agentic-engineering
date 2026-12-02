import json
import os
import tempfile
import unittest
import unittest.mock
from unittest.mock import patch

from patterns.voyager_skill_library import example


class FakeComplete:
    def __init__(self):
        self.replies = [
            "```python\ndef is_palindrome(text):\n    return text == text[::-1]\n```",
            "```python\ndef word_count(text):\n    return len(text.split())\n```",
            "```python\ndef sentence_words(text):\n    return word_count(text)\n```",
        ]
        self.prompts = []

    def __call__(self, system, prompt):
        self.prompts.append(prompt)
        return self.replies.pop(0)


class VoyagerSkillsTest(unittest.TestCase):
    def test_happy_path_saves_checked_functions_and_reuses_word_count(self):
        fake = FakeComplete()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "skills.json")
            output = example.run(fake, path)
            self.assertEqual(output, "stored=is_palindrome,word_count,sentence_words\n3")
            with open(path, encoding="utf-8") as source:
                saved = json.load(source)
        self.assertEqual([skill["name"] for skill in saved], ["is_palindrome", "word_count", "sentence_words"])
        self.assertIn("def word_count(text)", fake.prompts[2])

    def test_rejects_every_forbidden_construct_and_shape(self):
        bad = [
            ("import os", "import"),
            ("return text._secret", "private attribute"),
            ("return _hidden", "private name"),
            ("return open('x')", "open call"),
            ("return exec('1')", "exec call"),
            ("return eval('1')", "eval call"),
            ("return compile('1', '', 'exec')", "compile call"),
            ("return __import__('os')", "import call"),
            ("return globals()", "globals call"),
            ("return getattr(text, 'x')", "getattr call"),
            ("from os import path\n    return 1", "from-import"),
            ("return (lambda: 1)()", "lambda"),
            ("try:\n        return 1\n    except Exception:\n        return 2", "try"),
            ("return text.__class__", "dunder attribute"),
            ("while True:\n        pass\n    return True", "while"),
            ("for item in text:\n        pass\n    return True", "unbounded for"),
            ("for item in range(1001):\n        pass\n    return True", "large range"),
        ]
        for body, label in bad:
            with self.subTest(label=label):
                with self.assertRaises(example.SkillError):
                    example.validate("def target(text):\n    " + body.replace("\n", "\n    "), "target")
        with self.assertRaises(example.SkillError):
            example.validate("def target(x):\n    return True\ndef extra(x):\n    return True", "target")
        with self.assertRaises(example.SkillError):
            example.extract("def target(x): return x")
        with self.assertRaises(example.SkillError):
            example.validate("def target():\n    return True", "target")

    def test_failing_test_case_does_not_store_skill(self):
        with self.assertRaises(example.SkillError):
            example.run_cases("def is_palindrome(text):\n    return True", "is_palindrome", [["lamp", False]])

    @patch("patterns.voyager_skill_library.example.subprocess.run")
    def test_child_process_is_isolated(self, run):
        run.return_value = unittest.mock.Mock(returncode=0, stdout="['x']\n")
        example.run_cases("def target(text):\n    return text", "target", [["x", "x"]])
        args, kwargs = run.call_args
        self.assertEqual(args[0][:4], [example.sys.executable, "-I", "-S", "-c"])
        self.assertEqual((kwargs["env"], kwargs["timeout"]), ({}, 5))
        self.assertNotEqual(kwargs["cwd"], os.getcwd())

    @patch("patterns.voyager_skill_library.example.subprocess.run", side_effect=example.subprocess.TimeoutExpired("python", 5))
    def test_child_process_timeout_rejects_skill(self, _run):
        with self.assertRaisesRegex(example.SkillError, "timed out"):
            example.run_cases("def target(text):\n    return text", "target", [["x", "x"]])


if __name__ == "__main__":
    unittest.main()
