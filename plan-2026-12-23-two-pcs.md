# One bot, two PCs

**Replaced.** No PC leads another any more and none goes over ssh: see `CLAUDE.md` (one listener, the list of PCs on the bot).

**Goal.** `/start` checks both PCs and shows one card for each PC that is online. A tap on a card chooses the PC, and every action of the bot
(projects, new session, resume, sessions, output, stop, account) then works on that PC. The PCs are called **mercy** (this one) and **girni**
(`docketrun@192.168.29.133`). The bot also answers when one of them is switched off.

**Out of scope.** Face Guard on girni (it has none), power or service control of a PC, more than one PC standing by.

## Decisions

- Telegram gives the messages of one bot to one listener only. mercy listens and leads. Every 10 seconds it touches a file on girni; girni listens
  only while that file is older than 35 seconds. So girni needs no access to mercy, and mercy's changing address does not matter.
- mercy reaches girni through ssh with the key that already works. No new port, no new service, no new password. The code runs there as
  `python agent.py`: one request as JSON on stdin, one answer on stdout, and only a fixed list of actions.
- Every button carries its PC. A button of an older message can never act on the other PC.
- Both PCs run the same code from the same folder below the home folder. `deploy.sh` brings girni to the state of this folder.

## Parts

| Part | Files | Proof |
|---|---|---|
| Actions of one PC | `agent.py` | tests with real tmux |
| The PCs, and the way to them | `pcs.py` | test through a stand-in for ssh, then the real girni |
| Who listens | `lead.py` | tests of both roles; then mercy's bot stopped, girni has to take over and give back |
| Chat | `bot.py`, `ui.py`, `account_ui.py`, `guard_ui.py` | the old tests, and new ones for cards, choice and buttons of the other PC |
| girni | `deploy.sh`, unit, `.env`, tmux, Claude Code, agentic-mercy | `/start` data of both PCs, a session started and stopped there |

The login on girni is the owner's: the card offers it while nobody is logged in there.
