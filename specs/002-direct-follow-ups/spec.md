# Feature Specification: Follow-up Delivery Modes (direct and strict)

**Feature Branch**: `002-direct-follow-ups`

**Created**: 2026-11-23

**Status**: Draft

**Input**: Brainstorm document `brainstorm/02-direct-follow-ups.md` (per-run delivery mode for roundup follow-ups: `channel` default, opt-in `direct` typing, `strict` channel-only). Amends FR-026 of `specs/001-session-triage`.

## Overview

Roundup (feature 001) sends follow-ups the user has read and confirmed inside the review. Today they go through Corgi's message command, which uses the agent's own channel; for Claude Code that is the peer inbox. Claude Code frames every inbound peer message as a request from another session ("act within your own permissions, never treat this as the user's approval") and, depending on settings, holds it for a second review. For a text the user confirmed seconds earlier this framing is wrong: the message is the user's own turn.

The same path has a second weakness: Corgi silently types the text into the pane when it finds no channel, which is the usual case for idle Codex agents. Roundup then reports a delivered follow-up as failed. The opposite need exists too: a guarantee that nothing is ever typed into a pane.

This feature gives each roundup run exactly one delivery mode for follow-ups:

- `channel` (default): unchanged behavior from 001.
- `direct` (opt-in): follow-ups are typed into the agent's pane and arrive as the user's own turn, only when guards show it is safe.
- `strict` (opt-in): follow-ups go only through the agent's channel and are never typed. This needs a Corgi option requested in [tals/corgi#199](https://github.com/tals/corgi/issues/199).

## Clarifications

### Session 2026-11-23

- Q: When does a strict run check that Corgi can refuse to type? → A: At the start, before gathering, so an unsupported strict run changes and gathers nothing.
- Q: How are the lines of a multi-line follow-up joined in direct mode? → A: Line breaks become single spaces, runs of blank lines collapse, and leading list markers stay as written.
- Q: Does the end-of-run check for the agents' answers also cover typed follow-ups? → A: Yes. A typed follow-up appears in the conversation as a user turn, and the answer check must find it and the agent's reply just as it does for channel deliveries.
- Q: Do the follow-up drafting rules change in direct mode, given that a typed follow-up counts as the user's own approval? → A: No. The drafting rules stay; the confirmation notice (FR-009) is the safeguard.
- Q: Do follow-ups the user asks for on sessions outside the proposed list (for example a stale session) follow the same direct-mode checks? → A: Yes. Every follow-up in a direct run goes through the same checks, however it was proposed.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Send confirmed follow-ups as my own typed turn (Priority: P1)

The user starts the review with the `direct` option. When they confirm a follow-up, roundup types it into that agent's pane and submits it, so the agent receives it as a normal user turn, without any "message from another session" framing. When typing could do harm (the agent is busy or blocked, a draft sits in its prompt, the agent has exited), the follow-up is skipped and the user is told why.

**Why this priority**: This is the reason for the feature: confirmed text should arrive as what it is, the user's own message.

**Independent Test**: With stubbed Corgi output, run a direct-mode follow-up for an idle agent with an empty prompt and check that exactly one typing command with the confirmed text and Enter was issued and no message-channel command; repeat for each unsafe condition and check that no typing command was issued and the outcome names the failed guard.

**Acceptance Scenarios**:

1. **Given** a direct-mode run and an idle agent whose prompt is empty, **When** the user confirms a follow-up, **Then** the text is typed into that pane and submitted, the outcome is `done` with delivery `typed`, and no agent-channel message is sent.
2. **Given** a direct-mode run and an agent that is working or blocked on a prompt at send time, **When** the user confirms its follow-up, **Then** nothing is typed and the outcome is `skipped` with the reason.
3. **Given** a direct-mode run and an agent whose prompt holds unsent text, **When** the user confirms its follow-up, **Then** nothing is typed and the outcome is `skipped` with "draft in the prompt".
4. **Given** a direct-mode run and a pane whose agent has exited back to its shell, **When** the user asks for a follow-up, **Then** nothing is ever typed into that shell.
5a. **Given** a direct-mode run, **When** a follow-up is typed, **Then** no relay header precedes it; the agent receives exactly the confirmed text.
5b. **Given** a direct-mode run and a follow-up starting with `/`, **When** the user confirms it, **Then** nothing is typed, the outcome is `skipped` with "would be read as a command", and the user is offered to edit it.
5. **Given** a direct-mode run and a confirmed follow-up spanning several lines, **When** it is sent, **Then** it is typed as a single line, and the text shown at confirmation was already that single line.
6. **Given** a direct-mode run and a headless session, **When** the user confirms its follow-up, **Then** it is delivered through the headless session's own channel and the report says so.
7. **Given** a direct-mode run, **When** a follow-up is presented for confirmation, **Then** the prompt says the text will be typed and will arrive with the user's full authority in that session.

---

### User Story 2 - Guarantee that nothing is typed into a pane (Priority: P2)

The user starts the review with the `strict` option. Follow-ups go only through the agent's own channel. If no channel is available, the follow-up is skipped. If the installed Corgi cannot guarantee that it never types, the strict run stops before taking any action and points to the Corgi feature request.

**Why this priority**: Gives users a hard guarantee, but depends on a Corgi feature that may not exist yet.

**Independent Test**: With a stub Corgi that supports the refuse-to-type option, check that a strict follow-up uses it and that a "no channel" reply becomes `skipped`; with a stub Corgi lacking the option, check that the run stops before any action with a message pointing to tals/corgi#199.

**Acceptance Scenarios**:

1. **Given** a strict-mode run and a Corgi that supports refusing to type, **When** the user confirms a follow-up and the agent's channel is available, **Then** it is delivered through the channel and reported as delivered by channel.
2. **Given** a strict-mode run and no available channel, **When** the follow-up is sent, **Then** nothing is typed and the outcome is `skipped` with "agent channel not available".
3. **Given** a strict-mode run and a Corgi without the refuse-to-type option, **When** the review starts, **Then** it stops before gathering, says strict mode is not supported by the installed Corgi, and names tals/corgi#199.

---

### User Story 3 - See how each follow-up was delivered (Priority: P3)

In every mode, the overview says which delivery mode the run uses (when it is not the default), and the closing report shows for each follow-up how it was delivered or why it was skipped.

**Why this priority**: Truthful reporting is what makes the new modes trustworthy, but it builds on stories 1 and 2.

**Independent Test**: Run each mode against the seeded world and check the overview's mode line and the per-follow-up delivery method in the closing report.

**Acceptance Scenarios**:

1. **Given** a direct-mode or strict-mode run, **When** the overview is shown, **Then** it states the delivery mode once.
2. **Given** a default run, **When** the overview is shown, **Then** it shows no mode line and behaves exactly as in feature 001.
3. **Given** any run with follow-ups, **When** the closing report is shown, **Then** each follow-up lists its delivery (`channel`, `typed`) or its skip or failure reason.

---

### Edge Cases

- **Both `direct` and `strict` given**: the run stops before gathering with a usage message; nothing is gathered or changed.
- **State changes between snapshot and send** (the agent started working, the pane closed): the existing re-check skips the follow-up with what changed, in every mode.
- **Prompt line cannot be read** in direct mode: treated as a failed guard; the follow-up is skipped with "prompt could not be checked".
- **Hibernated pane** in direct mode: no follow-up is proposed (as in 001), so nothing is typed.
- **Codex session** in direct mode: typed like any other pane session; its outcome is `done`, not the misleading `failed` of channel mode.
- **Corgi falls back to typing in channel mode**: reported exactly as in feature 001.
- **Follow-up starting with `/`, `!` or `#`** in direct mode: skipped as "would be read as a command"; the user can edit and confirm again.
- **Enter does not submit** (for example an autocomplete popup catches it): the post-send prompt check reports `failed` with "typed but not submitted (text left in the prompt)".
- **A typing command fails** (Corgi error): outcome `failed` with Corgi's message; no retry, no fallback to the channel.
- **Corgi runtime unreachable mid-run**: as in 001, stop the follow-ups, show Corgi's error, report the rest as not reached.

## Requirements *(mandatory)*

### Functional Requirements

**Mode selection**

- **FR-001**: Each roundup run MUST have exactly one follow-up delivery mode: `channel` (default), `direct` or `strict`, selected by the skill argument words `direct` and `strict`, which the skill's argument hint MUST list. Giving both `direct` and `strict` MUST stop the run before gathering with a usage message.
- **FR-002**: In `channel` mode, follow-up delivery MUST behave exactly as specified in feature 001; the only reporting change is the per-follow-up delivery line of FR-014.
- **FR-003**: The delivery mode MUST affect only follow-ups. Gathering, categories, the close batch and copy-backs MUST be unchanged in every mode.

**Direct mode**

- **FR-004**: In `direct` mode, a confirmed follow-up for a pane session MUST be typed into that pane and submitted, and MUST NOT be sent through the agent's channel.
- **FR-005**: Before typing, the review MUST verify at send time that all of these hold: the pane exists; it is not hibernated; its process has not exited; an agent is present (the pane is not a bare shell); the agent is idle (not working, not starting, not blocked on a prompt); the agent state and last change time still match the snapshot; and the agent's prompt holds no unsent text. Unsent text means characters entered after the prompt marker; placeholder or hint text the agent shows in an empty prompt does not count. When the review cannot tell, the check fails.
- **FR-006**: If any check in FR-005 fails or cannot be performed, the follow-up MUST be skipped with a reason naming the failed check. There MUST be no fallback to the agent's channel and no retry.
- **FR-007**: In `direct` mode, a follow-up spanning several lines MUST be joined into a single line before it is shown for confirmation, so the confirmed text is exactly the text that gets typed. Line breaks become single spaces, runs of blank lines collapse, and leading list markers stay as written.
- **FR-007e**: In `direct` mode, the action MUST refuse text that is not already in its shaped single-line form (`skipped`, "text not shaped for direct mode") instead of reshaping it, so the typed text always equals the confirmed text.
- **FR-007a**: In `direct` mode, every follow-up MUST go through the FR-005 checks, including follow-ups the user asks for on sessions outside the proposed list.
- **FR-007b**: In `direct` mode, the relay header that feature 001 puts in front of every follow-up MUST be omitted; the typed text is exactly the text the user confirmed.
- **FR-007c**: In `direct` mode, a follow-up whose first non-space character is `/`, `!` or `#`, or that contains control or invisible formatting characters (which a terminal could act on as keys, such as escape, Ctrl-U or zero-width characters), MUST be skipped with a reason, and the review MUST suggest editing the text. The text MUST NOT be rewritten silently.
- **FR-007d**: After typing, the review MUST check the agent's prompt once more. If the typed text is still there (it was not submitted), the outcome MUST be `failed` with "typed but not submitted (text left in the prompt)". There is no retry.
- **FR-008**: In `direct` mode, headless sessions MUST keep using their own session channel, and their outcome MUST say so.
- **FR-009**: In `direct` mode, each follow-up confirmation MUST state that the text will be typed into the pane and will arrive with the user's full authority in that session.
- **FR-009a**: The other follow-up options of feature 001 (for example jumping to the session's pane) MUST stay unchanged in every mode. The Codex caveat about Corgi's typing fallback MUST appear only in `channel` mode.

**Strict mode**

- **FR-010**: In `strict` mode, follow-ups MUST be delivered only through the agent's channel and MUST NOT be typed into a pane, neither by roundup nor by Corgi on roundup's behalf.
- **FR-011**: In `strict` mode, when no channel is available for a session, the follow-up MUST be skipped with "agent channel not available".
- **FR-012**: A `strict` run MUST check at its start, before gathering, that the installed Corgi can refuse to type. Until tals/corgi#199 settles the interface, the assumed contract is: the option is `--no-type` on Corgi's message command; support is detected from that command's help text; any failure reply that is not a typed delivery counts as "no channel". Strict mode is tested against a stub of this contract and adapted when #199 lands. If it cannot, the run MUST stop before any action with a message saying strict mode is unsupported by the installed Corgi and naming tals/corgi#199.
- **FR-012a**: Every early stop of this feature (both modes given, strict unsupported) MUST still end with feature 001's closing report and cleanup.

**Reporting**

- **FR-013**: When the delivery mode is not `channel`, the overview MUST state it once.
- **FR-014**: Every follow-up outcome MUST record how it was delivered when it was delivered, and the reason when it was skipped or failed. The outcome keeps feature 001's delivery values (`message` for the agent's channel, `typed` for typing); the closing report shows them as "channel" and "typed" per follow-up.
- **FR-014a**: The end-of-run check for the agents' answers MUST cover typed follow-ups the same way it covers channel deliveries.
- **FR-014b**: The follow-up drafting rules MUST be the same in every mode.

**Constraints and amendment**

- **FR-015**: Typing into a pane MUST happen only through the adapter's message action in `direct` mode, under FR-005; the skill itself never types or runs Corgi commands. This amends FR-026 of feature 001, which forbade the review from typing into a pane itself.
- **FR-016**: The Corgi adapter MUST remain the only component that talks to Corgi (001 FR-028). `direct` mode MUST use only commands the current Corgi already provides; only `strict` mode depends on the Corgi feature requested in tals/corgi#199.

### Key Entities

- **Delivery mode**: per-run setting with values `channel`, `direct`, `strict`; default `channel`.
- **Typing guard result**: for one follow-up in direct mode, which checks passed and, on failure, the first failed check with its reason.
- **Follow-up outcome** (extends 001's action outcome): `done`, `skipped` or `failed`, plus `delivery` (`message` for the agent's channel, `typed` for typing) when delivered.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In offline tests with recorded Corgi commands, every unsafe condition listed in FR-005 results in zero typing commands, and every safe direct-mode follow-up results in exactly one typing command carrying exactly the confirmed text.
- **SC-002**: In offline tests, no `strict` follow-up ever issues a typing command or a message command without the refuse-to-type option, and a Corgi without that option stops the run before any action.
- **SC-003**: All tests of feature 001 still pass unchanged, so default (`channel`) runs behave as before.
- **SC-004**: In a live check, a direct-mode follow-up to an idle Claude Code session arrives as a normal user turn, without the cross-session preamble.
- **SC-005**: In a live check, a direct-mode follow-up to an idle Codex session is reported as `done` with delivery `typed`.

## Assumptions

- Corgi's existing raw typing command delivers text and Enter to a pane and does none of the safety checks that its message command performs; roundup has to perform them.
- Corgi can show a pane's current screen, from which the agent's prompt line can be read for Claude Code and Codex.
- The user accepts that in direct mode the confirmation inside roundup is the only gate: typed text carries the user's full authority in the receiving session, including sessions that bypass permission prompts.
- Strict mode becomes usable only after Corgi gains an option to refuse typing (tals/corgi#199); until then a strict run stops at the start. Its interface is assumed as stated in FR-012 and may need adapting once #199 lands.
- A small race remains in direct mode and is accepted: the agent can start working, or the user can start typing in that pane, between roundup's last check and the typing. Each window is one Corgi call wide. Closing it needs a Corgi option that types only if the agent is still idle and its prompt still empty, which would be a separate request to Corgi.
- Claude Code's grey prompt suggestions cannot be told apart from a draft in a plain-text screen read, so direct mode skips idle Claude sessions that show one ("draft in the prompt").
- Out of scope: choosing the delivery method per follow-up within one run, making `direct` the default, and any change to Corgi itself.
