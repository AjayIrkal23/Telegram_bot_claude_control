# `vpc/root/`: the root service

`vpc-root` decides who may reach this PC and runs what needs root. `context.py` joins its parts in `Core`; `ops.py` is the socket (agent and root),
`admin.py` what `vpc` and the setup ask over it, `auth/` the ways in and the other PCs, `verbs/` and `areas/` the actions. The messages stand in
contracts 8, 16, 25 and 27.

## Traps

- **A new key of `state.json` has to stand in `store.STATE`** with a value of its kind, or `_like` drops it at the next start without a word.
- **`Config.reload` replaces every attribute of the one `Config` object.** Whatever was built from a value (the `BotApi` of the notices, `key.host`,
  `audit.pc`) has to be built again in `admin._reload`.
- **Only vpc-root names another PC.** A name in a message comes from its own list, never from what the agent sends (`Notices.locked`).
- **A message of the chat is in `state.json` until Telegram has it** (`chatkept.py`; `Notices._put` without a box). The question about a browser is
  not: it changes in place and ends with its request. It waits for the first try of what was said before it, never for a retry.
- **A button `vpc:` is answered by our bot alone.** While `setup.json` says `staging` or `bot_back`, or the unit `claude-rc-bot.service` is
  missing or does not run `/opt/vpc`, the bot of before reads the chat: such buttons leave a message as it goes out (`Notices.leaving`), and
  `sayings.AT_THE_PC` needs words for each new kind. Every send goes through it. In test mode no unit is read (`Notices.bot_unit`).
- **Anybody can send a `join`.** A stranger gets `join_no` without a `mac` and nothing is written for it. The answer to a move never touches a joining
  that is under way (`auth/moving.py`).
- **An unlock that ran out is not a lock** (`ran_out`): running transfers and unused `/up/` addresses go on. Every lock that somebody asked for cuts
  them, and so does the end of the right to look (reason `login`). The addresses live on without a page, so `Sessions.look_ended` names a device that no
  page of hears it (`revoked`), once until its next page.
- **A root upload belongs to its connection**: its ticket is of the session, so it ends when the page's link breaks (a phone with its screen off), also
  under the idle lock, and goes on after the next unlock. Kept so.
- **The setup is not `vpc.install` on an installed PC**: the release puts it at `/opt/vpc/install`. Import it through `clilinks._setup`;
  `test_root_core_installed.py` runs the command from that layout.
