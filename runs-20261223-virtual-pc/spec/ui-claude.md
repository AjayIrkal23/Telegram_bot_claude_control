# Claude in the app

Part of [SPEC.md](SPEC.md). Package P14. Contracts: [contracts.md](contracts.md) 21, 10.3 (Claude and GitHub), 10.4 (`claude`, `claude_session`), 12, 17.

He wants "in that same URL all the same options as available in Telegram". What the chat does with Claude, the app does too, for each PC, in Telegram's window and in the
installed app alike. The work is done by the bot's own functions, so both always show the same sessions.

| In the chat | In the app |
|---|---|
| choose a PC, its card | Home, Overview (P6, P9) |
| Projects with search, New session, Resume a chat, Claude at ~ | this page |
| Sessions: link, output, stop | this page, and as a terminal (P8) |
| Claude login, GitHub login | this page |
| Face Guard: state, lock, unlock | the page Face Guard (P11, complete; the topic `guard` also carries the camera and the faces). This package builds nothing for it. The alerts of Face Guard with their pictures and "Is this you?" stay in the chat, because its own service sends them there |
| Status, speed test, Paired devices, Lock everything, Turn off | Overview, Speed, Paired devices, This app (P9, P10, P6) |
| Files in the chat | Files (P8, P15) |

## 1. Where it is

Page `claude`, group System, first in the list, title **Claude**. Ways there: Overview has the tile "Claude · 2 running" (P9) and a quick part (order 5, not on Home); the card on Home
has "Claude" under "⋯" (P6); search finds "Claude", "Projects", "Claude login", "GitHub login".

```
(M) mercy  Claude                                     [search a project]
Running
 ● GO_UDP            since 09:12                [Open in Claude]  ›
 ● Home folder       since 07:40                [Open in Claude]  ›
 ○ RLIPL             ended                                [Clear]
Projects                                        61 folders
 Home folder                                                      ›
 Backend_KP   ›      Channel-JSW-Live   ›       two in a row where names are short
Logins
 Claude     ajay… (Max)                                           ›
 GitHub     AjayIrkal23                                           ›
```

Before the unlock the page shows its three headings and "Unlock to see your projects and sessions." Wide: list on the left, detail on the right.

## 2. A project

Its name, the folder in small type, **[Code]** (`go([pc, 'files', 'code', folder])`, ui-code.md; the editor and a terminal of this project); a session that runs, with its buttons; else **[New session]** (blue) and "Past chats", newest first (title, how long ago), a tap resumes.

- After the tap: "Starting Claude in GO_UDP… 6 s" with the job behind it, so leaving the page loses nothing; the page finds it again through `jobs`.
- Ready: "Running." and **[Open in Claude]**, which opens the link in the Claude app or the browser. Reused: "It was running already." When a chat was to be resumed there:
  "One session at a time in a folder. Stop it first to resume another chat."
- No link after half a minute: "Running, but no link yet." with the last lines of its screen and [Look again].
- Ended at once: "Claude ended while it was starting." with the last lines and [Try again].

## 3. A session

Running since, [Open in Claude], **[Open as a terminal]** (`go([pc, 'terminal', 'c' + key])`), **Last output** (monospaced, wide lines scroll inside their box, follows while it is on view), **[Stop]**. Stop
asks, then says "Stopping… it can take a minute." and goes on when he leaves. When it has gone meanwhile: "This session has ended." and back to the list.

## 4. The logins

**Claude**: who is logged in, with the plan. [Another account]: a field for the address; the question of the registry; then three steps on one page: 1 [Open the sign-in page] (outside the app; "in
a private tab if that browser has another account"), 2 "Log in as x@y with the code that Claude mails you, then tap Authorize", 3 a field for the code of that page, with [Paste].
Right: "Logged in." and, when sessions run with the old account, "3 sessions still use the old account. [Stop them]". Wrong form of the code: "That is not the code from the page."; still
busy: "Claude is still busy with it. Send the code again."; failed: "That did not work. Nothing was changed." with the last lines and [Start again]; `gone`: "Another login took its place."
A reload keeps the step and the address (session storage), never the code.

**GitHub**: who is logged in, "nobody", or "GitHub did not answer". [Log in anew]: the code in large type with [Copy], [Open GitHub], "It runs out in 15 minutes. This page changes when
you have entered it."; then "Logged in as …", "The code ran out." with [New code], or "That did not work." with the last lines.

girni says above both: "Everybody who works on girni with this login uses these accounts."

## 5. Tests and done-when

- PC side (`test_claude_*.py`, tmux on a private socket, a fake `claude` and a fake `gh` as `test_core.py` of the bot has them): each action and topic in the shape of the contract; a project
  name with a space, `;`, `#(x)` and `../x`; a chat id that is not on the list is refused; two starts at once give one session; the argv of the three that may start tmux begins
  with `systemd-run --user --scope`, the others not; the session is there after the agent's process has ended, and `python agent.py` with `running` lists it; the environment of the program
  holds nothing but what 21 names; the code of a login stands in no audit line; an error of the bot's program arrives as one sentence.
- Web (`check.sh claude`): every state above from a fixture, the two logins from the first tap to the end, girni's sentence, the link opens outside, a search with no hit.
- `fit.mjs claude` (ui-shell.md 2.1) without a finding.
