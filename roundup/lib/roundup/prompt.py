"""Reading an agent's prompt from its pane screen (feature 002, research R2).

Pure functions: plain screen text in, prompt state out. No subprocess, no Corgi.
The screen carries no styles, so the classification is conservative: only a
prompt recognized as empty is `empty`; text after the marker is a `draft`; any
layout the rules below do not recognize is `unknown`. Direct mode types only
into an `empty` prompt.

Claude Code: the input box sits between two horizontal rules (the top rule may
carry the session title); its first line starts with `❯` (or `>` in older
versions, inside `│` borders). Empty when nothing follows the marker or only a
`Try "…"` placeholder. A grey prompt suggestion looks exactly like a draft in
plain text and is therefore a draft.

Codex: the composer is the last line starting with `› `. Empty when the footer
within the next three lines shows `? for shortcuts` (Codex shows it only while
the composer is empty), whatever grey placeholder follows the marker.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

EMPTY = "empty"
DRAFT = "draft"
UNKNOWN = "unknown"

NBSP = " "
RULE_CHAR = "─"
MIN_RULE = 10
BOX_CORNERS = "╭╮╰╯"
BOX_SIDES = "│┃"
CLAUDE_MARKERS = ("❯", ">")
CLAUDE_PLACEHOLDER = re.compile(r'^Try ["“].*["”]$')

CODEX_MARKER = "›"
CODEX_FOOTER = "? for shortcuts"
CODEX_FOOTER_LINES = 3
# Grey placeholders Codex shows in an empty composer. Without the footer they
# could still be a draft that happens to read the same, so they mean `unknown`.
CODEX_PLACEHOLDERS = frozenset((
    "Ask Codex to do anything",
    "Explain this codebase",
    "Summarize recent commits",
    "Implement {feature}",
    "Find and fix a bug in @filename",
    "Write tests for @filename",
    "Improve documentation in @filename",
    "Run /review on my current changes",
    "Use /skills to list available skills",
))
NUMBERED_OPTION = re.compile(r"^\d+\.\s")
PASTE_PLACEHOLDER = re.compile(r"\[Pasted (Content|text)\b[^\]]*\]")
TYPED_PREFIX = 40


def _result(state: str, line: Optional[str] = None) -> Dict[str, Any]:
    return {"state": state, "line": line}


def _lines(screen_text: Optional[str]) -> List[str]:
    return [l.rstrip() for l in (screen_text or "").split("\n")]


def _clean(text: str) -> str:
    return text.replace(NBSP, " ").strip()


# ---------------------------------------------------------------------------
# Claude Code


def _is_rule(line: str) -> bool:
    core = line.strip().strip(BOX_CORNERS)
    return core.startswith(RULE_CHAR) and core.count(RULE_CHAR) >= MIN_RULE


def _unbordered(line: str) -> str:
    """A box line without its `│` side borders."""
    if line[:1] in BOX_SIDES:
        line = line[1:]
    if line[-1:] in BOX_SIDES:
        line = line[:-1]
    return line.rstrip()


def _claude_marker_at(line: str) -> int:
    """Position of the prompt marker when this box line is an input line, else -1.

    The marker sits at the start of the line (at most one space in, after an old
    border); continuation lines of a wrapped input are indented further.
    """
    indent = len(line) - len(line.lstrip(" "))
    if indent > 1 or len(line) <= indent:
        return -1
    pos = indent
    if line[pos] not in CLAUDE_MARKERS:
        return -1
    if len(line) > pos + 1 and line[pos + 1] not in (" ", NBSP):
        return -1
    return pos


def _claude_box(lines: List[str]) -> Optional[List[str]]:
    """The input box lines (borders removed) between the last two rules, or None."""
    rules = [i for i, l in enumerate(lines) if _is_rule(l)]
    if len(rules) < 2:
        return None
    top, bottom = rules[-2], rules[-1]
    if bottom - top < 2:
        return None
    return [_unbordered(l) for l in lines[top + 1:bottom]]


def _classify_claude(lines: List[str]) -> Dict[str, Any]:
    box = _claude_box(lines)
    if not box:
        return _result(UNKNOWN)
    markers = [i for i, l in enumerate(box) if _claude_marker_at(l) >= 0]
    if markers != [0]:
        return _result(UNKNOWN)
    first = box[0]
    rest = _clean(first[_claude_marker_at(first) + 1:])
    more = " ".join(_clean(l) for l in box[1:] if _clean(l))
    line = first.strip()
    if not rest and not more:
        return _result(EMPTY, line)
    if not more and CLAUDE_PLACEHOLDER.match(rest):
        return _result(EMPTY, line)
    return _result(DRAFT, line)


# ---------------------------------------------------------------------------
# Codex


def _is_codex_marker(line: str) -> bool:
    return line.startswith(CODEX_MARKER) and (len(line) == 1 or line[1] in (" ", NBSP))


def _codex_composer(lines: List[str]) -> Optional[int]:
    marks = [i for i, l in enumerate(lines) if _is_codex_marker(l)]
    return marks[-1] if marks else None


def _classify_codex(lines: List[str]) -> Dict[str, Any]:
    k = _codex_composer(lines)
    if k is None:
        return _result(UNKNOWN)
    line = lines[k]
    # Another marker right above the last one: a list or popup, not the composer.
    if any(_is_codex_marker(l) for l in lines[max(0, k - CODEX_FOOTER_LINES):k]):
        return _result(UNKNOWN, line)
    below = lines[k + 1:k + 1 + CODEX_FOOTER_LINES]
    if any(CODEX_FOOTER in l for l in below):
        return _result(EMPTY, line)
    rest = _clean(line[1:])
    if not rest or NUMBERED_OPTION.match(rest) or rest in CODEX_PLACEHOLDERS:
        return _result(UNKNOWN, line)
    return _result(DRAFT, line)


def _codex_composer_text(lines: List[str]) -> Optional[str]:
    """The composer text: the last marker line plus its indented continuation lines."""
    k = _codex_composer(lines)
    if k is None:
        return None
    parts = [lines[k][1:]]
    for l in lines[k + 1:]:
        if not l.startswith("  ") or not l.strip():
            break
        parts.append(l)
    return " ".join(_clean(p) for p in parts)


# ---------------------------------------------------------------------------
# Interface


def classify(provider: str, screen_text: Optional[str]) -> Dict[str, Any]:
    """{"state": "empty"|"draft"|"unknown", "line": the marker line or None}."""
    lines = _lines(screen_text)
    if provider == "claude":
        return _classify_claude(lines)
    if provider == "codex":
        return _classify_codex(lines)
    return _result(UNKNOWN)


def _squeeze(text: str) -> str:
    return "".join(text.split())


def contains_typed(provider: str, screen_text: Optional[str], text: str) -> Optional[bool]:
    """Whether the prompt still holds the typed text (post-send check, FR-007d).

    True when the prompt (wrapped lines joined) holds the first 40 characters of
    `text` or a paste placeholder; for Claude Code, whenever the prompt holds a
    draft. Unknown providers count as not submitted. None when the prompt cannot
    be found on the screen (submission cannot be verified).
    """
    if provider == "claude":
        state = classify("claude", screen_text)["state"]
        return None if state == UNKNOWN else state == DRAFT
    if provider != "codex":
        return True
    composer = _codex_composer_text(_lines(screen_text))
    if composer is None:
        return None
    if PASTE_PLACEHOLDER.search(composer):
        return True
    needle = _squeeze((text or "").strip()[:TYPED_PREFIX])
    return bool(needle) and needle in _squeeze(composer)
