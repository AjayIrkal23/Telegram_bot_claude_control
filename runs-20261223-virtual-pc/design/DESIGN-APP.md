# Docketrun Assist: the visual rules

These rules replace section 1 of `spec/ui-shell.md` where they differ (section 11 says exactly where). The values are in `tokens.css`,
the finished pages in `pages/` (open them with a double click, `?theme=dark` for the dark one), the pictures in `shots/`, the logo in
`logo/final/`. `pages/parts.html` shows every part and every state; look there first when you build a screen that is not among the six.

## 1. The idea

**Round is mercy, square is girni.** The worst mistake in this app is to act on the wrong PC, and a colour alone is easy to overlook.
Therefore everything that he presses on mercy is round, and everything that he presses on girni is square: buttons, keys, switches, the
keypad for the PIN, the lamps of a meter, the frame of the live screen, the stop of the tab bar. He feels the difference before he reads.
It also works without colour, in the sun and in the corner of the eye.

**Paint says that the PC is there.** The levers of a signal box are painted all over in the colour of what they do. In the same way each
page, card and sheet of a PC has a head painted in its colour, with the mark, the name and the lock.

| The PC | Head | Mark |
|---|---|---|
| answers | painted | colours turned round (white with an iris M, black with a saffron G) |
| connecting | grey | painted |
| offline, not connected | grey | only its outline |

The logo is the same idea: a square and a circle make the D, and its hole is a switch that is on.

**What is quiet:** everything else. No coloured edges on cards, no gradients, no shadow under a card, no decoration, no second accent colour.
The company's blue appears only in the logo, on the page for installing and at the start, never on a button that acts on a PC.

## 2. Colour

Neutrals are the company's navy instead of grey. In Telegram they go on coming from Telegram's theme; the painted heads stay.

| Token | Light | Dark | For |
|---|---|---|---|
| `--page` | `#E8EDF6` | `#081024` | ground |
| `--card` | `#FFFFFF` | `#141F3D` | cards, sidebar, tab bar, sheets |
| `--text` | `#0B1A3F` | `#EEF2FB` | text; also the main button that belongs to no PC |
| `--hint` | `#4F5B7A` | `#A3AECB` | labels, second lines |
| `--sep` | `#D3DBEA` | `#26345B` | hairlines |
| `--link` | `#2E50A0` | `#A4BCFF` | links |
| `--danger` | `#B3261E` | `#FF8A80` | danger and errors only |
| mercy: fill, text on it, line | `#5B4BD6`, `#FFFFFF`, `#5141C4` | line `#A99BFF` | unchanged, from `config.json` |
| girni: fill, text on it, line | `#F29A1F`, `#1F1400`, `#9A5300` | line `#FFB454` | unchanged, from `config.json` |
| `--brand`, `--navy` | `#2E50A0`, `#0B1A3F` | the same | logo, installing, start |

`--fill` is for surfaces (head, main button, a switch that is on), `--line` for what is thin (icons, curves, lamps, text). Never text in
`--fill` on a card: saffron on white is not readable. `--tint` is a button of this PC that is not the main one, `--track` the unlit lamps.

Measured with `src/contrast.py`; text needs 4.5, shapes 3:

| Pair | Light | Dark |
|---|---|---|
| text on card, worst ground | 17.0, 12.4 | 14.5, 11.7 |
| hint on card, worst ground | 6.8, 4.9 | 7.3, 5.9 |
| link on card, worst ground | 7.6, 5.5 | 8.7, 7.0 |
| danger on card, worst ground | 6.5, 4.7 | 7.1, 5.7 |
| mercy: line on card, on its tint | 7.2, 6.0 | 6.8, 4.6 |
| girni: line on card, on its tint | 5.8, 4.9 | 9.2, 6.0 |
| lit against unlit lamp, mercy and girni | 5.1 and 4.2 | 4.5 and 5.7 |
| text and small text on the painted head | mercy 6.1, 4.8 | girni 8.1, 6.1 |
| terminal: weakest colour on its ground, on a raised key | 7.4, 6.2 | the same |

"Worst ground" is the darkest or lightest of card, page and a soft control. In Telegram `readable()` in the app goes on correcting its colours.

## 3. Type

Atkinson Hyperlegible Next for everything, its Mono for paths, addresses and ids, Cascadia Mono in the terminal. All three are free to ship
(SIL Open Font License, texts in `fonts/`). It stays because 1, l, I and 0, O never look alike, which matters for addresses and file names.

| Role | Size, weight |
|---|---|
| Name of a PC on a head | 24, 800, spacing -0.015em (30 on Home's cards on a computer) |
| Title of a page without a PC, verdict of the Overview | 26 to 28, 800, -0.02em |
| Figure | 26, 780, -0.02em (34 to 36 on a computer) |
| Title of a sheet or a section | 20, 800 |
| Row, button | 16, 650 for what is pressed, 400 for what is read |
| Label, second line | 14 |
| Note, legend | 13; 12 only in the tab bar |

Large figures use proportional digits. `tabular-nums` is only for columns, times and countdowns. No capitals for labels, no eyebrows, one
sentence per place. Values are in rem, so that his own font size counts; input text is never below 16 px (iPhones zoom in otherwise).

## 4. Shape, size, room, depth

| Token | neutral | mercy (`circle`) | girni (`square`) |
|---|---|---|---|
| `--corner`: button, field, key, chip, switch | 12 | 26 | 5 |
| `--corner-card`: card | 20 | 28 | 7 |
| `--radius-sheet` | 24 | 28 | 7 |
| `--corner-mark`: mark, knob, stop, end of a curve | 50 % | 50 % | 14 % |
| `--lamp-mask`: one lamp | round | round | square |

- A third PC gets a third shape in `tokens.css` (for example corners cut off), not a new colour alone.
- The live picture and the terminal cap the corner at 16 px, so that no content is cut off.
- Targets: 44 px at least, 52 for the main buttons on Home and in the tab bar, 56 for the big buttons at the bottom, 74 for the PIN.
- Rows: 56 px on the phone with two lines, 48 in a table, 36 to 38 in lists that are only read.
- Room: 12 px at the edge of a phone and between cards, 6 between buttons that belong together, 24 at the edge on a computer, 14 to 20 between cards.
- Depth: cards lie flat on the page. Only what lies over a page has a shadow (`--lift`): sheet, menu, toast.
- The painted head: 60 px on a phone, 72 on a computer, 88 on Home's cards there. It also paints the phone's status bar (`--safe-top`).

## 5. Icons

Tabler (MIT), outline 1.9 px, 20 to 24 px, in `--line` beside a label and in `--hint` in lists. The filled variant is only for the tab he is in.
An icon never stands for a word that is not obvious: alone are only search, back, close, more, lock and the keys of the terminal.

## 6. Meters and curves

- **Lamps** show a share: a row of lights lit from the left, one about every 11 px, 9 px high, round or square. The lamp at the end is lit in part, so
  the row is exact. Above 90 % the lamps take the danger colour. The number always stands beside it.
- **Curves** show the last 60 seconds: 2 px in `--line`, a wash of 12 % below, an end point in the shape of the PC, a hairline with its value at the
  upper edge when the chart is large. The second series (upload) is thinner and dotted. No animation; new data replaces the old once a second.
- Cores are 16 small columns, unlit in `--track`. No donuts, no dials, no second axis, no red and green.
- A transfer, a countdown and a job use the same lamps. A countdown runs backwards.

## 7. Motion, vibration, sound

- One moment: at the start the switch of the logo stands off and slides to on when the first PC has answered (420 ms, `pages/start.html`).
- Everything else answers a finger: press 80 ms, switch 160, sheet and page 240, exit 180. Numbers never move.
- Reduced motion: only fading. Weak phones (`data-slow`): nothing.
- Vibration on phones, in Telegram through `HapticFeedback`, in the installed app on Android through `navigator.vibrate` (iPhones have none):

| Moment | Telegram | `navigator.vibrate` |
|---|---|---|
| other PC, other tab | selection | 8 |
| switch, key, PIN digit | light | 10 |
| long press | medium | 18 |
| held button complete | heavy | 30 |
| done, change kept | success | 12, 60, 12 |
| change waits for Keep | warning | 24, 80, 24 |
| wrong PIN, refused | error | 30, 60, 30, 60, 30 |

- **Sound: none in the app.** The only sounds are the phone's own for a notification and the sound of the PC while he listens. Vibration is never the only sign.

## 8. Danger

Always four things together: the head of the PC, a striped edge below it, the list of what stops, and a button that is held for 1.2 s and fills
while he holds. Cancel stands below it, as large. Root is marked by the same stripes at the edge of a terminal or a folder and by the word
"root". A single dangerous row or button is an outline in the danger colour with an icon, never a filled red one. Red says nothing else in this app.

## 9. States

| State | Looks |
|---|---|
| Loading | after 150 ms grey bars in the shape of the result; no invented figures |
| Connecting | grey head, painted mark, "Connecting" |
| Offline | grey head, outline of the mark, "Offline since 01:40", last values in `--hint`; the one button that helps, or the sentence why there is none |
| Empty | the icon of the tab, one sentence, one button |
| Refused | head of the PC, "girni refused", the reason, the way that works as the main button |
| A change that can cut the line | what is new, "It goes back in 31 s", lamps that run out, Go back now and Keep on mercy |
| Lines | 48 px, one icon, one sentence, at most one button; they lie above the content and never cover it |
| Toast | navy, with a tick; an error is red, with a sign, and says what has not happened |
| No answer at all | `pages/offline.html`: the logo as a switch that is off |

## 10. The screens

- **Home**: two panels, each exactly half of what is left, within reach of the thumb; no scrolling at 390 x 844 and at 360 x 640. The large
  buttons are the three places, the small row below holds the switches. On a computer the last minute and "Lately" (the last lines of
  Activity) fill the height.
- **Overview**: what needs him is the headline. Then switches, then figures. A switch that is on is filled; sound is a slider that is itself the button.
- **Screen**: on the phone the picture stands on top and all the room below it is the trackpad, with Left, Drag and Right at the thumb. The monitors
  are a row of their own instead of a tool. Pinched, a small map shows where he is. On a computer the other monitors stand below as small pictures.
- **Terminal**: the output on ink in both themes, the line to type in and two rows of seven keys. A key that is latched is filled.
- **Files**: what is on its way lies above the folder it goes to, with one figure for all files and one line for each.
- **Unlock**: round keys open mercy, square keys open girni. What is typed lights lamp after lamp; nothing tells how long the PIN is.
- **Installing**: the company's blue, the real app as the picture, one button.
- **Notification**: the badge is the logo in white, the large picture is the mark of the PC, the title its name.

Widths as in ui-shell.md 2: below 600 the phone, 600 to 959 a rail of icons, from 960 the sidebar. New: Screen and Terminal keep the rail on a computer
too, because they need the room. In Files the date gives way below 1360 px.

## 11. What changes against ui-shell.md, section 1

| ui-shell.md | Now |
|---|---|
| line rail of 4 px on the left of everything that belongs to a PC | painted head; the rail stays only as the line with its stops in the sidebar |
| card radius 12, sheet 16 | by the shape of the PC: 28 or 7, neutral 20 and 24 |
| only the mark is round or square | everything that is pressed is |
| greys of iOS and Android in the browser | navy neutrals; contrast is measured |
| meter of 20 ticks | lamps in the shape of the PC, the last one lit in part |
| name 22/700, tile value 24/700 tabular | 24/800 and 26/780, proportional |
| filled dot, half disc, hollow ring for the state | the head and the mark say it; the dot stays only in the chat |
| a switch that is on: tinted | filled in the colour of the PC |
| striped edge on top of a sheet | below the painted head |

**Stays:** the colours and letters of both PCs, the fonts, Tabler, 44 px, the times of motion, no amber warnings, no green and red dots, no donuts, the frame around
the live screen, `document.title`, Telegram's neutrals in Telegram, the tint of Telegram's own header (14 and 24 %). That one stays a tint, because Telegram chooses
the colour of its title itself and may put white on saffron.

## 12. How the app takes it over

`tokens.css` has every name of the app's file and can replace it. `core-trial.patch` shows the rest on the state of 23 December, 08:46: 18 files, most of
them a few lines of CSS. It was built in a copy, and Home and one sheet were looked at in Telegram's and in the browser's colours, light and dark. After that
`tone` was added for a PC that is offline or connecting; that last step, the tab bar, the keypad and the switches were not seen in the app, and no type check ran.

1. `kit/PcBadge.tsx`: `<PcScope>` also sets `data-shape={pc.shape}`. This single attribute gives every button, field, card and sheet its shape.
   `<PcBadge>` gets `tone`: `fill`, `head` (colours turned round) or `outline`.
2. `card.module.css`, `header.module.css`, `sheet.module.css`: the painted head; the coloured edges (`::before` with `--rail`) go, also in `changeBar`,
   `connect`, `both`, `search` and the selected row in `rows`.
3. `kit/Figures.tsx`, `figures.module.css`: the meter is one element with `--v` and `--lamp-mask`. The curve gets its wash and its end point.
4. `shell.module.css`, `TabBar.tsx`: the tab bar lies on `--card` over the whole width, the current tab stands on a stop. `sidebar.module.css`: stops with
   `--corner-mark`, the current one filled.
5. `rows.module.css`, `quick.module.css`: track and knob with `--corner` and `--corner-mark`; what is on is `--fill`, its knob `--on-fill`.
6. `pin.module.css`: keys on `--tint`, 74 px and round on mercy, three full columns on girni.
7. `shell/theme.ts`: outside Telegram `theme-color` is the full `--pc-fill` on a page of a PC, so that the status bar belongs to the head.
8. Manifest: `background_color` `#2E50A0` (the ground of the icon, so the phone's splash and the first page are one picture), `theme_color` `#0B1A3F`.
   `index.html`: the two `theme-color` lines become `#E8EDF6` and `#081024`. Icons: `logo/final/README.md`.

## 13. Proposals that the specification does not have

They are drawn, and each can be left out without harm: the row of monitors in place of the tool "Monitors", the buttons Left and Right beside "Drag", the small map
when the picture is larger, "Lately" on Home, the line "147 updates are waiting" on Home, the QR code on the installing page of a computer.

## 14. What the owner said

- 23 December 2026: "I want a proper neat UI/UX design. The whole design of the application, the web app, the Telegram bot, everything has to be very, very neat, professional, and
  mind-blowing." "The PWA should be very, very perfectly mobile responsive." Reason for the two half panels, the rail between phone and computer, and the check at 360 x 640.
- 23 December 2026: of three logos he chose the first, "The switch".
