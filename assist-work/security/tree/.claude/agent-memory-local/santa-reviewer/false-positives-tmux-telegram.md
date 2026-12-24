---
name: false-positives-tmux-telegram
description: Dismissed review candidates in the Telegram claude-rc bot (tmux pane scraping, trust prompt, Telegram 4096 limit, account-switch quoting) and why they are safe
metadata:
  type: project
---

Patterns already triaged as safe (review of 2026-10-08, trust-prompt auto-answer):

- `wait_for_url` answering `y` only when `TRUST_PROMPT_RE` (`^Trust .+\? \[y/N\]\s*$`) matches the LAST non-blank captured line: safe vs the resumed TUI because claude's TUI prefixes/indents every history line (`> `, `⏺`, `⎿`, 2-space continuation), so no col-0 `Trust` line; a dead pane's last line is tmux's `Pane is dead (...)`; cooked-mode echo turns the answered line into `...[y/N] y`, so no double answer.
- Telegram 4096 limit on `start_and_report` messages: `tail[-3000:]` / `[-3500:]` is sliced BEFORE `html.escape`, and Telegram counts text after entity parsing, so worst case is ~3.8k chars.
- Removal of the old "Workspace not trusted" retry loop only loses claude < 2.1.294 combined with a trust-key clobber race.

Account switch (`account.py`, review of 2026-10-31):

- Email/code injection: `shlex.quote` inside `sh -c`, then `in_login_shell`'s `shlex.join`, then one argv to tmux (always ends in `'`, so no trailing-`;` split; tmux does not format-expand the new-session shell command). Probed on a scratch socket with `'$(…)`…`#(…);` in the email and `-…##…` as the code: both arrive literally, nothing ran.
- `claude` inside `sh -c` resolves via the PATH the zsh rc files export (`~/.claude/bin/claude` oomguard wrapper, which execs the real binary untouched for the `auth` subcommand).
- `claude auth login` (2.1.316) is plain `process.stdout.write` + node readline (no Ink): the link soft-wraps, so `capture-pane -J` rejoins it at the default 80 cols. The readline handler does `line.trim().split("#")`; a code without `#` prints "Invalid code…" and keeps waiting (pending, not failed). `claude auth status --text` exits 0 when logged in. `V(...)` after save only warns (exit 0).
- `auth-login` never matches `rc-*`, so `list_sessions` / `stop_all` / ExecStop never touch it.

**Why:** these took a full BREAKER pass to clear; re-deriving them each review wastes time.
**How to apply:** if a later diff changes the regex anchor, `capture-pane -J`, the slice-before-escape order, the pane width, the quoting layers in `account.start`, or the claude version's auth-login prompt, re-triage instead of reusing this. Verify `sessions.wait_for_url` / `bot.start_and_report` / `account.start` still look like this before citing.

Related: [[santa-review-telegram-bot]]
