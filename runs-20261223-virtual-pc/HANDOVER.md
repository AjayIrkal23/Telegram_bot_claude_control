# Docketrun Assist: how to go on from another PC

Written on 24 December 2026, about 14:05. mercy has a broken processor and stands in a service centre. The owner ordered everything to be pushed to GitHub. This page is for the Claude session that goes on, on whatever PC.

## What this is

The owner's app to control his PCs (mercy, girni, later Windows PCs) from Telegram, a browser and an installed app. All his orders, word for word: `00-USER-PROMPT.md` (read it whole first). State: `01-STATE.md`, topmost block wins. Decisions: `03-DECISIONS.md` and `spec/SPEC.md` 13. What waits for him: `05-MORNING.md`.

## What has to be there

| What | Where it was on mercy | Needed for |
|---|---|---|
| The code: new app (`vpc/`), server in between (`front/`), the bot | `~/.cache/bot-next`, a clone of `Telegram_bot_claude_control` with uncommitted work | everything |
| This folder | `~/.claude/runs/20261223-virtual-pc` | orders, specification, reports, designs, open points |
| The overhaul of agentic-mercy | `~/.claude/runs/20261222-mercy-overhaul`, branch `live` in `~/.cache/live-next` (6.0.8, commit `5185ae8`, tested, not released) | second task |
| Memory | `~/.claude/projects/-home-mercy/memory` | how he works |
| Unpacked Xvfb for the X11 tests | `~/.cache/vpc-xvfb` | can be made again: package `xvfb`, unpacked |

The paths `/home/mercy/.cache/bot-next` and `/home/mercy/.claude/runs/20261223-virtual-pc` stand in the briefs, in `spec-run/PACKAGES.json` and in many reports. On another PC either put both at the same place or replace them.

Not in git and not to be put there: the bot's `.env`, `~/.claude/.env`, `~/.claude/keys/`, deployment keys. Copies of the deployment keys lie on girni since 23 December. The PIN of mercy is only there as a hash; he sets a new one anyway.

## To set it up

1. Clone `Telegram_bot_claude_control` (the snapshot of 24 December is marked as unfinished; do not deploy it: `agent.py` imports `vpc.common`, and nothing installs the app yet).
2. Bot: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`; app on the PC: `vpc/.venv` with Python 3.12 from `vpc/requirements.txt` and pytest 9.2.0; web: `cd vpc/web && npm ci --ignore-scripts`; Go for `front/` and `vpc/door/`.
3. Checks: `.venv/bin/python -m pytest -q test_*.py`; `vpc/.venv/bin/python -m pytest -q vpc/tests` in parts; `vpc/web/check.sh <area>`; `node scripts/fit.mjs <area>`; `go test ./...` in `front` and `vpc/door`. The rules for the machine stand at the end of `build-run/BRIEF.md`.

## Where the work stands

- Built: P0 to P11, P13 to P16, P20 (reports `build-run/P*.md`; first line of each is its state). Security review 1 passed; its repairs are in (`review/security-1.md`), the front's part (P1) was in work.
- In work when it was stopped: P0, P1, P2, P6 (the chosen look "Workbench" in the core), P7, P8, P14, P15, and the planner (`spec/adding-a-pc.md`: one listener for a bot, PCs without a common network). Each wrote into its report where it stopped.
- `review/OPEN-POINTS.md`: 85 points with an owner each. A row is closed only with proof.
- Then: second wave of open points (P3, P9, P10, P13, P16), P21 web login, P17 design pass, P12 installation and bot, security review 2, P22 visual check of every control, P18 and P19 test machines with the table of every function, release on mercy, girni (his yes), installers for Ubuntu (`.deb`) and Windows (`spec-windows/ORDERS.md`).
- The builders' conversations stay on mercy's disk. New ones start from `build-run/BRIEF.md`, the package's entry in `spec-run/PACKAGES.json` and its report; that is enough, they were written for it.

## Do not forget

- Production only on his word in the running task. On the Docketrun Coolify only the project `virtual-pc`; the front was never deployed.
- girni has colleagues and live programs: stop or restart nothing that is not ours. He said yes to installing the app there after it has proven itself on mercy.
- While mercy is off, girni's bot listens to Telegram alone and works. `/start` there shows girni only.
- mercy's hardware clock falls back to 2022 without power (empty battery): the new board or battery ends that; the app has to live with a wrong clock all the same.
