# Implementation Plan: Follow-up Delivery Modes (direct and strict)

**Branch**: `002-direct-follow-ups` | **Date**: 2026-11-23 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/002-direct-follow-ups/spec.md`

## Summary

Add a per-run follow-up delivery mode to the roundup skill. `channel` keeps 001's behavior unchanged. `direct` types confirmed follow-ups into the agent's pane with `corgi pane send`, after roundup-side guards (re-check, idle agent, no command prefix, empty prompt read from the pane screen) and a post-send check that the text was submitted. `strict` delivers only through the agent's channel using an assumed `corgi message --no-type` option (tals/corgi#199), detected before gathering. The adapter stays the only Corgi caller; the skill gains the argument parsing, a shaping step before confirmation, and mode-aware wording.

## Technical Context

**Language/Version**: Python 3.9+, standard library only (as 001)

**Primary Dependencies**: Corgi CLI (`pane send`, `pane read`, `rpc` for the screen view, `message`, `help`), existing 001 package `roundup/lib/roundup/`

**Storage**: None new; run directory as in 001

**Testing**: `unittest` via `make test`; stub `corgi` extended for `pane send`, screen reads, `--no-type` and help text

**Target Platform**: macOS and Linux; Claude Code and Codex agents in Corgi panes

**Project Type**: Agent plugin (skill plus CLI), incremental change to 001

**Performance Goals**: Each direct follow-up adds one list read, one screen read and a post-send check of at most 1.5 s

**Constraints**: No Corgi change (strict waits for tals/corgi#199); `channel` mode output byte-identical to 001; never type when a guard fails or the prompt cannot be classified

**Scale/Scope**: Tens of follow-ups per run at most

## Global Constraints

- `channel` mode: no behavior or output change (SC-003). All 001 tests must pass unmodified.
- Only `roundup/lib/roundup/adapters/corgi.py` runs Corgi (001 FR-028; `tests/test_architecture.py`).
- Typing only in `direct` mode, only via the adapter, only after every guard of research R3 passed; `unknown` prompt state means skip.
- No retries, no fallback from `direct` to the channel or from `strict` to typing.
- Typed text equals the confirmed text: shaped before confirmation (`roundup shape`), no relay header.
- Follow-ups starting with `/`, `!` or `#` are skipped in `direct` mode, never rewritten.
- Writing style for SKILL.md/README prose: no em or en dashes.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

`.specify/memory/constitution.md` is the unfilled template. Gates from `CLAUDE.md`:

| Gate | Status |
|---|---|
| Only the Corgi adapter calls Corgi | Pass: `pane send`, screen read, `--no-type` probe all live in `adapters/corgi.py` |
| Single `roundup/` plugin with both manifests | Pass: no new packaging |
| Versions in sync, `make validate` for manifest changes | Pass: no manifest change expected (argument hint lives in SKILL.md) |

Post-design re-check: Pass.

## Project Structure

### Documentation (this feature)

```text
specs/002-direct-follow-ups/
├── plan.md
├── research.md          # R1 to R7
├── data-model.md
├── quickstart.md
├── contracts/
│   └── cli-delta.md     # act message --mode, shape, mode-check, overview --mode
└── tasks.md
```

### Source Code (changes)

```text
roundup/lib/roundup/
├── adapters/corgi.py    # + pane_screen(), prompt_state(), type_text(), message(mode=...), supports_no_type()
├── prompt.py            # new: provider-specific prompt classification (empty|draft|unknown), pure functions
├── delivery.py          # new: shape_direct(), guard evaluation order, outcome building (backend-neutral)
├── answers.py           # relay_text() only in channel/strict; record_sent() stores the typed text
├── cli.py               # act message --mode; new shape, mode-check; overview --mode
└── render.py            # overview mode line
roundup/skills/roundup/
├── SKILL.md             # argument parsing (direct|strict), mode-check before gathering, shaping before confirmation, direct warning, conditional Codex caveat, report wording
└── rules.md             # unchanged (FR-014b)
tests/
├── stubs/corgi          # + pane send, rpc pane.read screen, help message, --no-type
├── fixtures/corgi/screens/  # recorded Claude Code and Codex screens: empty, placeholder, draft, unknown
├── test_prompt.py       # classification
├── test_delivery.py     # shaping, guard order, outcomes
├── test_actions_direct.py   # act message --mode direct end to end with recorded commands
├── test_actions_strict.py   # strict with and without --no-type support
└── test_cli_modes.py    # shape, mode-check, overview --mode, channel byte-identical
```

**Structure Decision**: New pure modules `prompt.py` (screen text in, state out) and `delivery.py` (policy) keep the adapter thin and testable; the adapter only fetches screens and issues commands.

## Design Notes

- Screen read: `corgi rpc` with the `session.command` envelope and `protocol: 5`; any error reply falls back to `pane read --lines 40 --json` (research R2). Both through the adapter.
- Bare-shell guard: `corgi pane idle --json` (research R3 guard 4).
- Post-send screen unreadable: `done` with "typed; submission not verified".
- Headless in a direct run: channel delivery with the relay header.
- Prompt classification is conservative; `unknown` is the default for anything unrecognized. Screen fixtures are captured from live Claude Code and Codex sessions during implementation (synthetic text, real layout).
- Post-send check: poll the screen up to 1.5 s; text still in the prompt means `failed` "typed but not submitted (text left in the prompt)".
- Strict: `mode-check` probes `corgi help message` for `--no-type`; until tals/corgi#199 lands, strict runs stop at the start.

## Complexity Tracking

No constitution violations.
