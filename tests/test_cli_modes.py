"""Delivery modes on the command line (feature 002): shaping and channel invariance.

Channel mode (no `--mode`, or `--mode channel`) must stay byte-identical to the
golden files recorded with the unchanged 001 code (task T000, SC-003).
"""
import importlib.util
import json
import os
import sys
import unittest

from tests import helpers
from roundup import delivery

_spec = importlib.util.spec_from_file_location(
    "golden_record", os.path.join(helpers.FIXTURES_DIR, "golden", "record.py"))
golden = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(golden)


class ShapeCliTest(unittest.TestCase):
    def setUp(self):
        self.env = helpers.StubEnv().__enter__()

    def tearDown(self):
        self.env.__exit__(None, None, None)

    def shape(self, mode, text):
        return self.env.run("shape", "--mode", mode, input=text)

    def test_direct_equals_shape_direct(self):
        for text in ("Please push\nthe branch.\n\n\n- then open a PR\n", "  one line  ", "a\r\nb"):
            proc = self.shape("direct", text)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, delivery.shape_direct(text))

    def test_channel_and_strict_echo_input(self):
        text = "Please push\nthe branch.\n\n- then open a PR\n"
        for mode in ("channel", "strict"):
            proc = self.shape(mode, text)
            self.assertEqual((proc.returncode, proc.stdout), (0, text))

    def test_empty_input_is_a_usage_error(self):
        # contracts/cli-delta.md: exit 2 for empty input, as `act message`.
        for mode in ("direct", "channel"):
            proc = self.shape(mode, " \n\n")
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, "")

    def test_shape_runs_no_corgi(self):
        self.shape("direct", "go on")
        self.assertEqual(self.env.invocations("corgi"), [])

    def test_unknown_mode_is_a_usage_error(self):
        proc = self.shape("typed", "go on")
        self.assertEqual(proc.returncode, 2)


class ChannelGoldenTest(unittest.TestCase):
    """act message in channel mode: same stdout, exit code, Corgi calls and sent record."""

    def check(self, name, extra_args):
        self.assertEqual(golden.run(name, extra_args), golden.load(name))

    def test_message_without_mode(self):
        for name in golden.MESSAGE_SCENARIOS:
            with self.subTest(name):
                self.check(name, ())

    def test_message_with_mode_channel(self):
        for name in golden.MESSAGE_SCENARIOS:
            with self.subTest(name):
                self.check(name, ("--mode", "channel"))


@unittest.skipUnless(sys.platform == golden.recorded_platform(),
                     "overview golden files depend on the platform they were recorded on")
class OverviewGoldenTest(unittest.TestCase):
    """overview in channel mode is byte-identical to 001, text and JSON (FR-002, FR-013)."""

    def test_overview_without_mode(self):
        for name in golden.OVERVIEW_SCENARIOS:
            with self.subTest(name):
                self.assertEqual(golden.run(name), golden.load(name))

    def test_overview_with_mode_channel(self):
        for name in golden.OVERVIEW_SCENARIOS:
            with self.subTest(name):
                self.assertEqual(golden.run(name, ("--mode", "channel")), golden.load(name))
        self.assertNotIn('"mode"', golden.load("overview_json")["overview_json.stdout"])


SUFFIX = {
    "direct": ", follow-ups: typed into panes (direct mode)",
    "strict": ", follow-ups: agent channel only (strict mode)",
}


@unittest.skipUnless(sys.platform == golden.recorded_platform(),
                     "compared with overview golden files recorded on another platform")
class OverviewModeTest(unittest.TestCase):
    """Direct and strict runs state the delivery mode once (FR-013)."""

    @classmethod
    def setUpClass(cls):
        cls.base = {name: golden.load(name)[name + ".stdout"] for name in golden.OVERVIEW_SCENARIOS}
        cls.out = {mode: {name: golden.run(name, ("--mode", mode))
                          for name in golden.OVERVIEW_SCENARIOS} for mode in SUFFIX}

    def test_text_first_line_gains_the_mode(self):
        base = self.base["overview_text"].split("\n")
        for mode, suffix in SUFFIX.items():
            with self.subTest(mode):
                got = self.out[mode]["overview_text"]["overview_text.stdout"].split("\n")
                self.assertEqual(got[0], base[0] + suffix)
                self.assertEqual(got[1:], base[1:])
                self.assertEqual(sum(l.count("(%s mode)" % mode) for l in got), 1)

    def test_json_gains_top_level_mode(self):
        base = json.loads(self.base["overview_json"])
        for mode in SUFFIX:
            with self.subTest(mode):
                got = json.loads(self.out[mode]["overview_json"]["overview_json.stdout"])
                self.assertEqual(got.pop("mode"), mode)
                self.assertEqual(got, base)

    def test_overview_runs_no_corgi_in_any_mode(self):
        for mode in SUFFIX:
            for name in golden.OVERVIEW_SCENARIOS:
                self.assertEqual(self.out[mode][name][name + ".invocations.jsonl"], "")


class EmptyOverviewModeTest(unittest.TestCase):
    """FR-013 also holds when there are no sessions; channel output stays as in 001."""

    def test_empty_overview(self):
        from roundup import render
        self.assertEqual(render.render_overview([], "text", meta={}), render.EMPTY_LINE + "\n")
        self.assertEqual(render.render_overview([], "text", meta={"mode": "channel"}),
                         render.EMPTY_LINE + "\n")
        for mode in ("direct", "strict"):
            with self.subTest(mode):
                got = render.render_overview([], "text", meta={"mode": mode})
                self.assertTrue(got.startswith(render.EMPTY_LINE + " (follow-ups: "), got)
                self.assertEqual(got.count("(%s mode)" % mode), 1)


if __name__ == "__main__":
    unittest.main()
