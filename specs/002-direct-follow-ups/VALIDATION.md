# Validation: Follow-up Delivery Modes (direct and strict)

**Date**: 2026-11-23 | **Spec**: [spec.md](spec.md) | **Quickstart**: [quickstart.md](quickstart.md)

## 1. Offline tests (quickstart section 1)

`make test`: 335 tests, all passing (240 tests of feature 001 unchanged, 95 new).

| Area | Tests | Covers |
|---|---|---|
| `tests/test_prompt.py` | prompt classification for every synthetic screen, `contains_typed` | research R2 |
| `tests/test_delivery.py` | shaping, command prefix, guard order and reasons, outcome `mode`/`guard` | FR-005 to FR-007c, R3, R4 |
| `tests/test_actions_direct.py` | `act message --mode direct` end to end with recorded Corgi commands | SC-001, FR-004 to FR-008, FR-014a |
| `tests/test_actions_strict.py` | `act message --mode strict`, `mode-check` with and without `--no-type` | SC-002, FR-010 to FR-012 |
| `tests/test_cli_modes.py` | `shape`, `overview --mode`, channel mode byte-identical to the 001 golden files | SC-003, FR-002, FR-013 |

The channel golden files (`tests/fixtures/golden/channel-001/`) were recorded with the unchanged 001 code before any change (task T000). `act message` without `--mode` and with `--mode channel` reproduces them byte for byte (stdout, exit code, every Corgi invocation with its stdin, the sent record), and so does `overview` (text and JSON) on the seeded world.

## 2. Mode check on the installed Corgi (quickstart section 2)

Corgi `0.1.0-dev (b33086d)`:

```text
$ roundup mode-check --mode strict; echo "exit=$?"
strict mode is not supported by the installed Corgi (needs the option requested in https://github.com/tals/corgi/issues/199)
exit=5
$ roundup mode-check --mode direct; echo "exit=$?"
exit=0
```

As expected until tals/corgi#199 lands: `corgi help message` lists no `--no-type`.

## 3. Live prompt detection (read-only)

Screens of live panes were read with `corgi rpc` (`session.command`, protocol 5, `pane.read` with `view: "screen"`) and classified with `prompt.classify`. Nothing was typed. The committed fixtures copy only the layout, with placeholder text.

- The `rpc` screen read works on the current daemon. A closed pane answers `{"err":"NoPane"}` (exit 0); the adapter treats that as a failed read and falls back to `pane read`.
- `pane idle --json` answers `{"ok":true,"panes":[...]}` with `panes` at the top level. A bare shell pane was detected as such, and its screen classified as `unknown`.
- **Claude Code**: the input box sits between two `─` rules (the top rule can carry the session title); the marker is `❯` followed by a no-break space; an empty prompt is a bare `❯`. Earlier prompts in the scrollback also start with `❯`, which is why only the box between the last two rules counts. Of 15 idle Claude Code panes, 3 classified `empty` and 12 `draft`. Most of those 12 showed short text such as a plausible next step: Claude Code's grey prompt suggestions. In plain screen text a suggestion cannot be told from a typed draft, so direct mode skips those sessions with "draft in the prompt". This is the conservative behavior FR-005 asks for, but it means direct mode delivers to fewer idle Claude Code sessions than expected. Turning off prompt suggestions in Claude Code avoids it.
- **Codex**: the only idle Codex pane was scrolled back in its transcript (`↓ Back to bottom`), with the footer `enter/esc latest · ? shortcuts` instead of `? for shortcuts`. Its composer showed the grey placeholder. It classified `unknown` ("prompt could not be checked"), as Corgi's own emptiness check would also refuse it. A Codex composer in its normal state (with `? for shortcuts`) could not be observed live, since that would need changing a pane; that layout is taken from Corgi's own tests.

## 4. Manual check left to the user (quickstart section 3)

Not run here, because it types into live panes. Steps as in [quickstart.md](quickstart.md) section 3:

1. A throwaway idle Claude Code session with an empty prompt (no grey suggestion showing): `/roundup:roundup direct`, send only its follow-up. Expected: the overview names direct mode, the confirmation carries the full-authority notice, the session gets a normal user turn without the cross-session preamble (SC-004), the closing report says "typed".
2. The same with an idle Codex session whose composer shows `? for shortcuts`: reported `done`, delivery typed (SC-005).
3. A draft typed (without Enter) into a throwaway session's prompt: expected `skipped` "draft in the prompt", draft untouched.
