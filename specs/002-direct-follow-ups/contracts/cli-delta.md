# Contract: `roundup` CLI changes for delivery modes

Extends `specs/001-session-triage/contracts/cli.md`. Exit codes as in 001, plus `5` (mode unsupported).

## `roundup act message --digest FILE --key KEY [--mode channel|direct|strict]` (text on stdin)

- `channel` (default): unchanged from 001, including the relay header and the typed-fallback reporting.
- `direct`: shapes the text (same as `roundup shape --mode direct`), drops the relay header, evaluates the guards of research R3 in order, types with `corgi pane send <PANE> --stdin --enter`, then runs the post-send prompt check. Headless sessions use `corgi message headless:<ID>` as in 001. Outcome line as in data-model.md.
- `strict`: `corgi message <target> --stdin --json --no-type`; a "no channel" reply becomes `skipped` "agent channel not available"; `delivery: "typed"` becomes `failed` "Corgi typed despite --no-type".

## `roundup shape --mode direct` (new, read-only)

Reads a follow-up draft on stdin and prints the exact text direct mode would type: line breaks to single spaces, blank-line runs collapsed, leading list markers kept, surrounding whitespace trimmed. With `--mode channel` or `--mode strict` it prints the input unchanged. Exit 2 for empty input (as `act message`).

## `roundup mode-check --mode strict` (new, read-only)

Exit 0 when the installed Corgi's `help message` lists `--no-type`. Otherwise exit 5 and print `strict mode is not supported by the installed Corgi (needs the option requested in https://github.com/tals/corgi/issues/199)`. `--mode channel|direct` always exits 0.

## `roundup overview ... [--mode channel|direct|strict]`

With `direct` or `strict`, the text overview's first line gains `, follow-ups: typed into panes (direct mode)` or `, follow-ups: agent channel only (strict mode)`. JSON output gains a top-level `mode` field. `channel` output is byte-identical to 001.

## Skill arguments

`[archived] [stale=3d] [direct|strict] [help]`; the `help` usage block lists `direct` and `strict`. Both `direct` and `strict` together: the skill stops before gathering with a usage message, then the closing report and cleanup.
