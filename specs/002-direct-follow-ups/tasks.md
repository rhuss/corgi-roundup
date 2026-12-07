# Tasks: Follow-up Delivery Modes (direct and strict)

**Input**: Design documents from `specs/002-direct-follow-ups/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/cli-delta.md](contracts/cli-delta.md), [quickstart.md](quickstart.md)

**Tests**: Included (SC-001 to SC-003 require offline tests with recorded Corgi commands). Test tasks are written first and must fail before their implementation task.

**Global**: Python 3.9+ standard library only. Only `roundup/lib/roundup/adapters/corgi.py` runs Corgi. `channel` mode must stay byte-identical to 001; never modify existing 001 tests. Committed fixtures are synthetic. No em or en dashes in prose.

## Format: `[ID] [P?] [Story] Description`

---

## Phase 1: Setup

- [X] T000 Record the channel-mode golden baseline BEFORE any code change: with the unchanged 001 code, run `roundup act message` (no `--mode`) under `StubEnv` for: delivered (`delivery: "message"`), Corgi typed fallback, no channel (pre-check skip), Corgi error (AgentBusy), headless; plus `roundup overview` text and JSON on the seeded world. Save each stdout and the stub invocation log to `tests/fixtures/golden/channel-001/` together with a small script `tests/fixtures/golden/record.py` that regenerates them. T008 and T017 assert byte equality against these files
- [X] T001 Extend the stub `tests/stubs/corgi` (keep every existing behavior): `pane send <ID> --stdin --enter` logs argv and stdin and answers from `pane-send-reply.json` (default `{"ok":true,"result":{"pane":ID}}`); `rpc <json>` with `{"op":"session.command","protocol":5,"command":{"pane.read":{"target":ID,"view":"screen"}}}` answers from `screens/<ID>.txt` as `{"ok":true,"result":{"text":...}}` (anything else: `{"ok":false,"err":"UnknownOperation"}` with exit 0); `pane read <ID> --lines 40 --json` answers from the same screen file; `pane idle --json` answers from `pane-idle.json` (default: no idle shells), and a read of a pane for which `ROUNDUP_STUB_LOG` already holds a `pane send` uses `screens/<ID>.after.txt` when it exists (the stub keeps no other state); a `rpc` reply can be configured as `{"err":...}` with exit 0 to model a failed read; `help message` prints `help-message.txt` (default: the current help without `--no-type`); `message ... --no-type` answers from `message-notype-reply.json`
- [X] T002 [P] Capture prompt layouts as synthetic screen fixtures in `tests/fixtures/corgi/screens/`: Claude Code empty prompt, Claude Code prompt with a `Try "…"` placeholder, Claude Code prompt with a draft, Codex empty prompt (placeholder text plus `? for shortcuts` footer), Codex draft (no `? for shortcuts`), an unrecognizable screen, "after send" screens with the text still in the prompt (plain, wrapped across lines in a narrow pane, and collapsed into a paste placeholder such as `[Pasted Content 512 chars]` or `[Pasted text #1 +12 lines]`), a Claude empty prompt showing a suggestion, a Codex screen while working (no `? for shortcuts`), and a Codex popup open below the composer. Base the layout on live `corgi rpc` screen reads of real sessions (read-only), but replace all text with synthetic content

---

## Phase 2: Foundational

- [X] T003 [P] Write `tests/test_prompt.py` for `roundup/lib/roundup/prompt.py`: `classify(provider, screen_text) -> {"state": "empty"|"draft"|"unknown", "line": str|None}` per research R2 for every T002 fixture; unknown provider → `unknown`; several candidate marker lines → `unknown`; `contains_typed(provider, screen_text, text) -> bool` is true when the prompt (with wrapped input-box lines joined) holds the first 40 characters of the typed text or a paste placeholder, or, for Claude, anything that does not classify as `empty`; pin the expected result for every T002 fixture
- [X] T004 Implement `roundup/lib/roundup/prompt.py` (pure functions, no subprocess, no Corgi) to pass T003
- [X] T005 [P] Write `tests/test_delivery.py` for `roundup/lib/roundup/delivery.py`: `shape_direct(text)` (line breaks to single spaces, blank-line runs collapsed, leading list markers kept, trimmed; idempotent); `command_prefix(text)` true when the first non-space character is `/`, `!` or `#`; `evaluate_pre_guards(recheck_result, text) -> GuardResult` returns the first failed guard among research R3 guards 1 to 6 with the exact reasons listed there; `prompt_guard(prompt_state) -> GuardResult` covers guard 7; outcome building reuses the existing `adapters.corgi.outcome()` (extend it with optional `mode` and `guard`; `mode` omitted in channel mode) instead of a second outcome function
- [X] T006 Implement `roundup/lib/roundup/delivery.py` (backend-neutral, no Corgi calls) to pass T005

**Checkpoint**: `make test` green; no behavior change yet.

---

## Phase 3: User Story 1 - Direct typed follow-ups (Priority: P1) 🎯 MVP

**Independent Test**: `act message --mode direct` against the stub issues exactly one `pane send` with the confirmed text for a safe session and none for every unsafe one.

### Tests (write first)

- [X] T007 [P] [US1] Write `tests/test_actions_direct.py` (subprocess through `roundup/scripts/roundup` under `StubEnv`): idle Claude session with empty prompt → one `pane send <PANE> --stdin --enter` whose stdin is exactly the shaped text without the relay header, outcome `done`, `delivery: "typed"`, `mode: "direct"`, and no `message` invocation; each guard failure (working, starting, blocked, hibernated, exited, bare shell, re-check mismatch, `/` `!` `#` prefix, draft in prompt, unknown prompt) → `skipped` with the research R3 reason and zero `pane send`; post-send screen still showing the text → `failed` "typed but not submitted (text left in the prompt)"; post-send screen unreadable → `done` with "typed; submission not verified"; `rpc` error reply → fallback `pane read --lines 40 --json` used; pane listed by `pane idle` → `skipped` "no agent in the pane (bare shell)"; `pane idle` failing → `skipped` "could not check for a bare shell"; headless in a direct run keeps the relay header; `pane send` error → `failed` with Corgi's message and no retry; headless session → `message headless:<ID>` as in 001 with `delivery: "message"`; the sent record (`answers.record_sent`) stores the typed text with the live transcript path and the transcript size taken before typing; on every direct-mode skip, zero `pane send` AND zero `message` invocations (no fallback, FR-006); a stale session (overview action not `message`) also goes through the guards (FR-007a). Make the post-send poll's sleep injectable (or shortened via an environment variable read only by tests) so these tests do not wait 1.5 s each. Also add a case to the answers tests where a typed turn (a plain `type:"user"` record with the typed text) is matched by `find_answer`
- [X] T008 [P] [US1] Write `tests/test_cli_modes.py` (shaping and channel invariance): `roundup shape --mode direct` output equals `delivery.shape_direct`; `--mode channel|strict` echoes input; empty input exits 4; `act message` without `--mode` and with `--mode channel` produce stub invocations and outcome lines byte-identical to the T000 golden files

### Implementation

- [X] T009 [US1] Add to `roundup/lib/roundup/adapters/corgi.py`: `pane_screen(pane_id) -> str|None` (`rpc` with the `session.command`/`protocol: 5` envelope; any `err`, missing `result.text` or non-zero exit falls back to `pane read --lines 40 --json`; `None` when both fail), `idle_shell(pane_id) -> bool|None` (`pane idle --json`, `None` on error), `type_text(pane_id, text) -> (ok, error)` (`pane send <ID> --stdin --enter`, 15 s timeout), and `message(session, text, mode="channel")` dispatching to the unchanged 001 path for `channel` and to a new direct path that runs `recheck`, `delivery.evaluate_pre_guards`, then (only if those pass) `pane_screen` + `prompt.classify` + `delivery.prompt_guard`, captures the live transcript path and its size (as 001's `message()` does via `_live_transcript`/`_file_size`), runs `type_text`, then the post-send poll (up to 1.5 s, every 0.3 s) with `prompt.contains_typed`; return transcript and offset in the outcome so `cli.py` can call `record_sent`
- [X] T010 [US1] In `roundup/lib/roundup/cli.py` (where `relay_text` is called today), add the relay header only when the text goes through the agent's channel; in direct mode typed text gets no header; and make `record_sent` store the exact delivered text (FR-007b, FR-014a)
- [X] T011 [US1] Wire `act message --mode channel|direct|strict` (default `channel`) and the new `shape` subcommand in `roundup/lib/roundup/cli.py` per contracts/cli-delta.md
- [X] T012 [US1] Update `roundup/skills/roundup/SKILL.md` follow-up step (8b) for direct mode: run `ROUNDUP shape --mode direct` on each draft (and on every edited text) before showing it; show the shaped text as the exact text to be typed; add the FR-009 notice ("will be typed into the pane and arrive with your full authority in that session"); on `skipped` "would be read as a command" offer to edit; pass `--mode` to `act message`; keep jump options unchanged; show the Codex caveat only in channel mode (FR-009a). Apply the same shaping, notice and `--mode` to follow-ups the user asks for on sessions outside the proposed list (FR-007a). Amend the hard rule at the top (the skill still never types or runs Corgi itself, but `act message --mode direct` types through the adapter after its checks, FR-015), and make the channel-only wording mode-dependent: no relay line shown above the draft in direct mode, and in strict mode say that a follow-up without an agent channel is skipped

**Checkpoint**: US1 complete; `make test` green.

---

## Phase 4: User Story 2 - Strict channel-only follow-ups (Priority: P2)

### Tests (write first)

- [X] T013 [P] [US2] Write `tests/test_actions_strict.py`: stub help lists `--no-type` → `mode-check --mode strict` exits 0; `act message --mode strict` issues `message <target> --stdin --json --no-type` and never `pane send`; no 001 channel pre-check runs in strict mode; Corgi refusing for lack of a channel → `skipped` "agent channel not available"; any other Corgi error → `failed` with Corgi's message; reply `delivery: "typed"` → `failed` "Corgi typed despite --no-type"; stub help without `--no-type` → `mode-check` exits 5 with the message naming https://github.com/tals/corgi/issues/199; `mode-check --mode channel|direct` exits 0

### Implementation

- [X] T014 [US2] Add `supports_no_type() -> bool` (parses `corgi help message`) and the strict path of `message()` to `roundup/lib/roundup/adapters/corgi.py` per research R5
- [X] T015 [US2] Wire `roundup mode-check --mode ...` in `roundup/lib/roundup/cli.py` (exit 5 when unsupported)
- [X] T016 [US2] Update `roundup/skills/roundup/SKILL.md`: parse `direct` and `strict` from the arguments (argument hint `[archived] [stale=3d] [direct|strict] [help]`, and add `direct`/`strict` lines to the `help` usage block); both together → usage message, closing report, cleanup, stop before gathering; for `strict` run `mode-check --mode strict` before gathering and on exit 5 show the message, closing report, cleanup, stop (FR-012, FR-012a)

---

## Phase 5: User Story 3 - Delivery reporting (Priority: P3)

- [X] T017 [P] [US3] Extend `tests/test_cli_modes.py`: `overview --mode direct` / `--mode strict` adds the mode suffix to the first text line and a top-level `mode` in JSON; `--mode channel` and no `--mode` are byte-identical to the T000 golden overview files (no `mode` field in channel JSON)
- [X] T018 [US3] Implement `overview --mode` in `roundup/lib/roundup/cli.py` and `roundup/lib/roundup/render.py`
- [X] T019 [US3] Update `roundup/skills/roundup/SKILL.md`: pass `--mode` to `overview`; closing report lists per follow-up "channel" (`delivery: "message"`), "typed", or the skip/failure reason (FR-014); the answer collection step treats typed follow-ups like channel ones (FR-014a)

---

## Phase 6: Polish

- [X] T020 [P] Update `README.md` usage with `direct` and `strict` (what each does, the full-authority note, strict waiting for tals/corgi#199)
- [X] T021 [P] Add `specs/002-direct-follow-ups/VALIDATION.md`: results of `make test`, `mode-check` on the installed Corgi, and quickstart section 3 listed as a manual check for the user (it types into live panes)
- [X] T022 Run `make test` and `make validate`; confirm the 001 tests are unmodified (`git diff main -- tests/test_*.py` shows only new files)

## Dependencies

Phase 1 → Phase 2 → US1 → US2 and US3 (both need `cli.py` from T011; can run in parallel after it) → Polish.

## Parallel Opportunities

T001/T002; T003/T005; T007/T008; T013 and T017 once T011 is done; T020/T021.
