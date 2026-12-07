"""Follow-up delivery policy for direct mode (feature 002, research R3 and R4).

Backend-neutral and pure: it decides, the adapter fetches state and issues
commands. Guards are evaluated in a fixed order; the first failure decides the
reason, and a failed guard means the follow-up is skipped (no retry, no
fallback to the agent's channel).
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable, Dict, Optional

MODES = ("channel", "direct", "strict")
DEFAULT_MODE = "channel"

GUARDS = ("recheck", "hibernated", "exited", "agent_present", "idle", "command_prefix",
          "control_chars", "prompt_empty")
COMMAND_PREFIXES = ("/", "!", "#")
_LINE_BREAKS = re.compile(r"\r\n|\r|\n")
# Characters a terminal or TUI may act on as keys, or that the confirmation cannot show:
# controls (ESC, Ctrl-U, Tab, ...), format characters (zero-width, bidi), line and paragraph
# separators, private-use and surrogate code points.
UNSAFE_CATEGORIES = frozenset(("Cc", "Cf", "Cs", "Co", "Zl", "Zp"))
CONTROL_CHARS = "contains control or invisible characters"

NOT_IDLE = {
    "working": "agent is working",
    "starting": "agent is starting up",
    "blocked": "agent is waiting on a prompt",
}


def shape_direct(text: str) -> str:
    """The single line direct mode types (FR-007).

    Line breaks become single spaces, runs of blank lines collapse, leading list
    markers stay as written, surrounding whitespace is trimmed. Idempotent.
    """
    # Split on real line breaks only. str.splitlines() would also split on control and
    # separator characters (\x0b, \x0c, \x1c to \x1e, \x85,  ,  ) and silently
    # turn them into spaces; those must reach the control-character guard (FR-007c).
    lines = _LINE_BREAKS.split(text or "")
    return " ".join(line.strip() for line in lines if line.strip())


def command_prefix(text: str) -> bool:
    """True when the agent would read the text as a command (FR-007c)."""
    return (text or "").lstrip()[:1] in COMMAND_PREFIXES


def control_chars(text: str) -> bool:
    """True when the text holds a character that could act as a key in the pane or that
    the user cannot see at confirmation. Such text is refused, never rewritten silently."""
    return any(unicodedata.category(c) in UNSAFE_CATEGORIES for c in (text or ""))


def _ok() -> Dict[str, Any]:
    return {"ok": True, "guard": None, "reason": None}


def _fail(guard: str, reason: str) -> Dict[str, Any]:
    return {"ok": False, "guard": guard, "reason": reason}


def evaluate_pre_guards(check: Dict[str, Any], text: str,
                        idle_shell: Callable[[], Optional[bool]]) -> Dict[str, Any]:
    """Guards 1 to 6 of research R3, plus the control-character guard, for one direct
    follow-up (GuardResult).

    `check` is the adapter's re-check with the live pane state: ok, reason,
    agent_state, hibernated, exited. `idle_shell` reports whether the pane is a
    shell at its prompt (True), has a foreground program (False), or could not
    be checked (None); it is called only when guards 1 to 3 passed.
    """
    if not check.get("ok"):
        return _fail("recheck", check.get("reason") or "session changed since the snapshot")
    if check.get("hibernated"):
        return _fail("hibernated", "pane is hibernated")
    if check.get("exited"):
        return _fail("exited", "pane has exited")
    if check.get("agent_state") == "exited":
        return _fail("agent_present", "no agent in the pane (bare shell)")
    if check.get("agent_state") is None:
        # No live pane state to judge: fail before spending a Corgi call on `pane idle`.
        return _fail("idle", "agent state unknown")
    shell = idle_shell()
    if shell is None:
        return _fail("agent_present", "could not check for a bare shell")
    if shell:
        return _fail("agent_present", "no agent in the pane (bare shell)")
    state = check.get("agent_state")
    if state != "idle":
        return _fail("idle", NOT_IDLE.get(state, "agent state unknown"))
    if command_prefix(text):
        return _fail("command_prefix", "would be read as a command")
    if control_chars(text):
        return _fail("control_chars", CONTROL_CHARS)
    return _ok()


def send_time_guard(check: Dict[str, Any]) -> Dict[str, Any]:
    """The last check before typing: a fresh re-check (same shape as for
    evaluate_pre_guards) still matches the snapshot, and the agent is still idle in a
    live, awake pane. Narrows the gap between the earlier guards and the send."""
    if not check.get("ok"):
        return _fail("recheck", "changed while checking: %s"
                     % (check.get("reason") or "session changed since the snapshot"))
    if check.get("hibernated") or check.get("exited") or check.get("agent_state") != "idle":
        return _fail("recheck", "changed while checking: agent no longer idle")
    return _ok()


def prompt_guard(prompt_state: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Guard 7: the agent's prompt is empty. None means the screen could not be read."""
    state = (prompt_state or {}).get("state")
    if state == "empty":
        return _ok()
    if state == "draft":
        return _fail("prompt_empty", "draft in the prompt")
    return _fail("prompt_empty", "prompt could not be checked")
