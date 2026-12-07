# Data Model: Follow-up Delivery Modes

**Date**: 2026-11-23 | **Spec**: [spec.md](spec.md)

No new persistent data. The digest format (001 `contracts/digest-v1.md`) is unchanged.

## Delivery mode (run option)

`channel` (default) | `direct` | `strict`. Chosen from skill arguments; passed as `--mode` to `roundup act message`, `roundup overview` and `roundup shape`. `direct` together with `strict` is a usage error before gathering.

## Prompt state (direct mode, per follow-up)

`empty` | `draft` | `unknown`, plus `line` (the prompt line used) for diagnostics. Only `empty` lets typing proceed.

## Guard result (direct mode, per follow-up)

`{ok: bool, guard: <name>|null, reason: <text>|null}`. Guard names in evaluation order: `recheck`, `hibernated`, `exited`, `agent_present`, `idle`, `command_prefix`, `prompt_empty` (research R3).

## Follow-up outcome (extends 001)

`{key, verb: "message", outcome: "done"|"skipped"|"failed", reason?, delivery?: "message"|"typed", mode: "channel"|"direct"|"strict", guard?: <name>}`.

- `delivery` is present only when the text was delivered.
- `guard` is present when a direct-mode guard caused the skip.
- `mode` echoes the run's delivery mode in `direct` and `strict` runs. In `channel` mode it is omitted, so channel outcomes stay byte-identical to 001 (FR-002); the same applies to the overview JSON.

## State transitions (direct mode)

`confirmed → guards → typed → post-send check → done | failed("typed but not submitted …")`, or `confirmed → guards → skipped(reason)`. No retry, no fallback to the channel.
