# Docketrun Assist: the visual rules of "Workbench"

They replace `design/DESIGN-APP.md` and section 1 of `spec/ui-shell.md`. The values are in `tokens.css` and `code.css`, the finished pages in `pages/w-*.html`
(open them with a double click; `-light` is the light one), the pictures in `shots/w/`. Section 12 is for the builder of the core.

## 1. The idea

A quiet bench of graphite on which the two PCs lie side by side. **What he looks at is bright, what he looks for is where it always is, the rest is quiet.**

1. Each page has one thing that comes first: a picture, a name or one sentence of 22 px. Then the rows. Then the grey.
2. Order comes from alignment, distance and weight. A line stands only where two different things meet: two tiles, the page and the line of state.
3. The interface has no colour. Colour is a message, and there are two: `--warn` "this needs you", `--danger` "root" and "cannot be undone".
4. Glass is a layer, never a decoration. What lies above something lets it shine through; what lies on the page is not glass.
5. One figure answers one question. A curve only where the course says something: CPU and network over ten minutes, nothing else.

## 2. Colour

| Token | Light | Dark | For |
|---|---|---|---|
| `--page` | `#f6f6f7` | `#17181a` | the ground of every page, the same on both PCs |
| `--text` | `#191a1c` | `#ebecee` | text, the main button, a switch that is on, the filled part of a bar |
| `--hint` | `#54575c` | `#a0a4a9` | second lines, titles of groups, values beside a name |
| `--sep` | `#dedfe1` | `#2e3033` | the few lines |
| `--warn` | `#8a5200` | `#e2b469` | the text of what needs him, nothing else |
| `--danger` | `#b3261e` | `#f2948b` | the word "root", the edge of a button that is held |
| `--link` | `#2e50a0` | `#a9c0f5` | links in a text; focus is drawn in `--text` |

The ground is not flat: a grey, blurred copy of the PC's last picture lies below it at 8 % (light 2.5 %), so that the glass has something to stand before. It
never carries a hue. A disk at 98 % is written like every other value; that it needs him stands once, in "Needs you".

Measured with `src/contrast.py` on the painted pages, 2 % of the pixels behind a text left out: no text that is to be read lies below 4.5:1, light or dark, at 390 x 844, 360 x 640 and
1440 x 900, and on the computer's pages at 768 x 1024 (all dark, Home also light). The lowest are 4.7 (terminal, light) and 4.8 (Settings on a computer, dark). What the script lists below that was looked at: the caret, a chosen tab that it compares with itself, and rows that lie half below the sheet of a change.

## 3. Which PC it is

Neither has a colour. Four things tell them apart, each of them enough:

| | mercy | girni |
|---|---|---|
| name, always in words beside the sign | mercy | girni |
| sign | a filled disc with M | an outlined square with G |
| its own picture | on Home and in every question that costs something | the same |
| a sentence | none | "Colleagues work on girni." in every question that costs something |

In a list of both PCs the name stands before the path in `--hint` (`mercy ~/assist`), without a sign. **Where a mistake costs something** (restart, shut down, root,
delete, Keep, unlock) the name stands in the question and on the button: "Restart girni?", "Hold to restart girni", "Keep on mercy", "Open root on girni". A button
that says only "Restart" or "Delete" does not exist. `shots/w/proof.jpg` shows the same question for both, also small and blurred.

## 4. Type

Two faces. **Hanken Grotesk** for everything that is read (its figures are all equally wide). **Iosevka** for the terminal, code, paths and columns of figures: it is
half an em wide, so a phone shows 60 signs in a line where others show 51. Its zero has a slash only in terminal and code (`--term`), as he wished; `--mono` has a plain one.

| Size | Weight | For |
|---|---|---|
| 22 / 28 | 600, -0.01em | the one thing that comes first: "147 updates", "Restart girni?", the name of a PC on the computer's Home |
| 17 / 20 | 600 | name of a PC, a file, a folder in a header |
| 15 / 20 | 400; 500 for buttons and names in a list; 600 for what is current | rows |
| 13 / 20 | 400 | titles of groups, second lines, the line of state, the tab bar |

Terminal on the phone 12 (`--term-size`; the app takes whole pixels, the drafts show 12.4), code 13 / 20; on the computer 14 and 14 / 20. A field that is typed in has 16. No capitals, no letter spacing, no third weight on a line.

## 5. Measures

- Everything sits on 4 px. Edge of a phone 16, between two columns 16, between groups 20; on a computer 24, 32 and 28.
- Rows of a kind have one height: 40 on Home, 44 in lists on a phone, 36 on a computer. No line between rows.
- `--corner` 8 for what is pressed, `--corner-card` 12 for what lies: picture, bar, sheet, plate. Nothing else is round but the switch, the thumb of a slider and mercy's disc.
- Buttons 44 high on a phone, 32 on a computer. Switches are 36 x 20 with a target of 44.
- Up to 1000 px wide (a tablet upright, half a window) one thing stands at a time: search is only its icon, a panel or list at the side opens as a sheet, editor and terminal lie one above the other, on Home the third column goes below the PCs, and Settings has its four groups in one list. The rules
  stand at the end of `src/w-desk.css`.
- Values stand at the right edge of their column, and the columns of both PCs share their edges: on Home a figure of mercy ends below mercy's picture.

## 6. Glass

| Layer | Token | Blur | Where |
|---|---|---|---|
| card | `--card-ground` | none | plate of the mouse area; lies on the page |
| bar | `--bar-*` | 8 px | search on Home, tab bar, transfer panel, selected files, find, menus |
| sheet | `--sheet-*` | 9 px | unlock, questions, a change that waits for Keep |
| over a picture | `--over-*` | 8 px | "Screen" on the pictures of Home, the line above the live picture, the small map |

- What lies below has to be seen as a soft shape, in its own colours. The light edge on top (`-edge`) is part of the layer; a layer without it looks like a grey box.
- Text on a bar or sheet is `--text`, or `--hint` on a bar only; a second line on a sheet is `--text` at 78 %. On `--over-*` it is `--text` only: 72 % keeps 4.5:1 even over a white window.
- At most two blurred layers on a phone at once. Over the live picture only bars up to 44 px high and the map; while the edge is dragged their blur is off.
- `solid.css` and `data-slow` put the `-solid` values in place: the same edges, no blur. Order and size stay.

## 7. Parts

- **Button**: `--button-ground` and `--button-edge`: by day a white key with an edge, at night a lighter patch. One main button on a page (`--text` filled), at its place, not wider than its column.
- **Row**: name left, value right in `--hint`. No icon, no arrow: every row of a list opens. Selected rows join to one patch in `--soft`.
- **Icons**: Tabler, outline, 20 px, line 1.6, `--hint`. Only for what has no word beside it (back, search, lock, activity, add, more, find, close, pause, full screen) and to tell a folder from a file.
- **Bar**: 2 px, `--text` on `--unlit`. For a transfer, a job, a change that goes back. Never a coloured row behind a text.
- **Course**: 1.25 px in `--text` on a line, no fill, no end point, always 0 to 100 % so that both PCs can be compared. Beside the title in words what matters: "highest 37 %".
- **Tab bar**: five words of 13 px, no icons, the current one in `--text` 600.
- **Switch**: on is `--text`, off is `--switch-off`. **Segments**: the chosen one is `--chosen-*`.
- **Edge that moves**: a line of 1 px and a grip of 36 x 4, target 44; while it is dragged the line is 2 px in `--text`.

## 8. Terminal and code

`code.css` holds 21 colours for the terminal and 11 for code, light and dark, and `--term-size`. Few hues of equal lightness: blue for keywords, green for text, sand for numbers, teal for types; names of functions
stay in the colour of the text. All stand at 4.5:1 or better on `--term-ground`, but for `--term-black` at night, which programs use as a ground. On a selected line the text has 9 or more, comments and line numbers 3.7 to 4.2.

- **Keys on the phone**: one sign for each key, eight side by side, 48 px each: `esc tab ctrl alt ← ↓ ↑ →`; one swipe on: `| / ~ - _ * home end`; then `pgup pgdn ins del F1…`. In the editor the first page is
  `tab { } ( ) [ ] =`. No boxes. A latched key is filled with `--text`; tapped twice it stays and gets a line below its word. The small double line under the row shows the page.
- The terminal shows whole lines only: what does not fit leaves at the top. 8 px at the sides, nothing above.
- Tabs are words. A root terminal is the word itself in `--danger`; inside, the header says "root on girni".
- Editor: number, a 2 px mark in green for a changed line, the current line in `--softer`. A long line breaks and hangs by four signs. Find lies as glass over the code.
- On a computer: list, editor, terminals. Tiles meet at a line whose grip can be drawn; the last widths are kept.

## 9. Words

Short, exact, in the words of the thing: "2 of 4 files on girni", "4 min left", "Locks in 27 min". No sentence that explains what is seen. "One finger moves, two scroll" stands on the plate once, until the first
movement. No full stop after a label. A button says what happens: "Copy to girni", "Off for 15 minutes".

## 10. Danger and states

| | How it looks |
|---|---|
| Question | a sheet: sign, question of 22 px, the picture of that PC; what stops, as rows; one sentence; the button that is held; Cancel, as large |
| Held button | edge in `--danger`, text in `--text`, fills with 26 % `--danger` for 1.2 s |
| Unlock | sign and "Unlock mercy", a dot for each digit typed (nothing tells how long the PIN is), digits of 22 px without boxes, fingerprint |
| Change that goes back | a sheet above every page: "mercy is on Home 5G now", the seconds, a bar that runs out, "Go back", "Keep on mercy" |
| Loading | after 150 ms bars in the shape of the result, in `--soft`, still |
| Does not answer | "girni does not answer", since when; the button that helps; the last values in `--hint` under "Load at 14:21" |
| Empty | what is missing in 17 px, one short sentence, one button |
| No page at all | the switch of the logo in its off position, "mercy does not answer", Try again, Open girni |
| What a PC lacks | the row stays, in `--hint`, with the reason as its value: "Hotspot, Needs a cable" |

## 11. Motion and vibration

Press 80 ms, switch 160, sheet and page 240, exit 180, `--ease`. A sheet comes from below by 16 px with its blur; nothing else moves by itself, figures never. The edge follows the finger without a delay.
Reduced motion: only fading. Vibration as in the table of `design/DESIGN-APP.md` 7, which stays; no sounds.

## 12. Steps for the builder of the core

Every name of the core's `tokens.css` is in the new one with the same meaning, and its two dark blocks are equal, as `look.test.ts` asks. Steps 1 and 2 were tried in a copy of the core on 23 December 2026 (without the change in `emulator.ts`): it builds, `look.test.ts` passes, and Home looks right
in both themes, but for the coloured signs of step 4. No other test of the core was run with them. New names: `--button-*`, `--chosen-*`, `--over-*`, `--warn`, `--trace*`, `--grain-picture`.

1. **Files.** `tokens.css` replaces `src/styles/tokens.css`; `code.css` goes beside it and is imported after it. `assets/trace.webp` and `assets/grain.png` go to `public/icons/`. In a later step `--trace-picture` can be the
   last frame of the PC, blurred on a canvas of 48 px. An address inside a variable counts from the file that uses it: both have to start with `/`.
2. **Fonts.** `fonts.css` replaces `src/styles/fonts.css`; the files that it names go from `assets/fonts/` to `src/styles/fonts/`. Cascadia, Atkinson and `scripts/zero.py` go. In `emulator.ts` the text that
   loads the fonts gets two more signs, `'M─│█●⎿'`: a browser loads a face with a `unicode-range` only for a sign that lies in it, and xterm.js would keep the first drawing. The order in `--term` stays as it is.
3. **`sizes.css`.** `--size-tab` 0.8125rem, `--bar` 48px, `--head` 48px, `--pill` 12px. `solid.css` also sets `--over-ground` to `--bar-solid` and `--over-blur` to `none`.
4. **`PcBadge.tsx`, `pc.module.css`.** No inline colours: `circle` is `--text` with a letter in `--page`; `square` is `--soft` with an inner line of 1.5 px and a letter in `--text`. The `line` of `pcs.json` is read in four files, and all four stop: `PcBadge.tsx` (`pcColors`), `Shell.tsx`, `theme.ts` and
   `act/ChangeBar.tsx`, whose bar becomes the sheet of section 10 with "Keep on mercy". `Lamp` goes; that a PC does not answer is said in words.
5. **`theme.ts`.** Telegram's header and `theme-color` get `--page` on every page, no tint of a PC. Manifest: `background_color` and `theme_color` `#17181a`; `index.html`: `#f6f6f7` and `#17181a`.
6. **Shell.** The line along the page (`.main[data-pc]::before`) goes. From 600 px one line of 48 px on top takes the place of rail and sidebar: logo, Home, mercy, girni, the five parts, search, Activity, Lock; below it on computers the line of
   state of 28 px. `TabBar`: words only, `--bar-*`, over the whole width with 12 px corners on top; search moves into the header beside the sign of the other PC.
7. **`button.module.css`.** Ground and edge from `--button-*`, weight 500; the main one 600. `aria-pressed` as the chosen segment. The held button: text in `--text`.
8. **`figures.module.css`, `Figures.tsx`.** `Meter` becomes the bar of 2 px. `Spark` stays only for CPU and network on Overview and on the computer's Home. `Tile` becomes a row of a table.
9. **Home.** `pages/w-home-phone.html`: pictures of both PCs side by side with "Screen" on them, name, Terminal and Files, then Needs you, Load, Terminals. The picture is the last frame that this device has seen (at most 640 px wide, kept only while
   the PC is unlocked); without one the place shows the sign on `--soft`.
10. **`AskSheet`.** Sign, question, picture; the texts of the registry carry the name of the PC in the question and in the button (`contracts.md` 10.1). girni's sentence comes from `shared`.
11. **Areas.** Screen: when the picture is larger than its width, it runs up to the edge of the phone and the header lies on it (`--over-*`). Terminal: keys of section 8. Files: rows of 44 with size and date in `--mono`, one panel for the transfer above the tabs; on a
    computer both PCs side by side.
12. **Signs.** `signs/*-192.png` replace `mercy-192`, `girni-192`, `screen-192` and `terminal-192` in `public/icons/`. The app's icon, favicon and badge stay. The pictures for the installing dialog (`public/icons/shots`) are to be taken anew.

## 13. What the owner said

- 23 December 2026, on the first theme: "it feels very non-professional, and I don't like the theme." "make the UI transparent." "very bad and very weak for coding."
- 23 December 2026, on three directions: "Workbench but more neat and proepr non ai slop". Reason for one graphite without a hue, lines only between areas, two colours that mean something, one sign for each key.
- 23 December 2026: "I can drag up and down the mouse area [...] selecting the edges to make it adjustable". Reason for the edge, its default right below the picture, and the picture that comes closer.
- 23 December 2026: a zero without a slash outside terminal and paths.
