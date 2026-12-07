# Code Review: Follow-up Delivery Modes (direct and strict)

**Spec:** specs/002-direct-follow-ups/spec.md (amends FR-026 of specs/001-session-triage)
**Date:** 2026-11-23
**Reviewer:** Claude (speckit-spex-gates-review-code + spex-deep-review)
**Scope:** `git diff main` plus untracked files (adapters/corgi.py, cli.py, render.py, delivery.py, prompt.py, SKILL.md, README.md, tests/stubs/corgi, new tests and fixtures)

## Compliance Summary

**Overall Score: 97% at stage 1, 100% after the fix loop**

| Area | Stage 1 | After fixes |
|------|---------|-------------|
| Functional requirements (24 live items) | 23/24 | 24/24 |
| Edge cases (10) | 10/10 | 10/10 |
| Offline success criteria (SC-001 to SC-003) | 3/3 | 3/3 |
| Live success criteria (SC-004, SC-005) | not checkable offline | not checkable offline |

Stage-1 deviation: **FR-012**. Strict mode reported refusals other than exactly `ChannelUnavailable`/`MessageUnavailable` as `failed`. The spec's assumed contract counts any non-typed failure reply as "no channel". Fixed in round 1.

Gap found by deep review (Codex): **FR-013**. The empty text overview did not state a non-default mode. Fixed in round 1. Counted against stage 1, the score would have been 35/37 (95%), still at the deep-review threshold.

## Compliance Matrix (abridged)

| Item | Implementation | Status |
|------|----------------|--------|
| FR-001 modes, both given stops before gathering | SKILL.md §2, cli `--mode` | Compliant |
| FR-002 channel unchanged | `_message_channel`, `outcome()` omits `mode`/`guard` for channel; golden files in tests/fixtures/golden/channel-001 | Compliant |
| FR-003 only follow-ups affected | `--mode` only on `act message`, `overview` (mode line), `shape` | Compliant |
| FR-004 typed, never via channel | `_message_direct` → `_type_text` (`pane send --stdin --enter`) | Compliant |
| FR-005 guards (exists, awake, process alive, agent present, idle, unchanged, empty prompt; fail when unsure) | `recheck`, `delivery.evaluate_pre_guards`, `_idle_shell`, `send_time_guard`, `prompt.classify` + `prompt_guard` | Compliant |
| FR-006 skip naming the guard, no fallback, no retry | outcome `guard` field; no channel call in the direct path | Compliant |
| FR-007 single line before confirmation | `delivery.shape_direct`, `roundup shape`, SKILL.md step 1 | Compliant |
| FR-007a off-list follow-ups use the same checks | cli `typed` branch applies to every key; SKILL.md | Compliant |
| FR-007b no relay header | cli: `text if typed else relay_text(text)` | Compliant |
| FR-007c `/ ! #` skipped, suggest edit, no silent rewrite | `command_prefix`; SKILL.md | Compliant |
| FR-007d post-send check → failed "typed but not submitted" | `_submitted` | Compliant |
| FR-008 headless keeps own channel | `_message_headless_direct` | Compliant |
| FR-009/009a notice, Codex caveat channel-only | SKILL.md §8b | Compliant |
| FR-010 strict never types | `_message_strict` (`--no-type`, support re-checked per send) | Compliant |
| FR-011 no channel → skipped | `_strict_no_channel` | Compliant (after fix) |
| FR-012 check before gathering, contract | `roundup mode-check`, SKILL.md §2, `supports_no_type` | Compliant (after fix) |
| FR-012a early stops end with report | SKILL.md §2 | Compliant |
| FR-013 mode stated once | render.py `MODE_SUFFIX`, JSON `mode` | Compliant (after fix) |
| FR-014/014a/014b | outcome `delivery`; `record_sent` with the unheaded text; `answers.find_answer`; SKILL.md | Compliant |
| FR-015/016 adapter-only typing, current Corgi commands only | test_architecture; `_type_text` private; strict-only `--no-type` | Compliant |

### Extra behavior (not in spec, judged helpful)

- `roundup shape` and `roundup mode-check` subcommands (in contracts/cli-delta.md).
- Direct mode refuses control and invisible characters (added by this review; strengthens FR-005/FR-007c). **Spec evolution candidate**: add it to FR-007c.
- A second re-check right before typing (added by this review; narrows FR-005 "at send time").

## Code Review Guide

Reviewers should look at these first:

1. `roundup/lib/roundup/adapters/corgi.py` `_message_direct`. This is the only path that types. Order of checks: re-check, guards 1 to 6 plus control characters, a second re-check, a prompt read as the last check, `pane send`, then the post-send check.
2. `roundup/lib/roundup/delivery.py`. Pure guard policy: `GUARDS`, `control_chars`, `send_time_guard`.
3. `roundup/lib/roundup/prompt.py`. Screen classifiers. Only `empty` allows typing; `unknown` never does.
4. `_message_strict`. No `pane send`; `--no-type` support is checked per send; a typed delivery reports as `failed`.
5. `roundup/skills/roundup/SKILL.md` §2 and §8b. Mode parsing, the full-authority notice, skip handling.

## Deep Review Report

**Gate: PASS** (fix round 1 plus a short follow-up pass on two re-review Minor findings)

### Review agents

| Agent | Found | Fixed | Remaining | Status |
|-------|-------|-------|-----------|--------|
| Correctness | 8 | 6 | 2 | completed |
| Architecture & Idioms | 9 | 3 | 6 | completed |
| Security | 5 | 4 | 1 (Notable) | completed |
| Production Readiness | 8 | 4 | 4 | completed |
| Test Quality | 9 | 3 | 6 | completed |
| Goal Alignment | 0 | 0 | 0 | skipped (no PR) |
| CodeRabbit (external) | 1 | 1 (mitigated) | residual → Notable | completed (tracked files only) |
| Copilot (external) | 0 | 0 | 0 | skipped (disabled in config) |
| Codex (external) | 2 | 2 | 0 | completed |
| Re-review (round 1) | 3 | 2 | 1 (Notable) | completed |
| Test Suite (regression) | 0 | 0 | 0 | passed (335 → 358 → 359 tests) |

Raw total is 45 findings; 37 after deduplication (1 Critical, 7 Important, 21 Minor, 8 Notable). MVP: Architecture & Idioms, Test Quality (9 findings each).

### Key fixes applied

1. **Critical: control and invisible characters in direct mode.** ESC, Ctrl-U, Tab, zero-width and BOM characters went past `shape_direct` and the `/ ! #` check. Example: `"hello\x15/clear"` typed a slash command. The new `control_chars` guard skips these with "contains control or invisible characters" and never rewrites the text. (security, correctness, test-quality)
2. **Stale pre-send screen counted as submitted.** `_submitted` now ignores reads equal to the pre-send screen, polls to the deadline, and reports "not verified" when it cannot tell. (Codex)
3. **TOCTOU between guards and typing.** A second re-check now runs right before typing, and the prompt read is the last check. Both windows are one Corgi call wide. (CodeRabbit, security, production, correctness)
4. **Claude `unknown` after send was reported as "typed but not submitted".** It is now "typed; submission not verified", the same as Codex. (correctness, production, architecture)
5. **Strict refusal mapping now follows FR-012.** A typed delivery still fails, and checks first. A timeout fails. (correctness, test-quality, production)
6. **`pane send` timeout** now says the text may have reached the pane, and the skill tells the user to check it. (production)
7. **FR-013** mode line on the empty overview. (Codex, correctness)
8. **Hardening:** `_idle_shell` now fails closed on unknown reply entries. `_message_strict` re-checks `--no-type` support per send, matching the whole option. The test wait env var is clamped. The typing primitive is now private.
9. **Tests:** fake-clock `_submitted` loop tests, send-time re-check, control characters end to end, strict refusal shapes, empty-overview mode, new `claude-after-submitted` fixture.

### Needs judgment (not fixed)

- **Residual check-to-type race** (CodeRabbit major, now Notable). It can only be closed by a Corgi "send only if state and prompt still match" primitive. Changing Corgi is out of scope (spec Assumptions). Decide whether to request it upstream (an addition to tals/corgi#199) and whether the narrowed window is acceptable. *Architecture/product judgment.*
- **Control-character set breadth** (Notable). `Cf` also refuses emoji ZWJ sequences and soft hyphens, and tabs are refused rather than turned into spaces. This fails safe. *Product judgment.*
- **Provider-specific prefixes** (`@`, Codex `$`) beyond FR-007c's `/ ! #` (Notable). *Product judgment.*
- **CLI reshaping text the skill did not shape** (architecture F7, Minor). Should the CLI refuse unshaped text instead? *Product judgment.*
- **Spec/research sync:** FR-007c could name the control-character refusal. research.md R5 contradicts itself on strict errors; the code follows the spec.

### Remaining Minor findings

All of these are mechanical:

- Claude input box not anchored to the screen bottom (prompt.py).
- `record_sent` OSError turns a `done` into exit 1 (cli.py; touches the channel path).
- Corgi errors are dropped in the screen and shell guards, and a mid-guard runtime outage gives a skip instead of exit 3.
- Strict/channel duplication.
- `MODES` is defined twice, and an unknown mode falls back to channel.
- `shape` help text.
- `GUARDS` is not tied to the emitted names.
- Golden scenarios for the refused-state paths.
- Tests for "runtime unreachable mid-run".
- Popup-after-send fixture.
- Static tests for SKILL.md safety notices.

Details: specs/002-direct-follow-ups/review-findings.md. Notable observations were captured to brainstorm/idea-inbox.md.

### Post-fix spec coverage

24/24 functional requirements verified after the fix loop. No requirement was dropped.

### Final test run

`make test`: **359 tests, OK** (225.9 s, offline stub Corgi).
