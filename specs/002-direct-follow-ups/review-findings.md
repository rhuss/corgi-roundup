# Deep Review Findings

**Date:** 2026-11-23
**Branch:** 002-direct-follow-ups
**Rounds:** 1 (plus a follow-up pass on two Minor findings from the re-review)
**Gate Outcome:** PASS
**Invocation:** quality-gate (ship pipeline)

## Summary

| Severity | Found | Fixed | Remaining |
|----------|-------|-------|-----------|
| Critical | 1 | 1 | 0 |
| Important | 7 | 6 | 0 (1 mitigated, residual moved to Notable, see FINDING-3) |
| Minor | 21 | 9 | 12 |
| Notable | 8 | - | 8 |
| **Total** | **37** | **16** | **20** |

Counts are after deduplication. Most of the overlap was on control characters (3 sources), the TOCTOU gap (5 sources), Claude `unknown` after a send (3 sources), and strict refusal mapping (3 sources).

**Agents completed:** 5/5 internal (Goal Alignment skipped: no PR), plus CodeRabbit and Codex. Copilot is disabled in config.
**Agents failed:** none. CodeRabbit reviewed only tracked files, because untracked new modules are not part of `--type uncommitted`. The internal agents covered `delivery.py` and `prompt.py`.

## Findings

### FINDING-1
- **Severity:** Critical
- **Confidence:** 80
- **File:** roundup/lib/roundup/delivery.py (`shape_direct`, `command_prefix`), adapters/corgi.py (`_type_text`)
- **Category:** security
- **Source:** security-agent (also reported by: correctness-agent, test-quality-agent)
- **Round found:** 1
- **Resolution:** fixed (round 1)

**What is wrong:** Direct-mode text was never checked for control or invisible characters. `shape_direct` removes only line separators. ESC, Ctrl-U, Ctrl-C, Tab, DEL, zero-width spaces and BOMs reached `corgi pane send --stdin --enter` unchanged. `command_prefix` only looks at the first character after `lstrip()`, so `"hello\x15/clear"`, `"\x1b/clear"` and `"​/clear"` all passed the FR-007c guard.

**Why this matters:** Typed text carries the user's full authority. Ctrl-U clears the line and turns what follows into a slash or shell command. Shift-Tab (`\x1b[Z`) cycles Claude Code's permission mode. `\x1b[201~` ends a bracketed paste early. None of these characters show in the confirmation dialog. Drafts are written by an LLM that reads untrusted transcripts.

**How it was resolved:** A new guard `control_chars` (delivery.py) refuses text that holds any character of Unicode category Cc, Cf, Cs, Co, Zl or Zp. It runs after `command_prefix` and before the prompt read, and skips with "contains control or invisible characters". Nothing is rewritten silently (FR-007c). SKILL.md offers editing on this skip, and README.md mentions it. Tests cover the guard at unit level and end to end, asserting zero `pane send` calls.

### FINDING-2
- **Severity:** Important
- **Confidence:** 80
- **File:** roundup/lib/roundup/adapters/corgi.py (`_submitted`)
- **Category:** external
- **Source:** codex (P2)
- **Round found:** 1
- **Resolution:** fixed (round 1)

**What is wrong:** The post-send check counted the first read as "submitted" as soon as the prompt looked empty. If the terminal had not redrawn within 300 ms, that read still showed the pre-send empty prompt. A send whose Enter was swallowed was then reported `done`.

**Why this matters:** The outcome would be false (FR-007d), and the sent record would point the answer check at a turn that never happened.

**How it was resolved:** `_submitted` now gets the pre-send screen. A read equal to it proves nothing, and the poll goes on until the deadline. The function returns True only for an empty prompt on a changed screen, and False when the last recognizable read showed the text held. Otherwise it returns None ("typed; submission not verified"). A new fixture `claude-after-submitted.txt` and the setUp after-screens model a real redraw. `SubmittedLoopTest` checks the loop with a fake clock.

### FINDING-3
- **Severity:** Important (residual reclassified as Notable)
- **Confidence:** 80
- **File:** roundup/lib/roundup/adapters/corgi.py (`_message_direct`)
- **Category:** security / production-readiness
- **Source:** security-agent (also reported by: coderabbit [major], production-agent, correctness-agent, re-review)
- **Round found:** 1
- **Resolution:** mitigated (round 1 plus follow-up). The residual needs an upstream decision.

**What is wrong:** The agent state was checked once (`corgi list`) and then up to three more Corgi calls ran, each with a 15 s timeout, before `pane send`. If the agent started a turn, exited to its shell, or the user typed a draft in that window, the text was still typed.

**Why this matters:** FR-005 requires idle and an empty prompt "at send time". Scenario 4 of User Story 1 requires that nothing is ever typed into a shell.

**How it was resolved:** `_message_direct` now runs, in order: re-check, the bare-shell check, a second re-check (`delivery.send_time_guard`), the prompt screen read as the last check, then `pane send`. Both the agent-state window and the prompt window are one Corgi call wide. Corgi itself cannot close the race completely, because its `pane send` has no "send only if the prompt and state still match" option (CodeRabbit checked Corgi's source). Changing Corgi is out of scope (spec Assumptions). **Needs judgment:** request a conditional send in Corgi (an addition to tals/corgi#199, or a new issue), and decide whether the residual window is acceptable for `direct`.

### FINDING-4
- **Severity:** Important
- **Confidence:** 75
- **File:** roundup/lib/roundup/prompt.py (`contains_typed`)
- **Category:** correctness
- **Source:** correctness-agent (also reported by: production-agent, architecture-agent)
- **Round found:** 1
- **Resolution:** fixed (round 1)

**What is wrong:** For Claude Code, an `unknown` screen after a send counted as "text still in the prompt". Examples are a dialog over the box, a fallback history tail, or an unfamiliar layout. The outcome was then `failed` "typed but not submitted".

**Why this matters:** A probably-submitted follow-up was reported as failed, with a false claim about the prompt. The sent record was skipped, which breaks FR-014a, and the user might type it again by hand.

**How it was resolved:** `contains_typed("claude", ...)` returns None for `unknown` and True only for `draft`, so the outcome is "typed; submission not verified", the same as Codex. The test tables were updated, and an end-to-end test was added.

### FINDING-5
- **Severity:** Important
- **Confidence:** 80
- **File:** roundup/lib/roundup/adapters/corgi.py (`_message_strict`)
- **Category:** correctness
- **Source:** correctness-agent (also reported by: test-quality-agent, production-agent)
- **Round found:** 1
- **Resolution:** fixed (round 1)

**What is wrong:** Strict mode treated only an exact `ChannelUnavailable` or `MessageUnavailable` error as "no channel" and reported every other refusal as `failed`. That contradicts FR-012's assumed contract ("any failure reply that is not a typed delivery counts as 'no channel'"). An `ok:false` reply with exit 0 gave "unexpected delivery None".

**Why this matters:** The FR-011/FR-012 outcome mapping was wrong, and the tests pinned the deviation.

**How it was resolved:** Any non-zero exit except a timeout now gives `skipped` "agent channel not available", with "(corgi: <err>)" when Corgi names something other than a channel refusal. An `ok:false` or `err` reply with exit 0 is skipped too. A typed delivery is still checked first and stays `failed` "Corgi typed despite --no-type" (follow-up pass). A timeout stays `failed`. The tests were rewritten. Note for the spec: research.md R5 had two contradictory sentences on this. The code now follows the spec.

### FINDING-6
- **Severity:** Important
- **Confidence:** 82
- **File:** roundup/lib/roundup/adapters/corgi.py (`_type_text`)
- **Category:** production-readiness
- **Source:** production-agent
- **Round found:** 1
- **Resolution:** fixed (round 1)

**What is wrong:** A `pane send` that timed out was reported as plain `failed` "corgi pane timed out after 15s". The text may already have been typed, or typed and submitted.

**Why this matters:** The user was not told to check the pane, so they could send again.

**How it was resolved:** On a timeout the reason ends with "; the text may have reached the pane, check it", and SKILL.md tells the user to check the pane before sending anything again. No retry and no fallback, as the spec requires. Tested in `TypeTextTest`.

### FINDING-7
- **Severity:** Important
- **Confidence:** 80
- **File:** tests/test_actions_direct.py
- **Category:** test-quality
- **Source:** test-quality-agent
- **Round found:** 1
- **Resolution:** fixed (round 1)

**What is wrong:** No test covered the post-send loop going from held to cleared, or its deadline boundary.

**How it was resolved:** `SubmittedLoopTest` (fake clock) covers: held, held, then cleared; held until the deadline (exactly 5 reads in 1.5 s); unchanged then cleared; unchanged until the deadline; held then unreadable; unrecognized; wait=0 (one read); and the clamped test wait. The Codex happy path now asserts the typed stdin and the reason.

### FINDING-8
- **Severity:** Important (FR-013 gap)
- **Confidence:** 80
- **File:** roundup/lib/roundup/render.py
- **Category:** external
- **Source:** codex (P3) (also reported by: correctness-agent)
- **Round found:** 1
- **Resolution:** fixed (round 1)

**What is wrong:** With zero sessions, the text overview returned before the mode line, so direct and strict runs did not state their mode.

**How it was resolved:** The empty line gains "(follow-ups: ... (direct mode))" for a non-channel mode. Channel output is unchanged. Tested in `EmptyOverviewModeTest`.

### Minor fixes applied

- `_idle_shell` returned "not a shell" for an unrecognized `pane idle` entry, so the check failed open. It now returns None, which counts as "could not check for a bare shell" (security F3, production F4).
- `_message_strict` now checks `supports_no_type()` itself before every send, so FR-010 does not rest only on the skill running `mode-check`. Detection matches `--no-type` as a whole option (security F4, correctness F6).
- `ROUNDUP_TEST_POST_SEND_WAIT` is clamped to 0 to 5 s and handles NaN, so it cannot hang a run (production F5).
- `type_text`, `pane_screen` and `idle_shell` are now private (`_type_text` and so on). The typing primitive is documented as callable only from `_message_direct` (architecture F1).
- `STRICT_UNSUPPORTED` is defined once, in the adapter (architecture F3, partial).
- In strict mode a typed delivery takes precedence over an error reply (re-review F2).
- The prompt read is now the last check before typing (re-review F1).
- The SKILL usage block mentions the jump option again (architecture F8).

### Remaining Minor findings (not fixed)

| # | Source | File | Finding | Kind |
|---|--------|------|---------|------|
| M1 | correctness F7 | prompt.py `_claude_box` | The Claude input box is not anchored to the screen bottom. A stale box above a shell prompt could read as `empty`. Earlier guards (Corgi state, `pane idle`, two re-checks) cover this case. | mechanical (heuristic: limit the lines allowed after the bottom rule) |
| M2 | correctness F5 | cli.py `cmd_act_message` | If `record_sent` raises after a `done` delivery, the command exits 1 and the follow-up is reported as failed. | mechanical, but it touches the channel path (FR-002) |
| M3 | production F2 | corgi.py `_pane_screen`, `_idle_shell` | Corgi's error is dropped. "prompt could not be checked" mixes a runtime failure with an unknown layout, and a runtime outage after the first re-check gives a skip, not exit 3. | mechanical |
| M4 | architecture F2 | corgi.py | `_message_strict` duplicates most of `_message_channel`. | mechanical refactor |
| M5 | architecture F3 | cli.py, delivery.py | `MODES` is defined in two places, and `corgi.message` treats an unknown mode as channel. | mechanical |
| M6 | architecture F5 | cli.py `cmd_shape` | Help text says "exact text delivered", but channel and strict add the relay header. | mechanical (docs) |
| M7 | architecture F6 | delivery.py | The `GUARDS` tuple is not tied to the guard names emitted. | mechanical |
| M8 | architecture F7 | cli.py | `act message` reshapes direct text without a signal when the skill skipped shaping. | judgment (refuse unshaped text instead?) |
| M9 | test-quality F4 | tests/fixtures/golden | Channel golden scenarios lack the refused-state and recheck-mismatch paths. | mechanical |
| M10 | test-quality F5 | tests | No direct or strict test for "Corgi unreachable mid-run". | mechanical |
| M11 | test-quality F6 | tests | No popup-after-send fixture. | mechanical |
| M12 | test-quality F7 | tests/test_packaging.py | SKILL.md safety notices (FR-001, FR-009, FR-009a, FR-012a) are not under static tests. | mechanical |

## Notable Observations

### NOTABLE-1
- **File:** roundup/lib/roundup/adapters/corgi.py (`_message_direct`)
- **Category:** security
- **Source:** coderabbit, security-agent, production-agent
- **Description:** A check-to-type race of about one Corgi call remains, because Corgi has no conditional send.
- **Rationale:** Only an atomic "send if state and prompt match" primitive in Corgi closes it.

### NOTABLE-2
- **File:** roundup/lib/roundup/delivery.py
- **Category:** correctness
- **Source:** re-review
- **Description:** `Cf` in the unsafe set also refuses emoji ZWJ sequences, soft hyphens and word joiners, and `Co` refuses private-use glyphs. Tabs are refused rather than turned into spaces.
- **Rationale:** This fails safe. A product decision could allow ZWJ between emoji and turn tabs into spaces during shaping, where the user sees the result.

### NOTABLE-3
- **File:** roundup/lib/roundup/delivery.py
- **Category:** security
- **Source:** security-agent
- **Description:** Command prefixes are one fixed set (`/ ! #`) for all providers. `@` (file mention) and Codex `$` (skill mention) also have meaning to the agents.
- **Rationale:** The set drifts with the agents' input syntax. Provider-specific sets may be needed.

### NOTABLE-4
- **File:** roundup/lib/roundup/adapters/corgi.py (`_pane_screen`)
- **Category:** architecture
- **Source:** architecture-agent
- **Description:** Screen reads use raw `corgi rpc` with a hard-coded protocol 5, and the direct-mode sequencing lives in the adapter rather than in `delivery.py`.

### NOTABLE-5
- **File:** roundup/lib/roundup/adapters/corgi.py
- **Category:** production-readiness
- **Source:** production-agent
- **Description:** A direct follow-up costs about 6 Corgi calls, and more on a Corgi without the `rpc` screen op. A failed `rpc` is not remembered between reads.

### NOTABLE-6
- **File:** tests/test_cli_modes.py
- **Category:** test-quality
- **Source:** test-quality-agent
- **Description:** The overview golden and mode-line tests run only on darwin (the recording platform).

### NOTABLE-7
- **File:** roundup/lib/roundup/prompt.py
- **Category:** correctness
- **Source:** spec Assumptions / README
- **Description:** Claude Code prompt suggestions cannot be told apart from drafts in plain screen text, so direct mode skips them as "draft in the prompt". This is documented in the README.

### NOTABLE-8
- **File:** specs/002-direct-follow-ups/research.md (R5)
- **Category:** architecture
- **Source:** lead review
- **Description:** R5 states both "any non-zero reply counts as no channel" and "any other Corgi error becomes failed". The code now follows spec FR-012. The research note should be reconciled when tals/corgi#199 lands.

## Goal Alignment

Skipped: no PR exists for branch 002-direct-follow-ups.

## Post-Fix Spec Coverage

The fix loop removed almost no code. It replaced `NO_CHANNEL_ERRORS` with `_strict_no_channel()` and moved `STRICT_UNSUPPORTED` into the adapter. A coverage check was run anyway:

| Requirement | Implementation | Status |
|-------------|---------------|--------|
| FR-001 mode selection, both modes stop | SKILL.md §2, cli `--mode` choices | ✓ |
| FR-002/003 channel unchanged, only follow-ups affected | `_message_channel`, `outcome()` omits mode, golden tests | ✓ |
| FR-004/005/006 typed after guards, skip on failure, no fallback | `_message_direct`, `delivery.evaluate_pre_guards`, `send_time_guard`, `prompt_guard` | ✓ |
| FR-007/007a/007b/007c/007d | `shape_direct`, cli `typed` branch, `command_prefix`, `control_chars`, `_submitted` | ✓ |
| FR-008 headless keeps own channel | `_message_headless_direct` | ✓ |
| FR-009/009a notice, Codex caveat channel-only | SKILL.md §8b | ✓ |
| FR-010/011/012/012a strict | `supports_no_type`, `_message_strict`, `mode-check`, SKILL.md | ✓ |
| FR-013 mode line | render.py (now including the empty overview) | ✓ |
| FR-014/014a/014b reporting, answers, drafting | outcome `delivery`, `record_sent`, SKILL.md | ✓ |
| FR-015/016 adapter-only typing, current Corgi commands | test_architecture, `_type_text` private | ✓ |

All spec requirements verified after the fix loop.

## Test Suite Results

| Round | Test Command | Exit Code | Tests | Status |
|-------|-------------|-----------|-------|--------|
| baseline | make test | 0 | 335 | passed |
| 1 | make test | 0 | 358 | passed |
| final (after follow-up pass) | make test | 0 | 359 | passed |

## Remaining Findings

No Critical or Important findings remain open. The one item that needs a human decision is the residual race in NOTABLE-1 (FINDING-3), which needs an upstream Corgi conditional send.
