#!/usr/bin/env python3
"""Channel-mode golden baseline of feature 001 (feature 002, task T000).

Recorded with the unchanged 001 code before any delivery-mode change. The tests
of feature 002 (tests/test_cli_modes.py) import run() from this file and compare
its output byte for byte with the files in channel-001/, with and without
`--mode channel`, so default runs keep behaving exactly as in 001 (SC-003).

Regenerate (only when 001 behavior changes on purpose):

    python3 tests/fixtures/golden/record.py

Every scenario runs `roundup` under the offline StubEnv. Temporary paths are
replaced by @TMP@. The overview scenarios depend on the platform (copy-back
exists only on macOS); channel-001/PLATFORM names the platform they were
recorded on.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
GOLDEN_DIR = os.path.join(HERE, "channel-001")
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from tests import helpers  # noqa: E402

CLAUDE_101 = "claude:00000000-0000-4000-8000-000000000101"
HEADLESS_201 = "claude:00000000-0000-4000-8000-000000000201"
TEXT = "Please push the branch\nand open a PR.\n"

MESSAGE_SCENARIOS = ("delivered", "typed_fallback", "no_channel", "corgi_error", "headless")
OVERVIEW_SCENARIOS = ("overview_text", "overview_json")
SCENARIOS = MESSAGE_SCENARIOS + OVERVIEW_SCENARIOS


def _normalize(text, env):
    for base in sorted({env.tmp, os.path.realpath(env.tmp)}, key=len, reverse=True):
        text = text.replace(base, "@TMP@")
    return text


def _read(path):
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _message_env():
    """The 001 MessageTest world: pane 101 with a writable Claude account directory."""
    env = helpers.StubEnv("corgi", caller_pane=108).__enter__()
    acct = env.path("acct-claude")
    os.makedirs(os.path.join(acct, "sessions"))
    transcript = env.path("transcript-101.jsonl")
    with open(transcript, "wb") as fh:
        fh.write(b"x" * 119 + b"\n")
    doc = env.load_fixture_json("list.json")
    pane = next(p for p in doc["result"]["panes"] if p["id"] == 101)
    pane["account"] = acct
    pane["agent"]["transcript"] = transcript
    env.write_fixture("list.json", doc)
    out = env.run("gather")
    if out.returncode != 0:
        raise RuntimeError("gather failed: %s" % out.stderr)
    digest = env.path("digest.json")
    with open(digest, "w", encoding="utf-8") as fh:
        fh.write(out.stdout)
    env.clear_log()
    return env, acct, digest


def _peer_file(acct):
    helpers.write_json(os.path.join(acct, "sessions", "peer-1.json"),
                       {"sessionId": "00000000-0000-4000-8000-000000000101",
                        "peerProtocol": 1, "pid": os.getpid()})


def _run_message(name, extra_args):
    env, acct, digest = _message_env()
    try:
        key = CLAUDE_101
        if name == "delivered":
            _peer_file(acct)
        elif name == "typed_fallback":
            _peer_file(acct)
            env.write_fixture("message-reply.json",
                              {"ok": True, "result": {"delivery": "typed", "queued": False}})
        elif name == "no_channel":
            pass
        elif name == "corgi_error":
            _peer_file(acct)
            env.write_fixture("message-reply.json.exit", "1")
            env.write_fixture("message-reply.json.stderr", '{"ok":false,"err":"AgentBusy"}\n')
        elif name == "headless":
            key = HEADLESS_201
        proc = env.run("act", "message", "--digest", digest, "--key", key, *extra_args,
                       input=TEXT)
        return {
            name + ".stdout": _normalize(proc.stdout, env),
            name + ".exit": "%d\n" % proc.returncode,
            name + ".invocations.jsonl": _normalize(_read(env.log), env),
            name + ".sent.jsonl": _normalize(_read(env.path("sent.jsonl")), env),
        }
    finally:
        env.__exit__(None, None, None)


def _run_overview(name, extra_args):
    env = helpers.StubEnv("world", caller_pane=900).__enter__()
    try:
        env.build_world_repos()
        out = env.run("gather")
        if out.returncode != 0:
            raise RuntimeError("gather failed: %s" % out.stderr)
        digest = env.path("digest.json")
        with open(digest, "w", encoding="utf-8") as fh:
            fh.write(out.stdout)
        env.clear_log()
        fmt = "json" if name == "overview_json" else "text"
        proc = env.run("overview", "--digest", digest, "--judgments",
                       os.path.join(env.fixtures, "judgments.json"), "--format", fmt,
                       *extra_args)
        return {
            name + ".stdout": _normalize(proc.stdout, env),
            name + ".exit": "%d\n" % proc.returncode,
            name + ".invocations.jsonl": _normalize(_read(env.log), env),
        }
    finally:
        env.__exit__(None, None, None)


def run(name, extra_args=()):
    """{file name: content} for one scenario, with optional extra roundup arguments."""
    if name in MESSAGE_SCENARIOS:
        return _run_message(name, list(extra_args))
    if name in OVERVIEW_SCENARIOS:
        return _run_overview(name, list(extra_args))
    raise KeyError(name)


def load(name):
    """The recorded golden files of one scenario."""
    files = {}
    prefix = name + "."
    for fname in sorted(os.listdir(GOLDEN_DIR)):
        if fname.startswith(prefix):
            with open(os.path.join(GOLDEN_DIR, fname), encoding="utf-8") as fh:
                files[fname] = fh.read()
    return files


def recorded_platform():
    with open(os.path.join(GOLDEN_DIR, "PLATFORM"), encoding="utf-8") as fh:
        return fh.read().strip()


def main():
    os.makedirs(GOLDEN_DIR, exist_ok=True)
    for name in SCENARIOS:
        for fname, content in run(name).items():
            with open(os.path.join(GOLDEN_DIR, fname), "w", encoding="utf-8") as fh:
                fh.write(content)
        print("recorded %s" % name)
    with open(os.path.join(GOLDEN_DIR, "PLATFORM"), "w", encoding="utf-8") as fh:
        fh.write(sys.platform + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
