"""Direct-mode follow-ups against the stub corgi (feature 002, US1, SC-001).

`act message --mode direct` types the confirmed text into the pane with
`corgi pane send` only after every guard of research R3 passed, and never falls
back to the agent's channel. Every corgi command issued is recorded.
"""
import json
import os
import shutil
import unittest
from unittest import mock

from tests import helpers
from roundup import answers
from roundup.adapters import corgi

SCREENS = os.path.join(helpers.FIXTURES_DIR, "corgi", "screens")
TEXT = "Please run the placeholder checks again\nand report the results.\n"
SHAPED = "Please run the placeholder checks again and report the results."


def sid(n, provider="claude"):
    if provider == "codex":
        return "019a0000-0000-7000-8000-%012d" % n
    return "00000000-0000-4000-8000-%012d" % n


def key(n, provider="claude"):
    return "%s:%s" % (provider, sid(n, provider))


def rpc_read(pane):
    return ["rpc", json.dumps({"op": "session.command", "protocol": 5,
                               "command": {"pane.read": {"target": pane, "view": "screen"}}},
                              separators=(",", ":"))]


def send(pane):
    return ["pane", "send", str(pane), "--stdin", "--enter"]


IDLE = ["pane", "idle", "--json"]
LIST = ["list", "--json"]


class DirectCase(unittest.TestCase):
    wait = "0"

    def setUp(self):
        self.env = helpers.StubEnv("corgi", caller_pane=108,
                                   extra_env={"ROUNDUP_TEST_POST_SEND_WAIT": self.wait}
                                   ).__enter__()
        self.transcript = self.env.path("transcript-101.jsonl")
        with open(self.transcript, "wb") as fh:
            fh.write(b"x" * 99 + b"\n")

        def setup(r):
            self.pane_of(r, 101)["agent"]["transcript"] = self.transcript
            self.pane_of(r, 103)["agent"]["state"] = "idle"
            exited = self.pane_of(r, 107)
            exited["exited"] = True  # process gone, pane still open (not hibernated)

        self.edit_list(setup)
        self.gather()
        self.screen(101, "claude-empty")
        self.screen(102, "claude-empty")
        self.screen(103, "codex-empty")
        self.screen(112, "claude-empty")
        # What the panes show after a submitted send: the turn above, the prompt empty.
        for pane in (101, 102, 112):
            self.screen(pane, "claude-after-submitted", ".after.txt")
        self.screen(103, "codex-working", ".after.txt")

    def tearDown(self):
        self.env.__exit__(None, None, None)

    def gather(self):
        out = self.env.run("gather")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.digest = self.env.path("digest.json")
        with open(self.digest, "w", encoding="utf-8") as fh:
            fh.write(out.stdout)
        self.env.clear_log()

    def edit_list(self, fn):
        doc = self.env.load_fixture_json("list.json")
        fn(doc["result"])
        self.env.write_fixture("list.json", doc)

    @staticmethod
    def pane_of(result, pane_id):
        return next(p for p in result["panes"] if p["id"] == pane_id)

    def screen(self, pane, name, suffix=".txt"):
        os.makedirs(os.path.join(self.env.fixtures, "screens"), exist_ok=True)
        shutil.copy(os.path.join(SCREENS, name + ".txt"),
                    os.path.join(self.env.fixtures, "screens", "%s%s" % (pane, suffix)))

    def act(self, k, text=SHAPED + "\n", mode="direct"):
        proc = self.env.run("act", "message", "--digest", self.digest, "--key", k,
                            "--mode", mode, input=text)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.strip().splitlines()
        self.assertEqual(len(lines), 1, proc.stdout)
        return json.loads(lines[0])

    def calls(self):
        return [c["argv"] for c in self.env.invocations("corgi")]

    def sends(self):
        return [c for c in self.env.invocations("corgi") if c["argv"][:2] == ["pane", "send"]]

    def messages(self):
        return [c for c in self.env.invocations("corgi") if c["argv"][:1] == ["message"]]

    def sent_records(self):
        path = self.env.path(answers.SENT_FILE)
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def assertSkipped(self, out, guard, reason):
        self.assertEqual((out["outcome"], out["reason"]), ("skipped", reason), out)
        self.assertEqual(out.get("guard"), guard, out)
        self.assertEqual(out.get("mode"), "direct", out)
        self.assertNotIn("delivery", out)
        # FR-006: nothing typed and no fallback to the agent's channel.
        self.assertEqual(self.sends(), [])
        self.assertEqual(self.messages(), [])
        self.assertEqual(self.sent_records(), [])


class TypedTest(DirectCase):
    def test_idle_claude_with_empty_prompt_is_typed(self):
        out = self.act(key(101))
        self.assertEqual(out, {"key": key(101), "verb": "message", "outcome": "done",
                               "reason": "typed into the pane and submitted",
                               "delivery": "typed", "mode": "direct"})
        self.assertEqual(self.calls(),
                         [LIST, IDLE, LIST, rpc_read(101), send(101), rpc_read(101)])
        sends = self.sends()
        self.assertEqual(len(sends), 1)
        self.assertEqual(sends[0]["stdin"], SHAPED)  # shaped, no relay header
        self.assertNotIn(answers.RELAY_HEADER, sends[0]["stdin"])
        self.assertEqual(self.messages(), [])

    def test_unshaped_text_is_refused_not_reshaped(self):
        out = self.act(key(101), text=TEXT)
        self.assertEqual(out["outcome"], "skipped")
        self.assertIn("text not shaped for direct mode", out["reason"])
        self.assertEqual(self.sends(), [])
        self.assertEqual(self.messages(), [])
        self.assertEqual(self.sent_records(), [])

    def test_sent_record_stores_typed_text_and_offset_before_typing(self):
        self.act(key(101))
        records = self.sent_records()
        self.assertEqual(len(records), 1)
        rec = records[0]
        self.assertEqual(rec["text"], SHAPED)
        self.assertEqual(rec["transcript"], self.transcript)
        self.assertEqual(rec["offset"], 100)
        self.assertEqual(rec["sent_at"], helpers.TEST_NOW)

    def test_codex_is_typed_and_done(self):
        out = self.act(key(103, "codex"))
        self.assertEqual((out["outcome"], out["reason"], out["delivery"]),
                         ("done", "typed into the pane and submitted", "typed"))
        sends = self.sends()
        self.assertEqual(len(sends), 1)
        self.assertEqual(sends[0]["stdin"], SHAPED)
        self.assertEqual(self.messages(), [])

    def test_stale_session_goes_through_the_same_guards(self):
        # FR-007a: a session outside the proposed list (session 111 in pane 112) is checked
        # the same way.
        out = self.act(key(111))
        self.assertEqual(out["outcome"], "done")
        self.assertEqual(self.calls(),
                         [LIST, IDLE, LIST, rpc_read(112), send(112), rpc_read(112)])

    def test_rpc_error_falls_back_to_pane_read(self):
        self.env.write_fixture("rpc-reply.json", '{"ok":false,"err":"UnknownOperation"}\n')
        out = self.act(key(101))
        self.assertEqual(out["outcome"], "done")
        reads = ["pane", "read", "101", "--lines", "40", "--json"]
        self.assertEqual(self.calls(),
                         [LIST, IDLE, LIST, rpc_read(101), reads, send(101), rpc_read(101), reads])

    def test_rpc_nonzero_exit_falls_back_to_pane_read(self):
        self.env.write_fixture("rpc-reply.json", "")
        self.env.write_fixture("rpc-reply.json.exit", "1")
        out = self.act(key(101))
        self.assertEqual(out["outcome"], "done")
        self.assertIn(["pane", "read", "101", "--lines", "40", "--json"], self.calls())


class GuardTest(DirectCase):
    def test_working(self):
        self.assertSkipped(self.act(key(102)), "idle", "agent is working")

    def test_starting(self):
        self.edit_list(lambda r: self.pane_of(r, 103)["agent"].__setitem__("state",
                                                                         "initializing"))
        self.gather()
        self.assertSkipped(self.act(key(103, "codex")), "idle", "agent is starting up")

    def test_blocked(self):
        self.assertSkipped(self.act(key(104)), "idle", "agent is waiting on a prompt")

    def test_hibernated(self):
        self.assertSkipped(self.act(key(106)), "hibernated", "pane is hibernated")

    def test_exited_process(self):
        self.assertSkipped(self.act(key(107)), "exited", "pane has exited")

    def test_agent_gone_to_shell_state(self):
        # Raw state unknown without a brand maps to exited: no agent in the pane.
        self.assertSkipped(self.act(key(105)), "agent_present", "no agent in the pane (bare shell)")

    def test_bare_shell_listed_by_pane_idle(self):
        self.env.write_fixture("pane-idle.json", {"ok": True, "panes": [
            {"pane": 101, "tab": 1, "workspace": 1, "cwd": "/Users/me/project"}]})
        self.assertSkipped(self.act(key(101)), "agent_present", "no agent in the pane (bare shell)")

    def test_pane_idle_failing(self):
        self.env.write_fixture("pane-idle.json.exit", "1")
        self.env.write_fixture("pane-idle.json.stderr", '{"ok":false,"err":"Timeout"}\n')
        self.assertSkipped(self.act(key(101)), "agent_present", "could not check for a bare shell")

    def test_recheck_mismatch(self):
        self.edit_list(lambda r: self.pane_of(r, 101)["agent"].__setitem__(
            "changed_at", self.pane_of(r, 101)["agent"]["changed_at"] + 5_000_000))
        out = self.act(key(101))
        self.assertSkipped(out, "recheck", "last change time changed since the snapshot")
        self.assertEqual(self.calls(), [LIST])

    def test_pane_gone(self):
        self.edit_list(lambda r: r.__setitem__("panes", [p for p in r["panes"] if p["id"] != 101]))
        self.assertSkipped(self.act(key(101)), "recheck", "pane 101 no longer exists")

    def test_command_prefixes(self):
        for text in ("/clear", "  !rm -rf build", "# heading more"):
            self.env.clear_log()
            out = self.act(key(101), text=text)
            self.assertSkipped(out, "command_prefix", "would be read as a command")
            self.assertNotIn(rpc_read(101), self.calls())

    def test_control_characters(self):
        # ESC, Ctrl-U, Tab, a zero-width space in front of `/`, a byte-order mark: refused.
        for text in ("ok\x1b[201~/clear", "hello\x15/clear", "a\tb", "\u200b/clear",
                     "\ufeff!rm -rf build", "x\x03",
                     # Separators that str.splitlines() would have turned into spaces.
                     "a\x85b", "hello\u2028/clear", "a\x0bb", "a\x1cb"):
            with self.subTest(text=text):
                self.env.clear_log()
                out = self.act(key(101), text=text)
                self.assertSkipped(out, "control_chars", "contains control or invisible characters")
                self.assertNotIn(rpc_read(101), self.calls())

    def test_draft_in_the_prompt(self):
        self.screen(101, "claude-draft")
        self.assertSkipped(self.act(key(101)), "prompt_empty", "draft in the prompt")

    def test_suggestion_counts_as_draft(self):
        self.screen(101, "claude-suggestion")
        self.assertSkipped(self.act(key(101)), "prompt_empty", "draft in the prompt")

    def test_unknown_prompt(self):
        self.screen(101, "unrecognized")
        self.assertSkipped(self.act(key(101)), "prompt_empty", "prompt could not be checked")

    def test_unreadable_screen(self):
        os.remove(os.path.join(self.env.fixtures, "screens", "101.txt"))
        out = self.act(key(101))
        self.assertSkipped(out, "prompt_empty", "prompt could not be checked")
        self.assertIn(["pane", "read", "101", "--lines", "40", "--json"], self.calls())


class PostSendTest(DirectCase):
    def test_text_left_in_the_prompt_fails(self):
        self.screen(101, "claude-after-plain", ".after.txt")
        out = self.act(key(101))
        self.assertEqual((out["outcome"], out["reason"]),
                         ("failed", "typed but not submitted (text left in the prompt)"))
        self.assertEqual(out["mode"], "direct")
        self.assertEqual(len(self.sends()), 1)  # no retry
        self.assertEqual(self.sent_records(), [])

    def test_wrapped_and_pasted_text_left_in_the_prompt_fails(self):
        for name in ("claude-after-wrapped", "claude-after-pasted"):
            self.env.clear_log()
            self.screen(101, name, ".after.txt")
            out = self.act(key(101))
            self.assertEqual((out["outcome"], out["reason"]),
                             ("failed", "typed but not submitted (text left in the prompt)"), name)
            self.assertEqual(len(self.sends()), 1)
            self.assertEqual(self.sent_records(), [])

    def test_screen_not_redrawn_after_send_is_unverified(self):
        # The pre-send screen proves nothing about the send (Codex review P2).
        os.remove(os.path.join(self.env.fixtures, "screens", "101.after.txt"))
        out = self.act(key(101))
        self.assertEqual((out["outcome"], out["reason"]),
                         ("done", "typed; submission not verified"))

    def test_claude_box_not_found_after_send_is_unverified(self):
        self.screen(101, "unrecognized", ".after.txt")
        out = self.act(key(101))
        self.assertEqual((out["outcome"], out["reason"]),
                         ("done", "typed; submission not verified"))

    def test_codex_text_left_in_the_composer_fails(self):
        self.screen(103, "codex-after-pasted", ".after.txt")
        out = self.act(key(103, "codex"))
        self.assertEqual((out["outcome"], out["reason"]),
                         ("failed", "typed but not submitted (text left in the prompt)"))

    def test_unreadable_after_send_is_done_unverified(self):
        open(os.path.join(self.env.fixtures, "screens", "101.after.unreadable"), "w").close()
        out = self.act(key(101))
        self.assertEqual((out["outcome"], out["reason"], out["delivery"]),
                         ("done", "typed; submission not verified", "typed"))
        self.assertEqual(len(self.sent_records()), 1)

    def test_codex_composer_not_found_after_send_is_unverified(self):
        self.screen(103, "unrecognized", ".after.txt")
        out = self.act(key(103, "codex"))
        self.assertEqual((out["outcome"], out["reason"]),
                         ("done", "typed; submission not verified"))

    def test_pane_send_error_fails_without_retry_or_fallback(self):
        self.env.write_fixture("pane-send-reply.json.exit", "1")
        self.env.write_fixture("pane-send-reply.json.stderr",
                               '{"ok":false,"err":"PaneExited"}\n')
        out = self.act(key(101))
        self.assertEqual((out["outcome"], out["reason"]), ("failed", "PaneExited"))
        self.assertEqual(len(self.sends()), 1)
        self.assertEqual(self.messages(), [])
        self.assertEqual(self.calls()[-1], send(101))  # no post-send read after a failure


class SendTimeRecheckTest(unittest.TestCase):
    """The agent state is checked again right before typing (narrows the TOCTOU gap)."""

    SESSION = {"key": "claude:x", "kind": "pane", "pane": 7, "provider": "claude"}

    def live(self, state, changed=1):
        return {"id": 7, "agent": {"state": state, "changed_at": changed, "brand": "claude"}}

    def run_direct(self, second):
        first = {"ok": True, "reason": "", "live": self.live("idle")}
        typed = []
        with open(os.path.join(SCREENS, "claude-empty.txt"), encoding="utf-8") as fh:
            empty = fh.read()
        with mock.patch.object(corgi, "recheck", side_effect=[first, second]), \
                mock.patch.object(corgi, "_idle_shell", return_value=False), \
                mock.patch.object(corgi, "_pane_screen", return_value=empty), \
                mock.patch.object(corgi, "_type_text",
                                  side_effect=lambda p, t: typed.append(t) or (True, None)), \
                mock.patch.object(corgi, "_submitted", return_value=True):
            return corgi.message(self.SESSION, "go on", mode="direct"), typed

    def test_changed_before_send_is_skipped(self):
        second = {"ok": False, "reason": "agent state changed: idle -> working",
                  "live": self.live("working")}
        out, typed = self.run_direct(second)
        self.assertEqual((out["outcome"], out["guard"]), ("skipped", "recheck"))
        self.assertEqual(out["reason"],
                         "changed while checking: agent state changed: idle -> working")
        self.assertEqual(typed, [])

    def test_unchanged_is_typed(self):
        out, typed = self.run_direct({"ok": True, "reason": "", "live": self.live("idle")})
        self.assertEqual(out["outcome"], "done")
        self.assertEqual(typed, ["go on"])


class TypeTextTest(unittest.TestCase):
    def test_timeout_says_the_text_may_have_been_typed(self):
        with mock.patch.object(corgi, "_run",
                               return_value=(-1, "", "corgi pane timed out after 15s")):
            ok, error = corgi._type_text(7, "go on")
        self.assertFalse(ok)
        self.assertEqual(error, "corgi pane timed out after 15s; the text may have reached "
                                "the pane, check it")

    def test_corgi_error_is_passed_through(self):
        with mock.patch.object(corgi, "_run",
                               return_value=(1, "", '{"ok":false,"err":"PaneExited"}\n')):
            self.assertEqual(corgi._type_text(7, "go on"), (False, "PaneExited"))


class SubmittedLoopTest(unittest.TestCase):
    """corgi._submitted with a fake clock: poll order, deadline, unverifiable reads."""

    SESSION = {"pane": 7, "provider": "claude"}
    TEXT = "Please run the placeholder checks again and report the results."

    def setUp(self):
        self.now = 0.0
        self.sleeps = []
        names = ("claude-empty", "claude-after-plain", "claude-after-submitted", "unrecognized")
        self.s = {}
        for n in names:
            with open(os.path.join(SCREENS, n + ".txt"), encoding="utf-8") as fh:
                self.s[n] = fh.read()

    def sleep(self, secs):
        self.sleeps.append(secs)
        self.now += secs

    def run_loop(self, reads, wait="1.5"):
        seq = list(reads)
        calls = []

        def screen(_pane):
            calls.append(self.now)
            return seq.pop(0) if len(seq) > 1 else seq[0]

        with mock.patch.dict(os.environ, {"ROUNDUP_TEST_POST_SEND_WAIT": wait}), \
                mock.patch.object(corgi, "_pane_screen", side_effect=screen):
            got = corgi._submitted(self.SESSION, self.TEXT, before=self.s["claude-empty"],
                                   sleep=self.sleep, clock=lambda: self.now)
        return got, calls

    def test_held_then_cleared_is_submitted(self):
        got, calls = self.run_loop([self.s["claude-after-plain"], self.s["claude-after-plain"],
                                    self.s["claude-after-submitted"]])
        self.assertIs(got, True)
        self.assertEqual(len(calls), 3)

    def test_held_until_the_deadline_is_not_submitted(self):
        got, calls = self.run_loop([self.s["claude-after-plain"]])
        self.assertIs(got, False)
        self.assertAlmostEqual(sum(self.sleeps), 1.5)
        self.assertEqual(len(calls), 5)  # 0.3, 0.6, 0.9, 1.2, 1.5

    def test_unchanged_screen_then_cleared_is_submitted(self):
        got, _ = self.run_loop([self.s["claude-empty"], self.s["claude-after-submitted"]])
        self.assertIs(got, True)

    def test_unchanged_screen_until_the_deadline_is_unverified(self):
        got, _ = self.run_loop([self.s["claude-empty"]])
        self.assertIsNone(got)

    def test_held_then_unreadable_stays_not_submitted(self):
        got, _ = self.run_loop([self.s["claude-after-plain"], None])
        self.assertIs(got, False)

    def test_unrecognized_until_the_deadline_is_unverified(self):
        got, _ = self.run_loop([self.s["unrecognized"]])
        self.assertIsNone(got)

    def test_zero_wait_reads_once(self):
        got, calls = self.run_loop([self.s["claude-after-plain"]], wait="0")
        self.assertIs(got, False)
        self.assertEqual(len(calls), 1)

    def test_test_wait_is_clamped(self):
        with mock.patch.dict(os.environ, {"ROUNDUP_TEST_POST_SEND_WAIT": "inf"}):
            self.assertEqual(corgi._post_send_wait(), corgi.POST_SEND_WAIT_MAX)
        with mock.patch.dict(os.environ, {"ROUNDUP_TEST_POST_SEND_WAIT": "nan"}):
            self.assertEqual(corgi._post_send_wait(), corgi.POST_SEND_WAIT)


class PostSendPollTest(DirectCase):
    wait = "0.9"  # first read after one 0.3 s interval, then polls every 0.3 s

    def test_polls_until_the_deadline(self):
        self.screen(101, "claude-after-plain", ".after.txt")
        out = self.act(key(101))
        self.assertEqual(out["outcome"], "failed")
        reads_after = [c for c in self.calls()[self.calls().index(send(101)):]
                       if c == rpc_read(101)]
        self.assertGreaterEqual(len(reads_after), 2)


class HeadlessTest(DirectCase):
    def test_headless_uses_its_own_channel_with_relay_header(self):
        out = self.act(key(201), text=TEXT)
        self.assertEqual(out["outcome"], "done")
        self.assertEqual(out["delivery"], "message")
        self.assertEqual(out["mode"], "direct")
        self.assertIn("headless", out["reason"])
        msgs = self.messages()
        self.assertEqual([m["argv"] for m in msgs], [["message", "headless:5", "--stdin", "--json"]])
        # Not typed, so not shaped: the confirmed text goes as in 001 (research R4).
        self.assertEqual(msgs[0]["stdin"], answers.RELAY_HEADER + "\n\n" + TEXT)
        self.assertEqual(self.sends(), [])
        self.assertEqual(self.sent_records()[0]["text"], TEXT)


class TypedAnswerTest(unittest.TestCase):
    """FR-014a: a typed follow-up is a plain user turn; the answer check finds it."""

    def test_claude_typed_turn(self):
        records = [
            {"type": "user", "message": {"role": "user", "content": SHAPED}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Done."}]}},
            {"type": "system", "subtype": "turn_duration", "timestamp": "2026-11-22T12:01:00Z"},
        ]
        got = answers.find_answer("claude", records, SHAPED)
        self.assertEqual((got["status"], got["answer"]), ("answered", "Done."))

    def test_codex_typed_turn(self):
        records = [
            {"payload": {"type": "user_message", "message": SHAPED}},
            {"payload": {"type": "agent_message", "message": "Done."}},
            {"payload": {"type": "task_complete"}, "timestamp": "2026-11-22T12:01:00Z"},
        ]
        got = answers.find_answer("codex", records, SHAPED)
        self.assertEqual((got["status"], got["answer"]), ("answered", "Done."))


if __name__ == "__main__":
    unittest.main()
