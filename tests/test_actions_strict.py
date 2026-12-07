"""Strict-mode follow-ups against the stub corgi (feature 002, US2, SC-002).

Assumed contract until tals/corgi#199 lands (spec FR-012): `corgi message
--no-type`; support detected from `corgi help message`; a refusal for lack of a
channel, and any other failure reply that is not a typed delivery, becomes `skipped`.
"""
import json
import os
import unittest

from tests import helpers
from roundup import answers

ISSUE = "https://github.com/tals/corgi/issues/199"
HELP_WITH = """Usage:
  corgi message ID|current|pane:ID|headless:ID TEXT|--stdin [--no-type]
    prompt through the agent's own channel, or type it and press Enter
    --no-type  fail with ChannelUnavailable instead of typing
"""


def key(n):
    return "claude:00000000-0000-4000-8000-%012d" % n


class ModeCheckTest(unittest.TestCase):
    def setUp(self):
        self.env = helpers.StubEnv("corgi").__enter__()

    def tearDown(self):
        self.env.__exit__(None, None, None)

    def test_supported(self):
        self.env.write_fixture("help-message.txt", HELP_WITH)
        proc = self.env.run("mode-check", "--mode", "strict")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual([c["argv"] for c in self.env.invocations("corgi")],
                         [["help", "message"]])

    def test_unsupported_names_the_issue(self):
        proc = self.env.run("mode-check", "--mode", "strict")
        self.assertEqual(proc.returncode, 5)
        self.assertEqual(proc.stdout.strip(),
                         "strict mode is not supported by the installed Corgi (needs the "
                         "option requested in %s)" % ISSUE)

    def test_option_must_match_as_a_whole(self):
        self.env.write_fixture("help-message.txt",
                               "Usage:\n  corgi message ID --stdin [--no-type-ahead]\n")
        proc = self.env.run("mode-check", "--mode", "strict")
        self.assertEqual(proc.returncode, 5)

    def test_help_failing_is_unsupported(self):
        self.env.write_fixture("help-message.txt", "")
        self.env.write_fixture("help-message.txt.exit", "1")
        proc = self.env.run("mode-check", "--mode", "strict")
        self.assertEqual(proc.returncode, 5)
        self.assertIn(ISSUE, proc.stdout)

    def test_channel_and_direct_need_no_check(self):
        for mode in ("channel", "direct"):
            proc = self.env.run("mode-check", "--mode", mode)
            self.assertEqual(proc.returncode, 0)
        self.assertEqual(self.env.invocations("corgi"), [])


class StrictMessageTest(unittest.TestCase):
    def setUp(self):
        # No peer inbox file: the 001 channel pre-check would skip; strict must not run it.
        self.env = helpers.StubEnv("corgi", caller_pane=108).__enter__()
        out = self.env.run("gather")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.digest = self.env.path("digest.json")
        with open(self.digest, "w", encoding="utf-8") as fh:
            fh.write(out.stdout)
        self.env.write_fixture("message-notype-reply.json",
                               {"ok": True, "result": {"delivery": "message", "queued": False}})
        self.env.write_fixture("help-message.txt", HELP_WITH)
        self.env.clear_log()

    def tearDown(self):
        self.env.__exit__(None, None, None)

    def act(self, k, text="go on"):
        proc = self.env.run("act", "message", "--digest", self.digest, "--key", k,
                            "--mode", "strict", input=text)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def calls(self):
        return [c["argv"] for c in self.env.invocations("corgi")]

    def assertNeverTyped(self):
        for argv in self.calls():
            self.assertNotEqual(argv[:2], ["pane", "send"])
            if argv[0] == "message":
                self.assertIn("--no-type", argv)

    def test_delivered_through_the_channel(self):
        out = self.act(key(101))
        self.assertEqual(out, {"key": key(101), "verb": "message", "outcome": "done",
                               "reason": "message delivered", "delivery": "message",
                               "queued": False, "mode": "strict"})
        self.assertEqual(self.calls(), [["help", "message"], ["list", "--json"],
                                        ["message", "pane:101", "--stdin", "--json", "--no-type"]])
        msg = self.env.invocations("corgi")[-1]
        self.assertEqual(msg["stdin"], answers.RELAY_HEADER + "\n\ngo on")
        self.assertNeverTyped()

    def test_no_channel_is_skipped(self):
        self.env.write_fixture("message-notype-reply.json.exit", "1")
        self.env.write_fixture("message-notype-reply.json.stderr",
                               '{"ok":false,"err":"ChannelUnavailable"}\n')
        out = self.act(key(101))
        self.assertEqual((out["outcome"], out["reason"], out["mode"]),
                         ("skipped", "agent channel not available", "strict"))
        self.assertNeverTyped()

    def test_other_refusals_count_as_no_channel(self):
        # FR-012: any failure reply that is not a typed delivery counts as "no channel".
        for err, reason in (("MessageUnavailable", "agent channel not available"),
                            ("ChannelUnavailable: no peer inbox", "agent channel not available"),
                            ("AgentBusy", "agent channel not available (corgi: AgentBusy)")):
            with self.subTest(err=err):
                self.env.clear_log()
                self.env.write_fixture("message-notype-reply.json.exit", "1")
                self.env.write_fixture("message-notype-reply.json.stderr",
                                       json.dumps({"ok": False, "err": err}) + "\n")
                out = self.act(key(101))
                self.assertEqual((out["outcome"], out["reason"]), ("skipped", reason))
                sends = [c for c in self.calls() if c[0] == "message"]
                self.assertEqual(len(sends), 1)  # no retry
                self.assertNeverTyped()

    def test_refusal_in_a_successful_reply_is_skipped(self):
        self.env.write_fixture("message-notype-reply.json",
                               {"ok": False, "err": "ChannelUnavailable"})
        out = self.act(key(101))
        self.assertEqual((out["outcome"], out["reason"]),
                         ("skipped", "agent channel not available"))
        self.assertNeverTyped()

    def test_typed_in_a_failure_reply_is_still_failed(self):
        self.env.write_fixture("message-notype-reply.json",
                               {"ok": False, "err": "X", "result": {"delivery": "typed"}})
        out = self.act(key(101))
        self.assertEqual((out["outcome"], out["reason"]),
                         ("failed", "Corgi typed despite --no-type"))

    def test_unsupported_corgi_is_checked_before_every_send(self):
        self.env.write_fixture("help-message.txt", "Usage:\n  corgi message ID --stdin\n")
        out = self.act(key(101))
        self.assertEqual((out["outcome"], out["mode"]), ("failed", "strict"))
        self.assertIn(ISSUE, out["reason"])
        self.assertEqual(self.calls(), [["help", "message"]])

    def test_typed_despite_no_type_is_failed(self):
        self.env.write_fixture("message-notype-reply.json",
                               {"ok": True, "result": {"delivery": "typed", "queued": False}})
        out = self.act(key(101))
        self.assertEqual((out["outcome"], out["reason"]),
                         ("failed", "Corgi typed despite --no-type"))
        self.assertEqual(out["delivery"], "typed")
        self.assertFalse(os.path.exists(self.env.path(answers.SENT_FILE)))

    def test_recheck_mismatch_skips(self):
        doc = self.env.load_fixture_json("list.json")
        pane = next(p for p in doc["result"]["panes"] if p["id"] == 101)
        pane["agent"]["state"] = "working"
        self.env.write_fixture("list.json", doc)
        out = self.act(key(101))
        self.assertEqual(out["outcome"], "skipped")
        self.assertEqual(self.calls(), [["help", "message"], ["list", "--json"]])

    def test_headless(self):
        out = self.act(key(201))
        self.assertEqual(out["outcome"], "done")
        self.assertEqual(self.calls()[-1], ["message", "headless:5", "--stdin", "--json",
                                            "--no-type"])

    def test_refused_states_never_reach_corgi(self):
        for n in (104, 105, 106):
            out = self.act(key(n))
            self.assertEqual((out["outcome"], out["mode"]), ("skipped", "strict"))
        self.assertEqual(self.calls(), [])

    def test_done_writes_sent_record(self):
        self.act(key(101), text="go on\n")
        with open(self.env.path(answers.SENT_FILE), encoding="utf-8") as fh:
            rec = json.loads(fh.readline())
        self.assertEqual(rec["text"], "go on\n")


if __name__ == "__main__":
    unittest.main()
