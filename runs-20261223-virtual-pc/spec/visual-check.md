# The visual check: every control pressed, every picture looked at

Part of [SPEC.md](SPEC.md). Package P22 (list, presses, pictures, sheets), then rounds that the lead runs. His words (23 December, 13:59): "whole visual QA for all the features, each and every feature button … each and every button, input,
page, section, component, everything to be tested by visual QA, and it should be perfectly mobile responsive and web responsive and Telegram bot responsive".

Three things together: a list that no person writes, so nothing can be forgotten; a real press or a real entry for each line of it, with a picture before and after; and somebody who looks at each picture and says what he sees. What `fit.mjs` measures (cut off, covered, too small)
goes on being measured; here an eye judges what no rule finds. Whether a press really changes the PC is proven by the table of [test-machines.md](test-machines.md); here the PCs are the fake ones of `scripts/stage.mjs`, which check signatures, seals and PINs.

## 1. The list, made by the test (`vpc/web/qa/`)

| What | Read from | Done when |
|---|---|---|
| **controls** | every property `on…` in `src/**/*.tsx`, found with the TypeScript parser (1,343 in 260 files on 23 December), and every `addEventListener` (63) | its function ran because of a press, a key, an entry or a drag of this test, with a sheet that has a verdict |
| **pages** | `registry.PAGES`, the pages inside a tab (contracts 17), the core's own (Home, connecting, login, search, This app, the offline page, both dialogs about a new version) | a picture of each state below, with a verdict |
| **states of a page** | filled, loading, empty, an error of its topic, offline, locked, the longest texts, the shared PC, the sheets that open on it | the same, or "not possible: <why>" in `states.mjs` |
| **components** | every function with a capital letter in `src/**/*.tsx` (407) | it stood in at least one picture |
| **the bot's pages and buttons** | every place in the bot's code that makes a button (81), every kind in `ROUTES`, every command, every message of `vpc/root/notices.py`, every question about files | shown and pressed, with a verdict |
| **notifications** | every kind of contracts 19.1 | the text as Android, Windows and iPhone show it, with a verdict |

**A line without a verdict fails the run.** A line can only be left out in `qa/exempt.json`, with a reason that somebody can check ("the picture of a drive that breaks while it loads: `onError`, tested in x.test.tsx"); the report prints all of them, and more than 3 in 100 fail the run.

**How a press is tied to its place in the code** (tried on 23 December in Chrome 159, on a small page: of four places it named the one that nobody had pressed): the build for this check uses React's development form with a JSX runtime of our own, `qa/runtime/`. It gets file, line and column of
every element, wraps each `on…` function once and writes down which one ran. The page itself stays as it is, no attribute and no element is added. A place is kept in the list as file, component, element, property and count within the component, not as a line number, so a repair above it does not make it a new
one. The shipped build has none of it; a test looks for `__qa` in `dist/`.

## 2. Pressing (`qa/press.mjs`)

For every scene of every area it opens the page anew, takes each control that can be seen, and does with it what he would do:

| Kind | What is done |
|---|---|
| button, row, link, tab | a tap (phone) or click (computer), once with Enter and once with Space; held buttons for their time, and let go too early |
| switch, choice, segmented | each value once, and back |
| field | the usual text, the longest one, nothing, one that is refused; pasted; the keyboard open on the phone |
| slider, edge that can be dragged | by finger or mouse to both ends and the middle, by the arrow keys |
| sheet, menu, popup | opened, closed by its button, by Escape, by a tap beside it, by a swipe where it has one, and by Back |
| lists | first, last and one in the middle; a long press where it does something; pulling, scrolling to the end |
| what is grey or absent | the reason is there and can be read |

The same function on many rows is pressed for the first, the last and each row that looks different. What a press cannot reach alone (a job that runs, a second PC that goes off, a half-written draft) has written steps in `qa/steps/<area>.mjs`; the first run names the places that need them.

**Checked by the machine at each press**: a function ran; something can be seen or was sent (a control that does neither is a fault, "dead control"); the fake PC got exactly the actions that belong to it, and none from a control that only looks; no line in the console; the focus can be seen when it is
moved with Tab, and goes back to where it was when a sheet closes.

## 3. Pictures and sheets (`qa/sheets.mjs`)

A picture is taken 400 ms after the last movement, with fixed time, names and figures, so that the same page gives the same picture. Pictures are put together on sheets of at most 1,560 px in either direction, in which every cell has a number.

| Sheet | Cells |
|---|---|
| a state on the phone | 390×844 light and dark, in Telegram and in the browser where they differ |
| a state on the computer | 1440×900 light and dark, one above the other |
| a state at the other sizes of ui-shell.md 2.1 | the other 13, light for one half of the states and dark for the other |
| controls | six on a sheet: the surroundings before, pressed or in focus, and after, with its name and what the fake PC got; when a new page comes, its picture is a state of its own |
| the bot | each page as Telegram draws it (`chat-ui/render.py` is the beginning of it, moved to `vpc/tests/chatlook/`), phone and desktop width, light and dark; the button that was pressed and the page after it |

About 1,300 sheets at the first time (calculated from 227 scenes, 1,343 places and 81 buttons; the first run counts them). **A verdict belongs to the picture itself** (SHA-256 of its pixels): the same picture is judged once, and after a repair only what looks different is looked at again.

## 4. Looking

`qa/batches.mjs` writes packs of 30 sheets. For each the lead starts one agent `qa-verifier`, at most six at once, with this brief:

> Look at each sheet of `<pack>` with Read, one after the other. The measure is `design2/DESIGN-APP.md` and ui-shell.md 2; the owner's words are "professional, very neat, no AI slop", "very, very perfectly mobile responsive". For every cell write one line into `<pack>.jsonl`:
> `{"cell", "reads", "verdict": "ok" | "fault", "what", "where", "weight": "blocks" | "wrong" | "small"}`. `reads`: the first words or the name of the control that you see in this cell, copied from the picture. Ask of each: would he know which PC this is and what to do next? Is anything cut off,
> overlapping, out of line, too close, unreadable, empty without a word, in the wrong place, in the wrong language of the design? Do before, pressed and after fit together, and does the text say what was sent? Does it look like the page before it? Do not guess what is outside the picture. "ok" means
> that you would show it to him.

So that looking is really looking:

- `reads` is compared with the text that the page had there. More than one wrong in a pack: the pack is looked at anew by another one.
- **Two sheets of each pack hold planted faults** (a text cut, a button over another, a colour below 4.5:1, a row out of line, "mercy" where girni is meant, an after-picture that belongs to another control), made by the tool in the picture. Whoever misses one has not looked: his pack goes to another one, and the
  report says so. Planted faults never reach the list of real ones.
- Everything with `blocks` or `wrong` is repaired. `small` is repaired too, or stands in the report with the reason.

## 5. In Telegram

- **The Mini App in its frames**: the stage with Telegram's own script, as `android`, `ios`, `tdesktop`, `weba` and `webk`, each with its colours light and dark, its safe areas, its size (the narrow window of Desktop and Web, and enlarged), its own back button and main button. Every page and state once in each.
- **The bot's pages**: `fakechat.py` drives the real handlers from `/start` and presses every button of every page that comes, with a PC that is on, off, without the app, without a login, shared, with nothing running and with fifty projects.
- **The real clients, without his account**: Telegram has a test environment that is wholly apart, with accounts of its own for developers (numbers `99966…`), a BotFather of its own and a signing key of its own for `init_data` (`40055058a4ee38156a06562e52eece92a771bcd8346a8c4615cb7376eddf72ec`; documented). There a
  test bot gets our menu button, and the app is opened in Telegram Web and in Telegram Desktop on a virtual screen against the stack of tests.md 2, whose test mode takes that key. That shows what no drawing shows: the real frame, the real keyboard of the chat, the real buttons. **Not tried yet, and only
  after his yes** (SPEC.md decision 18), because it signs up an account with an outside service. It holds nothing of his: the names of its PCs are made up.
- **On his phone**: one picture of each page of the bot and of the ten pages that he uses most, by hand (tests.md 4). Until then the report says that no real phone has been seen.

## 6. Repair, and again

1. P22 builds the tool, presses everything, repairs what the machine finds, and looks at the first two packs itself, to see that the brief works.
2. The lead starts the packs. Faults go back to the builder of P22, or to a new one: the smallest change, in the shared parts first.
3. `node qa/run.mjs --changed` presses and draws everything again, and hands out only the pictures that are new. This goes on until a run ends with no line without a verdict and no open fault.
4. **The same once more** after P19 and after the review rounds, because both change code, and before mercy is installed. Then with the installed app on mercy: every page in the real browser with the real figures, only looking, 390×844 and 1440×900.

`node qa/run.mjs` ends with 0 only then. Its result is `qa/out/index.html`: every line of the list, its sheet, its verdict, who gave it and when; the first line says how many controls, pages, states and buttons there are and how many have no verdict.

**Memory**: two windows of Chrome at most (0.6 GB each), one while others build (`VPC_AT_ONCE=1`), never beside a virtual machine. `qa/out/` is not committed.
