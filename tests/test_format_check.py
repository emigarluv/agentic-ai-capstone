"""Format check tests. These don't need the board."""

import unittest

from harness.format_check import extract_code


class FormatCheckTest(unittest.TestCase):
    def test_accepts_exactly_one_python_block(self):
        cases = {
            "only a block": "```python\nprint('hi')\n```",
            "text around the block": "Here it is:\n```python\nprint('hi')\n```\nDone!",
            "spaces after the fences": "```python  \nprint('hi')\n```  \n",
            "capital P": "```Python\nprint('hi')\n```",
        }
        for name, reply in cases.items():
            with self.subTest(name):
                self.assertEqual(extract_code(reply), "print('hi')\n")

    def test_keeps_code_exactly_as_written(self):
        code = "for i in range(2):\n    print(i)  \n\nprint('end')\n"
        self.assertEqual(extract_code(f"```python\n{code}```"), code)

    def test_rejects_anything_else(self):
        cases = {
            "empty reply": "",
            "no block": "print('hi')",
            "two python blocks": "```python\na = 1\n```\n```python\nb = 2\n```",
            "a second block of another kind": "```python\nprint(1)\n```\n```\n1\n```",
            "no language label": "```\nprint('hi')\n```",
            "wrong language": "```cpp\nint x;\n```",
            "cut off before the end": "```python\nprint('hi')",
            "empty block": "```python\n\n```",
            "code on the opening line": "```python print('hi')\n```",
            "python label on both fences": "```python\nprint('hi')\n```python",
        }
        for name, reply in cases.items():
            with self.subTest(name):
                self.assertIsNone(extract_code(reply))


if __name__ == "__main__":
    unittest.main()
