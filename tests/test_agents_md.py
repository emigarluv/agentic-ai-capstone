"""Checks that AGENTS.md matches the harness and doesn't give away any answers."""

import re
import unittest
from pathlib import Path

from harness import config
from harness.safety import MODULES

TEXT = (Path(__file__).resolve().parent.parent / "agent" / "AGENTS.md").read_text()


class AgentsMdTest(unittest.TestCase):
    def test_matches_the_board_and_safety_filter(self):
        self.assertIn(f"The built-in LED is on GPIO {config.LED_PIN}.", TEXT)
        listed = re.search(r"Allowed modules: (.*)\.", TEXT)[1].split(", ")
        self.assertEqual(listed, MODULES)

    def test_does_not_mention_the_tasks_or_include_code(self):
        for word in ("hello", "blink", "hz", "sos", "morse", "prime", "sleep", "range",
                     "pin(", "import", "```"):
            self.assertNotIn(word, TEXT.lower())

    def test_is_short_and_stays_the_same_in_langflow(self):
        self.assertLess(len(TEXT.split()), 150)
        self.assertNotIn("{", TEXT)  # Langflow replaces some text inside braces


if __name__ == "__main__":
    unittest.main()
