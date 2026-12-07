# Research: Follow-up Delivery Modes (direct and strict)

**Date**: 2026-11-23 | **Spec**: [spec.md](spec.md)

Sources: Corgi source at `/Users/rhuss/Development/context-engineering/corgi` (`src/session.ts`, `src/cli.ts`, `src/protocol.ts`, `src/agent_message.ts`, `src/providers/claude/index.ts`, `src/providers/codex/rename.ts`) and the shipped 001 code (`roundup/lib/roundup/adapters/corgi.py`, `answers.py`, `cli.py`, `roundup/skills/roundup/SKILL.md`).

## R1. How direct mode types

- **Decision**: `corgi pane send <PANE> --stdin --enter`, text on stdin, called only from `adapters/corgi.py`.
- **Findings**: The `pane.send` handler (`src/session.ts`) refuses only a missing (`NoPane`), dormant (`PaneAsleep`) or exited (`PaneExited`) pane, then writes `agentMessage.paste(t, text)` (bracketed paste when the terminal supports it) plus Enter. Unlike `corgi message` it does not check for a blocked agent, a draft in the composer, a pending rename, a bare shell at its prompt, or missing bracketed paste. All of those become roundup guards (R3).
- **Alternatives**: `corgi message` (cannot be forced to type, and types only as a fallback); `pane keys` (key names, not text).

## R2. Reading the prompt (draft check and post-send check)

- **Finding**: `corgi pane read <PANE> --lines N --json` returns plain text only (`{result:{text}}`, history tail). The protocol also has `view: "screen"` (`src/protocol.ts`), reachable only through `corgi rpc`. Neither carries terminal styles. Corgi's own Codex check (`codex/rename.ts` `empty()`) needs styles: it treats a faint (grey) text after the `› ` marker as a placeholder, and also requires `? for shortcuts` below the input row. Claude's provider has no emptiness check at all, so Corgi's typing fallback for Claude never checks for drafts.
- **Decision** (user decision at review-plan): read the visible screen with `corgi rpc '{"op":"session.command","protocol":5,"command":{"pane.read":{"target":<PANE>,"view":"screen"}}}'`. `corgi rpc` posts the JSON as written; the daemon needs `op` and, per request, a `protocol` version. Any reply carrying `err`, lacking `result.text`, or a non-zero exit counts as a failed read and falls back to the documented `corgi pane read <PANE> --lines 40 --json`. A Corgi protocol bump therefore degrades to the fallback instead of breaking. Classify the prompt in a provider-specific, conservative way:
  - **Codex**: find the last line starting with `› `. Empty when the footer within the next three lines contains `? for shortcuts` (the footer Codex shows only while the composer is empty), regardless of the grey placeholder text after the marker.
  - **Claude Code**: find the input line in the prompt box (a line whose first non-border character is `>` or `❯`, between the box's horizontal rules). Empty when nothing follows the marker, or what follows matches a known placeholder form (`Try "…"`).
  - **Otherwise** (no marker found, several candidates, unknown provider): `unknown`, and FR-005 fails with "prompt could not be checked".
- **Post-send check (FR-007d)**: after `pane send` returns, wait briefly (up to 1.5 s, polling every 0.3 s) and read the screen again. If the prompt (wrapped lines joined) contains the start of the typed text (first 40 characters) or a paste placeholder, or, for Claude, anything that is not `empty`, the outcome is `failed` with "typed but not submitted (text left in the prompt)". If the screen cannot be read again (user decision at review-plan), the outcome is `done` with the note "typed; submission not verified".
- **Risk**: these patterns follow the TUIs' current rendering and may drift with upstream releases. The conservative default (`unknown` means skip) keeps the risk to missed deliveries, never to typing over a draft. A live validation task checks both TUIs.

## R3. Guard order (FR-005)

Evaluated in this order; the first failure decides the reason:

1. `recheck()` from 001 (pane exists, state and `changed_at` match the digest). Reasons as in 001.
2. Not hibernated (`dormant`): "pane is hibernated".
3. Process not exited (`exited`): "pane has exited".
4. Agent present: the pane is not listed by `corgi pane idle --json` (Corgi's own foreground-process check for shells at their prompt, user decision at review-plan) and the mapped state is not `exited`: "no agent in the pane (bare shell)". If `pane idle` fails, the guard fails with "could not check for a bare shell".
5. Agent idle: mapped state `idle`: "agent is working", "agent is starting up", "agent is waiting on a prompt".
6. Text guard (FR-007c): first non-space character not in `/ ! #`: "would be read as a command".
7. Prompt empty (R2): "draft in the prompt" or "prompt could not be checked".

Guards 1 to 5 use one `corgi list --json` (as the 001 re-check already does); guard 7 adds one screen read, which happens only when guards 1 to 6 passed. In code: `evaluate_pre_guards(recheck_result, text)` covers guards 1 to 6, `prompt_guard(prompt_state)` covers guard 7.

## R4. Relay header and text shaping (FR-007, FR-007b)

- `answers.relay_text()` prefixes `RELAY_HEADER + "\n\n"`. In direct mode the header is dropped and the text is flattened: line breaks to single spaces, runs of blank lines collapsed, list markers kept. The skill shows the text before confirmation, so the flattening must run before that point. **Decision**: a read-only subcommand `roundup shape --mode direct` (stdin to stdout) that the skill runs on the draft before showing it, so the confirmed text equals the typed text. `act message --mode direct` applies the same function again (idempotent) as a safety net.
- Headless sessions in a direct run keep the relay header (user decision at review-plan): their follow-up goes through their own channel, so the header is dropped only for typed text.
- `answers.record_sent()` stores the sent text; it must store the exact typed text (no header) so `find_answer` (which matches on the confirmed text) finds the typed user turn (FR-014a). Typed turns appear in the Claude transcript as ordinary `type:"user"` records and in Codex as user input items, which `_claude_user_text` / `_codex_kind` already read.

## R5. Strict mode against tals/corgi#199 (FR-010 to FR-012)

- **Decision** (assumed contract, spec FR-012): `corgi message <target> --stdin --json --no-type`. Support detection: `corgi help message` output contains `--no-type`. A non-zero reply whose error is not a typed delivery counts as "no channel" → `skipped` "agent channel not available". A reply with `delivery: "typed"` under `--no-type` would be a Corgi bug: reported `failed` "Corgi typed despite --no-type".
- Strict does not run 001's channel pre-check (Corgi's `--no-type` refusal is the authority). Per spec FR-012, every refusal reply that is not a typed delivery counts as "no channel" → `skipped` "agent channel not available"; a typed delivery and a timeout stay `failed`.
- New read-only subcommand `roundup mode-check --mode strict` (exit 0 supported, exit 5 unsupported with the message naming tals/corgi#199). The skill runs it before gathering.
- Tested only against the stub `corgi`, which gains `--no-type` handling and a configurable help text.

## R6. Where the mode lives

- **Decision**: the skill parses `direct` / `strict` from its arguments (alongside `archived`, `stale=`), rejects both together before gathering, and passes `--mode` to `act message` and `overview` (overview prints the mode line, FR-013). No mode is stored in the digest (it is a run option, not a session fact).
- `act message` gains `--mode channel|direct|strict` (default `channel`). `channel` keeps today's code path byte for byte (SC-003).

## R7. Reporting (FR-014)

- Outcome JSON keeps `delivery: "message" | "typed"`. The skill's closing report renders them as "channel" / "typed". Skipped and failed outcomes carry the guard reason.
- The Codex caveat paragraph in SKILL.md 8b becomes conditional on `channel` mode (FR-009a).
