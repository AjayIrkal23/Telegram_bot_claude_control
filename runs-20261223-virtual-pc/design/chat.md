# The chat: what carries over from the logo and the app

It adds to the repository's `DESIGN.md` (one panel, few words, no emoji) and changes one of its rules: the symbols.

## Picture and name

- Picture of the bot: `logo/final/telegram-640.png`. Telegram cuts it round; the mark stays clear of the edge. The bot can set it with
  `setMyProfilePhoto` (Bot API 9.4), or he does it in BotFather with `/setuserpic`.
- Picture above "What can this bot do?": `logo/final/telegram-about.png`, 640 x 360, set in BotFather.
- Name: "Docketrun Assist"; on the menu button "Assist".

## Round is mercy, square is girni, also in text

| State | mercy | girni |
|---|---|---|
| on, running | ● | ■ |
| off, none | ○ | □ |
| working | ◐ | ◧ |

- The symbol stands before the name on the first line and on the buttons of the first page: `● mercy`, `■ girni`. All other lines of a page of girni
  use its squares too (`□ not logged in`).
- ✓ and ✕ stay for both: they speak about an action and not about a PC. ‹, › and ↻ stay.
- The coloured emoji of the first draft (violet circle, orange square) stay out: every phone draws them differently, and they look like a toy beside the text.
- For the code: one function `lamp(pc, state)` in `views.py` that takes the shape from the PC's entry, so that no page writes a symbol by hand.

## Colours and buttons

Telegram gives a button only blue, green or red. Iris and saffron do not exist there, so shape and name say which PC it is, never the colour of a button.

- Blue is the next step, one on each page: `Open mercy` on the page of a PC.
- Green stays "ready to open", red stays behind the second tap.
- A button that acts carries the name of the PC, as in the app: `Open girni's page`, `Lock everything`.
- Order on the page of a PC: `Open mercy`, then `Screen` and `Terminal`, then `Status`. The last row is `‹ PCs` and `↻ Refresh`.

## Figures

The bars stay as they are (`█` and `░` in `pre`). Round and square lamps would be nicer, but phones draw ● and ○ in different widths, and the columns would no
longer stand in line.

```
■ girni › Status
■ Assist on, browser door open
CPU  ███░░░░░░░  34 %
RAM  ██████░░░░  71 of 125 GB
```

## Notifications of the app and messages of the chat

Both say the same sentence, and both begin with the name of the PC: as the title there, bold on the first line here.
