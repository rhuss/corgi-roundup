"""Direct-mode delivery policy (feature 002): shaping, guard order, outcomes.

delivery.py is backend-neutral: it never runs a subprocess. The guard order and
reasons follow research R3; the outcome reuses adapters.corgi.outcome().
"""
import os
import unittest

from tests import helpers
from roundup import delivery
from roundup.adapters import corgi


def check(ok=True, reason="", agent_state="idle", hibernated=False, exited=False):
    """A re-check result as the adapter hands it to evaluate_pre_guards."""
    return {"ok": ok, "reason": reason, "agent_state": agent_state,
            "hibernated": hibernated, "exited": exited}


def no_shell():
    return False


class ShapeTest(unittest.TestCase):
    def test_only_real_line_breaks_are_joined(self):
        # Control and separator characters stay for the control-character guard (FR-007c).
        for text in ("a\x85b", "a b", "a b", "a\x0bb", "a\x0cb", "a\x1cb"):
            with self.subTest(text=repr(text)):
                self.assertEqual(delivery.shape_direct(text), text)

    def test_line_breaks_become_single_spaces(self):
        self.assertEqual(delivery.shape_direct("Please push the branch\nand open a PR."),
                         "Please push the branch and open a PR.")

    def test_blank_line_runs_collapse(self):
        self.assertEqual(delivery.shape_direct("First part.\n\n\n\nSecond part.\r\n"),
                         "First part. Second part.")

    def test_list_markers_kept(self):
        text = "Two things:\n- push the branch\n  - open a PR\n1. then report back\n* done"
        self.assertEqual(delivery.shape_direct(text),
                         "Two things: - push the branch - open a PR 1. then report back * done")

    def test_trimmed(self):
        self.assertEqual(delivery.shape_direct("  \n\n  go on  \n\n"), "go on")

    def test_idempotent(self):
        for text in ("a\nb", "  a  \n\n b ", "x", "- a\n- b\n\n\nc", "keep  inner  spaces"):
            once = delivery.shape_direct(text)
            self.assertEqual(delivery.shape_direct(once), once)

    def test_inner_spacing_of_a_line_is_kept(self):
        self.assertEqual(delivery.shape_direct("keep  inner  spaces"), "keep  inner  spaces")

    def test_empty(self):
        self.assertEqual(delivery.shape_direct(" \n\n "), "")


class CommandPrefixTest(unittest.TestCase):
    def test_prefixes(self):
        for text in ("/clear", "  !rm -rf build", "\n# heading", "#tag"):
            self.assertTrue(delivery.command_prefix(text), text)
        for text in ("please /clear later", "go on", "", "  - item"):
            self.assertFalse(delivery.command_prefix(text), text)


class PreGuardTest(unittest.TestCase):
    def guard(self, result, text="go on", idle_shell=no_shell):
        return delivery.evaluate_pre_guards(result, text, idle_shell=idle_shell)

    def assertFails(self, got, guard, reason):
        self.assertEqual(got, {"ok": False, "guard": guard, "reason": reason})

    def test_all_pass(self):
        self.assertEqual(self.guard(check()), {"ok": True, "guard": None, "reason": None})

    def test_recheck_reason_kept(self):
        got = self.guard(check(ok=False, reason="pane 101 no longer exists"))
        self.assertFails(got, "recheck", "pane 101 no longer exists")

    def test_hibernated(self):
        self.assertFails(self.guard(check(hibernated=True)), "hibernated", "pane is hibernated")

    def test_exited(self):
        self.assertFails(self.guard(check(exited=True)), "exited", "pane has exited")

    def test_bare_shell(self):
        self.assertFails(self.guard(check(), idle_shell=lambda: True),
                         "agent_present", "no agent in the pane (bare shell)")
        self.assertFails(self.guard(check(agent_state="exited")),
                         "agent_present", "no agent in the pane (bare shell)")

    def test_bare_shell_check_failed(self):
        self.assertFails(self.guard(check(), idle_shell=lambda: None),
                         "agent_present", "could not check for a bare shell")

    def test_exited_agent_needs_no_shell_check(self):
        self.assertFails(self.guard(check(agent_state="exited"), idle_shell=lambda: None),
                         "agent_present", "no agent in the pane (bare shell)")

    def test_not_idle(self):
        for state, reason in (("working", "agent is working"),
                              ("starting", "agent is starting up"),
                              ("blocked", "agent is waiting on a prompt"),
                              ("unknown", "agent state unknown")):
            self.assertFails(self.guard(check(agent_state=state)), "idle", reason)

    def test_command_prefix(self):
        for text in ("/compact", "!ls", "# note"):
            self.assertFails(self.guard(check(), text=text), "command_prefix",
                             "would be read as a command")

    def test_first_failure_decides(self):
        # Re-check before everything; hibernated before exited; shell before idle; idle before text.
        self.assertEqual(self.guard(check(ok=False, reason="x", hibernated=True), "/x")["guard"],
                         "recheck")
        self.assertEqual(self.guard(check(hibernated=True, exited=True))["guard"], "hibernated")
        self.assertEqual(self.guard(check(exited=True), idle_shell=lambda: True)["guard"],
                         "exited")
        self.assertEqual(self.guard(check(agent_state="working"),
                                    idle_shell=lambda: True)["guard"], "agent_present")
        self.assertEqual(self.guard(check(agent_state="working"), "/x")["guard"], "idle")

    def test_shell_check_runs_only_after_earlier_guards_pass(self):
        calls = []

        def probe():
            calls.append(1)
            return False

        self.guard(check(ok=False, reason="gone"), idle_shell=probe)
        self.guard(check(hibernated=True), idle_shell=probe)
        self.guard(check(exited=True), idle_shell=probe)
        self.assertEqual(calls, [])
        self.guard(check(), idle_shell=probe)
        self.assertEqual(calls, [1])

    def test_guard_names_in_order(self):
        self.assertEqual(delivery.GUARDS, ("recheck", "hibernated", "exited", "agent_present",
                                           "idle", "command_prefix", "control_chars",
                                           "prompt_empty"))

    def test_control_chars(self):
        for text in ("ok\x1b[201~", "hello\x15/clear", "a\tb", "\u200b/clear", "\ufeffhi",
                     "x\x03", "rtl \u202e text", "\x7f", "a\x85b"):
            with self.subTest(text=repr(text)):
                self.assertTrue(delivery.control_chars(text))
                self.assertFails(self.guard(check(), text=text), "control_chars",
                                 "contains control or invisible characters")
        for text in ("plain text", "Umlaute äöü and emoji 🎉", "nbsp\u00a0kept", "- item 1 - item 2"):
            with self.subTest(text=text):
                self.assertFalse(delivery.control_chars(text))
                self.assertTrue(self.guard(check(), text=text)["ok"])

    def test_command_prefix_before_control_chars(self):
        self.assertEqual(self.guard(check(), text="/x\x1b")["guard"], "command_prefix")


class SendTimeGuardTest(unittest.TestCase):
    def test_still_idle_passes(self):
        self.assertTrue(delivery.send_time_guard(check())["ok"])

    def test_changes_fail_as_recheck(self):
        for c, reason in (
                (check(ok=False, reason="pane 7 no longer exists"),
                 "changed while checking: pane 7 no longer exists"),
                (check(agent_state="working"), "changed while checking: agent no longer idle"),
                (check(hibernated=True), "changed while checking: agent no longer idle"),
                (check(exited=True), "changed while checking: agent no longer idle")):
            with self.subTest(reason=reason):
                got = delivery.send_time_guard(c)
                self.assertEqual((got["ok"], got["guard"], got["reason"]),
                                 (False, "recheck", reason))


class PromptGuardTest(unittest.TestCase):
    def test_states(self):
        self.assertEqual(delivery.prompt_guard({"state": "empty", "line": "❯"}),
                         {"ok": True, "guard": None, "reason": None})
        self.assertEqual(delivery.prompt_guard({"state": "draft", "line": "x"}),
                         {"ok": False, "guard": "prompt_empty", "reason": "draft in the prompt"})
        for state in ({"state": "unknown", "line": None}, None):
            self.assertEqual(delivery.prompt_guard(state),
                             {"ok": False, "guard": "prompt_empty",
                              "reason": "prompt could not be checked"})


class OutcomeTest(unittest.TestCase):
    session = {"key": "claude:s1"}

    def test_channel_mode_omitted(self):
        for mode in (None, "channel"):
            out = corgi.outcome(self.session, "message", "done", "message delivered",
                                delivery="message", mode=mode)
            self.assertEqual(out, {"key": "claude:s1", "verb": "message", "outcome": "done",
                                   "reason": "message delivered", "delivery": "message"})

    def test_direct_mode_and_guard(self):
        out = corgi.outcome(self.session, "message", "skipped", "draft in the prompt",
                            mode="direct", guard="prompt_empty")
        self.assertEqual(out, {"key": "claude:s1", "verb": "message", "outcome": "skipped",
                               "reason": "draft in the prompt", "mode": "direct",
                               "guard": "prompt_empty"})
        self.assertEqual(list(out), ["key", "verb", "outcome", "reason", "mode", "guard"])

    def test_extras_come_before_mode(self):
        out = corgi.outcome(self.session, "message", "done", "typed into the pane",
                            delivery="typed", mode="direct")
        self.assertEqual(list(out), ["key", "verb", "outcome", "reason", "delivery", "mode"])


class NeutralityTest(unittest.TestCase):
    def test_policy_modules_run_nothing(self):
        for name in ("delivery.py", "prompt.py"):
            with open(os.path.join(helpers.LIB_DIR, "roundup", name), encoding="utf-8") as fh:
                source = fh.read()
            imports = [l.strip() for l in source.splitlines()
                       if l.startswith(("import ", "from "))]
            for line in imports:
                self.assertNotRegex(line, r"\b(subprocess|os|adapters)\b", name)


if __name__ == "__main__":
    unittest.main()
