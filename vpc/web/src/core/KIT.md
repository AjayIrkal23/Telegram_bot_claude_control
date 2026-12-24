# Building an area against the core

Everything comes from `../../core` (`index.ts`), tests also from `../../core/testing.tsx`. The contract is `contracts.md` 17; this file says how the
parts are meant. An area is a folder `src/areas/<area>/` with `index.tsx` (`export default AreaDef | AreaDef[]`), its own `*.module.css` and tests.

```bash
./check.sh <area>...                                              # types of the core and these areas, then their tests; several at once are fine
node scripts/fit.mjs <area>...                                      # every scene of these areas at 15 sizes (ui-shell.md 2.1); an error names scene, size and element
node scripts/look.mjs <area>,<area> <scenes.mjs> <folder> [name]    # pictures of the same scenes at 390 x 844 and 1440 x 900, light and dark, with contrast and console
```

Both show a real build with these areas and the fake PCs, without a server, and end by themselves. `VPC_ONLY=<part of a name>` and `VPC_SHOTS=<folder>` narrow `fit.mjs` down and
keep its pictures; `VPC_AT_ONCE=1` takes one window at a time where memory is short.

Each area has `src/areas/<area>/scenes.mjs`, which exports `scenes`, a list of `{ name, set, do, wait }`; `scripts/scenes.mjs` is the example. `set` chooses the door (`door: 'tg'`), the
page (`path: ['girni', 'files']`), a size for scenes of one kind of device (`size: 'phone'` or `'desk'`) and what the fake PCs answer (`pcs: { mercy: { topics: { drives: … }, acts:
{ 'files.list': … }, caps: …, unlocked: false, online: false } }`; a function is asked each time). `do({ page, pcs })` clicks with Playwright to the state that is to be seen; `hold(page)` and
`typePin(page)` come from `../../../scripts/scenes.mjs`. The same steps run in the window of a phone and in that of a computer. `config` stands over `config.json`, `agent` is another browser, and `init`
runs in the page before its own script. A fake PC whose answers change with what it was told has to be new for each window: `get pcs() { … }`. Vite builds one at a time: when another build runs, try again.

## The phone layout

- What may be shortened ("…") carries `data-cut`, and its whole text is one tap away. Everything else has to fit: rows wrap, button labels are never shortened.
- What is wide by nature (terminal, log, table of ports) scrolls inside a box of its own that carries `data-sideways`. The page never scrolls sideways.
- Sizes, corners, times and distances are variables: `--size-note|label|row|title|name|figure`, `--size-mono` (a path or a column of figures, always with `--mono`), `--corner` (what is pressed),
  `--corner-card`, `--space-2` to `--space-32`, `--edge` (of a page), `--between` (two groups), `--row`, `--target`, `--bar`, `--press|switch|move|exit`. Type and distances are `rem`: he can set a
  larger font. So a height that holds text is a `min-height`, and a container query is in `rem`. `--target` and `--row` are 44 px for a finger and 32 and 36 for a mouse, by themselves.
- The bars at the bottom of a phone are glass, and the page goes on below them. `Screen` leaves room for them at its end; a box of your own that scrolls adds `--under` to its padding and its
  `scroll-padding`. A page with `fill` ends above them.
- A field has type of at least 16 px on a phone, by a rule for all of them: an iPhone enlarges the page otherwise. A field with larger type carries `data-large`.
- `--height` is what the keyboard leaves of the screen. A dialog of your own takes it in place of `100dvh`; `Sheet` and `Screen` do so already. A field and its button stand in one `<form>`: both
  stay above the keyboard.
- A page that covers the window (full screen, a phone's keyboard, a phone on its side) carries `data-covers`, stands `fixed` with `height: var(--height)` and pads itself with `--safe-…`, as in
  `areas/screen/live.module.css`. The core then puts a change that waits for Keep below it and makes `--height` smaller by that much. Full screen is asked for `document.documentElement`, never for
  a box of your own: a browser shows nothing beside that box, neither the question nor a sheet.
- A sheet and what he typed in it stay when the window changes its size, as a tablet does that is turned. So a page draws the same tree at every `useSize()`, or at least keeps its `Sheet`s outside
  of what changes.

## Data and actions

- `useTopic(topic, args)` keeps the last values: `data` with `stale: true` means "show it greyed". `error` can stand beside `data`. Draw in this order: `data`, else `error`
  with `<ErrorState error={error}/>`, else `<Loading/>`. A topic that needs the unlock opens the unlock sheet by itself, once for each page.
- `useAct()` asks, unlocks, proves, signs, and shows the after text and every error itself. It throws all the same, so that the page can go back to what it showed.
  A `Button`, `Toggle`, `Row` or `HoldButton` whose handler returns that promise shows that it works and swallows the error; elsewhere catch it. `code: 'cancelled'`: he said no.
- `{ quiet: true }` is for queries (`files.list`, `term.folders`): nothing is shown, and a locked PC throws `locked` in place of the sheet. Every action that he starts goes without it.
- A question is made of the `before` of the registry: the sentence that ends in "?" is its title and, without the "?", its button ("Turn Wi-Fi off on mercy", "Hold to restart girni"); the rest stands
  below. The registry names the PC in every question (a test of the core asks for it); on a shared PC the core adds that colleagues work there. A button of your own that costs something names the PC as well.
- `vars` fills `{name}`, `{n}`, `{note}`, `{why}`, `{label}` … of the text in the registry. A place that nobody fills is empty: look at the text of each action you call.
- `power.logout`, `power.reboot` and `power.off` ask `power.impact` themselves and list the answer in their sheet.
- `useSession()`: `locked` is only the browser before the unlock. In Telegram a PC is `ready` and `unlocked: false`, and topics of level `L` go on.
- While a change with a way back waits, `useAct` refuses the next one of that kind. The bar, its buttons, the reconnect and Keep are the core's.
- Words, keys and paths that depend on the system of the PC ("Terminal" or "PowerShell", "As root", "Super", `/home/x` or `C:\Users\x`) come from `useSystem()`; an area writes none of them itself, and has one test with
  `renderArea(…, { system: 'windows' })`.
- A button is drawn only when `useSession().actions.has(id)`: what the system of a PC does not have is not there. Grey with the reason is for what this PC lacks (`needs`).
- Names from a PC are text. There is no `dangerouslySetInnerHTML` in this app.
- `holdPage()` while something would be lost by a reload (an upload, unsaved text). `ticketSocket` holds by itself until its socket closes. While nothing is held, no sheet is open and nobody types, the
  dialog about a new version may come over your page.
- What a page keeps on this device for one PC has the name of that PC at the end of its own: `vpc-<area>:<pc>` in the storages, `vpc-<area>-<pc>` for a database. When the PC forgets this device, the
  core deletes by that ending (`net/forget.ts`), and knows no list. What lies elsewhere stays behind.
- A page in which keys go to the PC marks its box with `data-keys="pc"`, else `g`, `1`, `/` and Escape are taken as shortcuts.

## Parts

| Part | For |
|---|---|
| `Screen` | the frame of every page: `title` (not for the four tabs; on a phone it is the line at the top, with the sign and the name of the PC), `actions`, `top` (search, filters), `bottom`, `wide` for tables, `fill` for a page that draws its own box |
| `Section`, `Row` | rows on the page itself, without a card and without lines: name left, value right. `onClick` makes the whole row a button; a control goes into `end`; `absent` greys the row with its reason, a short one as its value; `danger`, `selected`, `mono`. An `icon` is not drawn; what tells a folder from a file goes into `lead` |
| `Toggle`, `Choice`, `Segmented`, `SliderRow`, `TextRow` | each waits for the promise of its handler. `SliderRow` calls when he lets go, with `live` also while he drags |
| `SettingRows` | the rows of a panel, with everything that belongs to them. They follow the PC: read again when `settings_rev` of the topic `displays {panel}` changes and when he comes back to the app |
| `QuickGrid`, `QuickSwitch` | draw every quick switch with `QuickSwitch`, so that those of three packages match: with `onToggle` and `to` a name that opens the page and a switch, with `to` alone a row with its `value`, with `onToggle` alone a button |
| `Tile`, `Meter`, `Spark` | a row of a table with one figure; a bar of 2 px, with the number always written beside it; a course. `Spark` with `most: 100` has the scale of per cent, `room` is how many values its width holds. A course only where it says something: CPU, network |
| `Button` | `primary` (one on a page), `soft`, `plain`, `danger`. An icon is drawn only without words and needs `label` |
| `HoldButton`, `Sheet` | what the registry asks comes by itself; these are for sheets of your own. `pc` puts its sign before the title, and its name below when the title does not say it; `danger` writes that name in the colour of danger: root; `wide` 70 % of a computer's window |
| `Empty`, `Loading`, `ErrorState` | what is missing, a `note` of one sentence, one button. `Loading` waits 150 ms, takes the shape of `rows`, `tiles` or `block`, and says after 10 s that the PC has not answered |
| `keepPicture(pc, canvas)` | the live screen gives what it shows, above all when he leaves it: Home and the questions show it. It stays in memory, and only while the PC is unlocked |
| `AreaDef.Value` | what stands at the right end of its row in the settings: "Home 5G", "2 failed" |
| `VirtualList` | rows of one height, for thousands; it fills its parent, so put it into a `Screen` with `fill`. `follow` for logs |
| `KeyRow` | keys above the phone's keyboard; they never take its focus |
| `useMainButton`, `useBackButton` | Telegram's buttons, in a browser a bar and the way back. `null` takes them away |
| `useSize` | `phone`, `rail` (from 600 px), `wide` (from 960): how much room there is, never which device |
| `go`, `replace` | open a page, `[pc, 'files', …]`; `replace` puts it in the place of the present one, so that Back does not come here again |
| `usePref(key, otherwise)`, `setPref(key, value)` | what he set in the app, shared by all his devices: shown at once, saved on every PC that is unlocked. Never a secret |
| `PcScope` | `<PcScope pc={…}>` around a part that belongs to another PC than the page: `usePc`, `useTopic`, `useAct` and sheets inside it are of that PC |
| `useLink(name?)`, `requestUnlock(link)` | the connection to a PC (`undefined` where this page may not reach it), and its unlock sheet: `true` when it is unlocked afterwards. Only for a button of your own; topics and `useAct` ask by themselves |
| `useLinkState(name?)` | everything about that connection (jobs, changes, offline since …). `useSession` is the same with the few fields that a page usually needs |
| `AreaDef.Strip` | one line above the tabs of every page, for what goes on wherever he is. Only the files on their way use it; it draws nothing while there is nothing to say |
| `getAreas()` | the areas of this version, to offer a page only where it exists. Which of them a PC serves stands in `useLinkState().ready?.pages`; without that list it serves all |

Colours are variables: `--text`, `--hint` (second lines, values, titles of groups), `--page`, `--soft`, `--sep`, and two that say something: `--warn` "this needs him", `--danger` "root" and "cannot
be undone". No PC has a colour: its sign and its name say which one it is. A surface of your own takes three together: `background: var(--bar-ground); box-shadow: var(--bar-edge); backdrop-filter:
var(--bar-blur)` for what lies above something that scrolls, the same with `--sheet-…` for what lies over the page and `--over-…` over the live picture (there only `--text`, and no blur while something
is dragged). What lies on the page is no glass. What shows the screen of a PC (canvas, video, picture) carries `data-pic`: it fades while a sheet lies above it, because nobody
could read a question over a white window. `--hairline` stands only between two areas. In a container query the page is `page`, the whole app `app`. The values come from the designer
(`styles/tokens.css`, `code.css` for terminal and code): use the variables, never a number of your own.

**Heavy parts load when they are needed.** Every `index.tsx` is in the first load of the app. An editor or another large library goes into a file of its own that only `lazy(() => import('./Editor.tsx'))` names, inside
`<Suspense fallback={<Loading shape="block"/>}>`; `npm run build` then shows it as a file of its own.

## Tests

`renderArea(element, { pc, system, pages, caps, topics, act, unlocked, switches, areas })` draws with the real registry of `vpc/common`; topics that need the unlock answer `locked` before
it. It returns `link`: `link.ran` (what ran, in order), `link.tell(topic, data)`, `link.set({ changes, state })`. `renderApp(path, options)` draws the whole app. `sayYes()` answers a question, `holdToConfirm()` and
`typePin()` go through the sheets of a `D` action. In a scene the same are `sayYes(page)`, `hold(page)` and `typePin(page)`.
