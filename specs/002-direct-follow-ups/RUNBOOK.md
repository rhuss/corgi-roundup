---
runbook_version: 1
feature: 002-direct-follow-ups
status: drafted
mode: light
steps_total: 9
step_results: pending,pending,pending,pending,pending,pending,pending,pending,pending
drafted_at: 1bdd125
drafted_fingerprint: 466d93a572e85cec2242681d0152172f98f1b32c4eac5a8fb3368426adf3b26f
tested_at:
tested_fingerprint:
updated: 2026-11-23
---

# Try it: Follow-up Delivery Modes (direct and strict)

<!-- runbook-status -->
> **Status:** drafted · 0 of 9 steps · Mode: light · Drafted at 1bdd125 · 2026-11-23
<!-- /runbook-status -->

## What you're testing

Roundup can now deliver follow-ups in three ways per run: through the agent's channel (default, as before), by typing them into the pane as your own turn (`direct`), or through the channel only and never typed (`strict`). The journey starts offline (tests, the strict-mode check, text shaping), then tries direct mode live on throwaway sessions: a clean delivery, a refusal over a draft, and a Codex session. It ends with the two early-stop cases (strict unsupported, both options given).

Run commands from the repository root after `002-direct-follow-ups` is merged, inside a Corgi pane.

## Test environment

No fixtures are started for you. Steps 5 to 7 ask you to open throwaway agent sessions by hand. Nothing else in your Corgi is touched: the review only acts on follow-ups you confirm.

## Steps

### Step 1 of 9: Run the offline test suite (US1)

**Why this step:** Covers every direct-mode guard, the post-send check, strict mode against a stub Corgi, and byte-identical default behavior.

**Run:**

```
make test
```

**What you should see:** `Ran 360 tests in ...` followed by `OK`.

**If you see something else:** A failure in `test_cli_modes` means default (channel) behavior drifted from the recorded 001 baseline.

**Result:**

### Step 2 of 9: Check whether strict mode is available (US2)

**Why this step:** Strict mode needs a Corgi option that does not exist yet (tals/corgi#199); the check must say so before anything runs.

**Run:**

```
roundup/scripts/roundup mode-check --mode strict; echo "exit=$?"
```

**What you should see:** A line saying strict mode is not supported by the installed Corgi and naming https://github.com/tals/corgi/issues/199, then `exit=5`.

**If you see something else:** `exit=0` would mean your Corgi already offers `--no-type` in `corgi help message`.

**Result:**

### Step 3 of 9: See how a multi-line follow-up gets shaped (US1)

**Why this step:** In direct mode the text you confirm is exactly the text that gets typed, so multi-line drafts are joined into one line before you see them.

**Run:**

```
printf 'Please check the build.\n\n- then push\n- then open the PR\n' | roundup/scripts/roundup shape --mode direct; echo
```

**What you should see:** `Please check the build. - then push - then open the PR` on one line.

**If you see something else:** Line breaks left in the output would mean typed follow-ups could submit in pieces.

**Result:**

### Step 4 of 9: Install the updated plugin (US3)

**Why this step:** The skill instructions for the new modes ship with the plugin.

**Run:**

```
make install
```

**What you should see:** `Successfully installed plugin`, and `/roundup:roundup help` in a new session lists `direct` and `strict`.

**If you see something else:** A validation error names the manifest field at fault.

**Result:**

### Step 5 of 9: Deliver a follow-up as your own typed turn (US1, US3)

**Why this step:** The core of the feature: the agent receives the confirmed text as a normal user turn, without the "message from another session" preamble.

**Needs:** Step 4.

**Do:**

1. Open a new Corgi tab, start Claude Code, and send: `Ask me whether you should create a file named direct-test.txt, then wait.` Wait until it asks and is idle. If grey suggestion text shows in its prompt, press Esc once so the prompt is empty.
2. In another Claude Code session in a Corgi pane, run `/roundup:roundup direct`.
3. Skip the close batch. In the follow-ups, send only the one for this throwaway session (for example `No, do not create it.`) and skip all others.

**What you should see:** The overview's first line says follow-ups are typed into panes (direct mode). The confirmation says the text will be typed and arrive with your full authority. The throwaway session shows your text as a plain user turn (no cross-session preamble) and answers it. The closing report lists that follow-up as "typed".

**If you see something else:** `skipped` with "draft in the prompt" means the prompt was not empty (often a grey suggestion); clear it and retry. `typed; submission not verified` means the screen could not be read back after typing; check the pane.

**Result:**

### Step 6 of 9: Refuse to type over a draft (US1)

**Why this step:** Typing must never mix your follow-up into text you were writing in that pane.

**Do:**

1. In the throwaway session from Step 5, type `half-written draft` into its prompt without pressing Enter.
2. Run `/roundup:roundup direct` again and confirm a follow-up for that session only.

**What you should see:** The follow-up is `skipped` with "draft in the prompt", and `half-written draft` is still in that prompt, unchanged and unsent.

**If you see something else:** Any change to the draft is a safety failure; stop and report it.

**Result:**

### Step 7 of 9: Direct delivery to a Codex session (US1)

**Why this step:** In channel mode Codex follow-ups were often reported as failed although they arrived; in direct mode they are typed and reported truthfully.

**Do:**

1. Open a new Corgi tab, start Codex, ask it a short question, and wait until it is idle with an empty composer (the `? for shortcuts` hint visible).
2. Run `/roundup:roundup direct` and send a follow-up to that Codex session only.

**What you should see:** The outcome is `done` with delivery "typed", and Codex answers the follow-up.

**If you see something else:** "prompt could not be checked" means the Codex screen was scrolled back or a popup was open; return it to the empty composer and retry.

**Result:**

### Step 8 of 9: Strict mode stops at the start (US2)

**Why this step:** Without Corgi support, a strict run must not gather or change anything.

**Do:**

1. Run `/roundup:roundup strict`.

**What you should see:** The review stops before gathering, says strict mode is not supported by the installed Corgi and names tals/corgi#199, then shows the (empty) closing report.

**If you see something else:** Any overview or proposed action means strict mode ran without its guarantee.

**Result:**

### Step 9 of 9: Both options together are rejected (US2)

**Why this step:** A run has exactly one delivery mode.

**Do:**

1. Run `/roundup:roundup direct strict`.

**What you should see:** A usage message before gathering, then the closing report; nothing gathered or changed.

**If you see something else:** A started review means the argument check is missing.

**Result:**

## Not covered here

- A successful strict-mode delivery: it needs the Corgi option requested in tals/corgi#199, which does not exist yet. Covered offline against a stub (Step 1).
- The remaining check-to-type race (the agent starting work in the instant before typing) cannot be produced on purpose.

## Coverage

- **US1** (direct typing): Steps 1, 3, 5, 6 and 7.
- **US2** (strict): Steps 1, 2, 8 and 9; successful strict delivery only offline.
- **US3** (reporting): Steps 4 and 5.

## Results
