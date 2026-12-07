# corgi-roundup

Round up stray agent sessions. corgi-roundup walks through every open top-level agent session across your [Corgi](https://github.com/tals/corgi) workspaces, recaps what each one was about, sorts them into *waiting on you*, *stale, decide*, *waiting on others* and *done, close it*, and proposes the step that closes each thread: close the pane, send the agent a follow-up, or copy a forgotten draft back to the clipboard. Nothing runs until you confirm it.

Status: first version. The `roundup` skill works with Corgi as its only backend. The design is in [brainstorm/01-session-triage.md](brainstorm/01-session-triage.md) and [specs/001-session-triage/](specs/001-session-triage/).

## Usage

Start the review from an agent that runs in a Corgi pane:

```text
/roundup:roundup
/roundup:roundup stale=7d
/roundup:roundup archived
/roundup:roundup direct
```

In Codex, invoke the `roundup` skill the same way, with the same optional words.

- `stale=<duration>` sets when a quiet session counts as stale (`Nd`, `Nh` or `Nm`, default `3d`).
- `archived` also includes archived workspaces.
- `direct` types confirmed follow-ups into the agent's pane as your own turn (see [Follow-up delivery](#follow-up-delivery)).
- `strict` sends follow-ups only through the agent's own channel and never types. It needs a Corgi feature that does not exist yet.
- `help` (or `--help`, `-h`) shows the usage and starts nothing.

The review takes one read-only snapshot of all open top-level sessions (subagents, Ask Corgi helper chats and the session running the review are left out). The agent then reads the last few messages of each session, and you get an overview grouped by category. Each session gets a one-line reason and a recap of at most three lines: what it was about, where it stopped, and how long it has been quiet.

## Categories

The rules are applied in order, and the first match wins.

| Category | When |
|---|---|
| *waiting on you* | The agent is blocked on an approval prompt (reason "approval pending"), or it asked you something, proposed a next step or offered named work you never answered, or a drafted message was copied to the clipboard and never pasted, or there is unfinished work: open checklist items in the last answer, uncommitted changes, unpushed commits, a branch never pushed, an interrupted last turn. |
| *waiting on others* | The agent is working or starting up, or the pull request it mentioned last is still open. |
| *done, close it* | The pull request it mentioned last is merged or closed, or the conversation shows the task was finished. |
| *stale, decide* | Nothing above applies. The reason shows how long the session has been quiet and says "stale" once that passes the threshold. |

A working agent, or uncommitted or unpushed work in a session's own folder, keeps the session out of *done, close it*. When several sessions share one folder (typically a main checkout), that folder's git state only adds a note to each reason. Missing data is reported as unknown with the cause and is never treated as "nothing found".

## Confirmation order

1. The close batch comes first. All *done, close it* sessions are preselected. You can drop entries or add *stale, decide*, hibernated or exited sessions, then confirm once. Closing ends the pane (or stops a headless agent); the conversation stays resumable through `corgi history` and `corgi resume`.
2. Then the follow-ups, one at a time. You send each draft as is, edit it first, or skip it.
3. Clipboard copy-backs come last and one at a time, because each copy replaces the clipboard. They use the same tool as the original copy (`pbcopy` or `slack-pbcopy` with its options) and need macOS.

You can stop at any step. Before every close or follow-up the tool checks the session again and skips the action if its state changed since the snapshot. Nothing is retried automatically. In the default mode the review never types into a pane; the one known exception is Corgi's own typing fallback for follow-ups, described below. The review ends with a report of what was done, skipped, failed and not reached, and how each follow-up was delivered.

## Follow-up delivery

Each review uses one delivery mode for all its follow-ups. Gathering, the categories, the close batch and copy-backs are the same in every mode.

| Mode | How a follow-up arrives |
|---|---|
| default (channel) | Through the agent's own message channel, with a short line saying it was relayed from your roundup session. Claude Code frames such a message as coming from another session. |
| `direct` | Typed into the agent's pane and submitted, as if you had typed it yourself. No relay line, no cross-session framing. |
| `strict` | Through the agent's own channel only. When no channel is available, the follow-up is skipped. Nothing is ever typed. |

**direct.** The text you confirm is the text that gets typed: a multi-line draft is joined into one line before you see it. Before typing, the tool checks that the pane is awake, an agent (not a bare shell) runs in it, the agent is idle, and its prompt is empty. It also refuses text that starts with `/`, `!` or `#`, because the agent would read it as a command, and text with control or invisible characters, which could act as keys in the pane. If any check fails, the follow-up is skipped with the reason, and nothing is typed or sent another way. After typing, it checks that the prompt was submitted. Headless sessions keep using their own channel.

A typed follow-up carries your full authority in that session, the same as your own typing, including in sessions that skip permission prompts. The confirmation in the review is the only gate, and the skill says so each time.

Claude Code shows grey prompt suggestions in an empty prompt. The pane's screen text has no colors, so the tool cannot tell a suggestion from a draft you started. It treats both as a draft and skips the follow-up ("draft in the prompt"). Use the jump option to answer in that pane instead.

**strict.** This needs Corgi's message command to refuse typing, which is requested in [tals/corgi#199](https://github.com/tals/corgi/issues/199). Until a Corgi release offers it, a `strict` review stops before gathering and says so. `direct` works with the current Corgi.

### Follow-ups to Codex sessions

In the default mode, follow-ups go only through the agent's own message channel. For Claude Code sessions the review can confirm that channel up front. For Codex sessions it can only check most of what Corgi needs, because Corgi also requires a recent protocol heartbeat that it does not expose. In rare cases (for Codex, or when a Claude Code session's inbox disappears between the check and the send) Corgi then falls back to typing the message into the pane. The review cannot prevent this, because Corgi's message command offers no way to turn the fallback off; it reports the outcome as a failure instead of hiding it, and the skill warns you before the first Codex follow-up. `direct` mode avoids the question for idle Codex sessions by typing on purpose, and `strict` mode will rule the fallback out once Corgi supports it.

## Installation

corgi-roundup ships as a single plugin directory (`roundup/`) with native manifests for Claude Code and Codex.

### Claude Code

```bash
claude plugin marketplace add /path/to/corgi-roundup
claude plugin install roundup@corgi-roundup-plugin-development
```

Or from a clone: `make install`.

### Codex

```bash
codex plugin marketplace add /path/to/corgi-roundup
codex plugin install roundup@corgi-roundup-plugin-development
```

Or from a clone: `make install-codex`.

## Requirements

- A running [Corgi](https://github.com/tals/corgi) runtime, with the agent started in a Corgi pane
- `python3` 3.9 or newer (standard library only, nothing to install)
- `git`
- `gh`, signed in, for pull request state (optional; without it the state is reported as unknown)
- macOS for clipboard copy-back (optional; elsewhere copy-back is reported as unavailable)

## Development

```bash
make test       # offline test suite: stub corgi, gh and clipboard tools, git fixture repositories
make validate   # plugin manifests
```

The tests never touch a live Corgi runtime, the network or the real clipboard. The synthetic fixtures under `tests/fixtures/` are generated by `tests/fixtures/generate.py`. The digest format that connects the Corgi adapter with the rest of the tool is documented in [docs/digest.md](docs/digest.md).

## License

MIT
