# The chat: what the new look changes

It replaces `design/chat.md`. The repository's `DESIGN.md` (one panel, few words, no emoji) stays, and so do the pictures of the bot, its name "Docketrun Assist" and "Assist" on
the menu button: the logo has not changed.

## What changes

1. **No colour belongs to a PC any more.** The chat never had one, so nothing has to be taken out. Which PC it is, is said by its name, always first on the first line.
2. **The symbol keeps the shape of the sign**: round for mercy, square for girni. This is a proposal, `views.py` writes `●` and `○` for both today.

   | State | mercy | girni |
   |---|---|---|
   | on, running | ● | ■ |
   | off, none | ○ | □ |
   | working | ◐ | ◧ |

   One function `lamp(pc, state)` in `views.py` takes the shape from the PC's entry in `pcs.json`. ✓, ✕, ‹, › and ↻ stay for both, because they speak about an action.
3. **A button that costs something names the PC**, as in the app: `Lock everything on both PCs`, `Turn Assist off on mercy`, `Remove from girni`. A question about girni says once
   "Colleagues work on girni." (`shared` in `pcs.json`).
4. **The same words as in the app**: Needs you, Load, Terminals, Transfer, Activity; "2 of 4 files on girni", "4 min left".

## What stays

- Blue is the one next step of a page, green "ready to open", red only behind the second tap. Telegram offers no other colours, and none of them says which PC it is.
- The bars of `/status` in `pre` (`█` and `░`): there is no finer bar in text.
- Order on the page of a PC: `Open mercy`, then `Screen` and `Terminal`, then `Status`; the last row `‹ PCs` and `↻ Refresh`.
- Notifications of the app and messages of the chat say the same sentence and begin with the name of the PC. The picture of a notification is the new sign (`signs/mercy-192.png`, `signs/girni-192.png`).

```
■ girni › Status
■ Assist on
CPU     ███░░░░░░░  34 %
Memory  ██████░░░░  57 %
Disk    ██████████  9 GB left, needs you
```
