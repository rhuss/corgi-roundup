# Quickstart: validating delivery modes

## 1. Offline tests

```bash
make test
```

Expected: all 001 tests unchanged and passing (SC-003), plus new tests for every direct-mode guard, the post-send check, text shaping, strict mode with a stub `corgi` that does and does not support `--no-type`, and the overview mode line (SC-001, SC-002).

## 2. Mode check

```bash
roundup/scripts/roundup mode-check --mode strict; echo "exit=$?"
```

Expected until tals/corgi#199 lands: `exit=5` and the message naming the issue.

## 3. Live direct-mode follow-up (manual)

1. Open a throwaway Claude Code session in a Corgi pane and ask it a question; wait until it is idle with an empty prompt.
2. Run `/roundup:roundup direct`, skip the close batch, send only that session's follow-up.
3. Expected: the overview says direct mode; the confirmation warns that the text is typed with full user authority; the session receives the text as a normal user turn with no cross-session preamble (SC-004); the closing report shows "typed".
4. Repeat with a Codex session: reported `done`, delivery typed (SC-005).
5. Type a draft (without Enter) into a throwaway session's prompt, run a direct follow-up for it: expected `skipped` "draft in the prompt", and the draft is untouched.
