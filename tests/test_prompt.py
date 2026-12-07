"""Prompt classification from a pane's screen text (feature 002, research R2).

Pure functions: screen text in, prompt state out. Only `empty` lets direct mode
type; anything the classifier cannot recognize is `unknown`.
"""
import os
import unittest

from tests import helpers
from roundup import prompt

SCREENS = os.path.join(helpers.FIXTURES_DIR, "corgi", "screens")
TYPED = "Please run the placeholder checks again and report the results."
NB = " "


def screen(name):
    with open(os.path.join(SCREENS, name + ".txt"), encoding="utf-8") as fh:
        return fh.read()


# Expected state per fixture and provider (T002 fixtures).
CLASSIFY = {
    "claude": {
        "claude-empty": "empty",
        "claude-placeholder": "empty",
        "claude-draft": "draft",
        # A grey prompt suggestion cannot be told from a draft in plain text: never type.
        "claude-suggestion": "draft",
        "claude-multi-marker": "unknown",
        "claude-after-plain": "draft",
        "claude-after-wrapped": "draft",
        "claude-after-pasted": "draft",
        # After a submit: the user turn above, the agent working, the input box empty.
        "claude-after-submitted": "empty",
        "codex-empty": "unknown",
        "unrecognized": "unknown",
    },
    "codex": {
        "codex-empty": "empty",
        "codex-draft": "draft",
        "codex-working": "unknown",
        "codex-popup": "draft",
        "codex-options": "unknown",
        "codex-scrolled": "unknown",
        "codex-after-plain": "draft",
        "codex-after-pasted": "draft",
        "claude-empty": "unknown",
        "unrecognized": "unknown",
    },
}

# contains_typed(provider, screen, TYPED) per fixture.
CONTAINS = {
    "claude": {
        "claude-empty": False,
        "claude-placeholder": False,
        "claude-draft": True,
        "claude-suggestion": True,
        # No recognizable input box: the check cannot tell (not verified).
        "claude-multi-marker": None,
        "claude-after-plain": True,
        "claude-after-wrapped": True,
        "claude-after-pasted": True,
        "claude-after-submitted": False,
        "unrecognized": None,
    },
    "codex": {
        "codex-empty": False,
        "codex-draft": False,
        "codex-working": False,
        "codex-popup": False,
        "codex-options": False,
        "codex-scrolled": False,
        "codex-after-plain": True,
        "codex-after-pasted": True,
        # No composer on the screen: the check cannot tell (not verified).
        "unrecognized": None,
    },
}


class ClassifyFixturesTest(unittest.TestCase):
    def test_every_fixture_is_pinned(self):
        names = {f[:-4] for f in os.listdir(SCREENS) if f.endswith(".txt")}
        pinned = set(CLASSIFY["claude"]) | set(CLASSIFY["codex"])
        self.assertEqual(names - pinned, set())

    def test_classify(self):
        for provider, cases in CLASSIFY.items():
            for name, state in cases.items():
                with self.subTest(provider=provider, screen=name):
                    got = prompt.classify(provider, screen(name))
                    self.assertEqual(got["state"], state, got)
                    self.assertEqual(set(got), {"state", "line"})

    def test_contains_typed(self):
        for provider, cases in CONTAINS.items():
            for name, expected in cases.items():
                with self.subTest(provider=provider, screen=name):
                    self.assertIs(prompt.contains_typed(provider, screen(name), TYPED), expected)


class ClaudeTest(unittest.TestCase):
    def test_empty_reports_marker_line(self):
        got = prompt.classify("claude", screen("claude-empty"))
        self.assertEqual(got, {"state": "empty", "line": "❯"})

    def test_draft_reports_input_line(self):
        got = prompt.classify("claude", screen("claude-draft"))
        self.assertEqual(got["state"], "draft")
        self.assertIn("placeholder draft", got["line"])

    def test_earlier_prompts_outside_the_box_do_not_count(self):
        # claude-empty has an earlier `❯ question` in the scrollback above the box.
        self.assertIn("❯" + NB + "placeholder earlier question", screen("claude-empty"))
        self.assertEqual(prompt.classify("claude", screen("claude-empty"))["state"], "empty")

    def test_old_bordered_box(self):
        top = "╭" + "─" * 40 + "╮"
        bottom = "╰" + "─" * 40 + "╯"
        for line, state in (("│ >" + " " * 39 + "│", "empty"),
                            ('│ > Try "fix lint errors"' + " " * 17 + "│", "empty"),
                            ("│ > some draft" + " " * 28 + "│", "draft")):
            with self.subTest(line=line):
                text = "\n".join(["⏺ answer", "", top, line, bottom, "  ? for shortcuts"])
                self.assertEqual(prompt.classify("claude", text)["state"], state)

    def test_no_bottom_rule_is_unknown(self):
        text = "─" * 40 + "\n❯\n"
        self.assertEqual(prompt.classify("claude", text)["state"], "unknown")

    def test_box_without_marker_is_unknown(self):
        text = "\n".join(["─" * 40, "  something else", "─" * 40, ""])
        self.assertEqual(prompt.classify("claude", text)["state"], "unknown")


class CodexTest(unittest.TestCase):
    def test_placeholder_with_footer_is_empty(self):
        got = prompt.classify("codex", screen("codex-empty"))
        self.assertEqual(got, {"state": "empty", "line": "› Ask Codex to do anything"})

    def test_last_marker_line_is_the_composer(self):
        # The earlier user turn `› placeholder earlier question` is in the scrollback.
        self.assertTrue(screen("codex-empty").startswith("› placeholder earlier"))
        self.assertEqual(prompt.classify("codex", screen("codex-empty"))["state"], "empty")

    def test_footer_further_than_three_lines_does_not_count(self):
        text = "\n".join(["› Ask Codex to do anything", "", "", "", "  ? for shortcuts"])
        self.assertEqual(prompt.classify("codex", text)["state"], "unknown")

    def test_short_text_contained(self):
        text = "\n".join(["› hi", "", "  status line", ""])
        self.assertTrue(prompt.contains_typed("codex", text, "hi"))
        self.assertFalse(prompt.contains_typed("codex", text, "hello there"))


class GeneralTest(unittest.TestCase):
    def test_unknown_provider(self):
        for name in ("claude-empty", "codex-empty"):
            self.assertEqual(prompt.classify("gemini", screen(name)),
                             {"state": "unknown", "line": None})
        self.assertTrue(prompt.contains_typed("gemini", screen("claude-empty"), TYPED))

    def test_empty_or_missing_screen(self):
        for provider in ("claude", "codex"):
            self.assertEqual(prompt.classify(provider, "")["state"], "unknown")
            self.assertEqual(prompt.classify(provider, None)["state"], "unknown")


if __name__ == "__main__":
    unittest.main()
