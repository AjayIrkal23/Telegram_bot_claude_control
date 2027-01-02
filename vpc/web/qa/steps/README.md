# Filling the visual check with an area

The tools press every control of one area, make pictures, and hand them out in packs to somebody who looks. What an area
still needs, its owner writes in four files. What the check is for stands in
`/home/docketrun/.claude/runs/20261223-virtual-pc/spec/visual-check.md`. The areas and their files stand in `qa/areas.json`.

## Commands

From `/home/docketrun/.cache/bot-next`, with `T=/home/docketrun/.claude/runs/20261223-virtual-pc/wave2/t.sh`:

| Command | What it does |
|---|---|
| `$T <your id> node qa/run.mjs <area> --list` | the lines there are to press and to see, in `qa/out/<area>/list.json`; seconds. Start here. |
| `$T <your id> node qa/run.mjs <area>` | presses, pictures, sheets, packs. **Exit 75 means not finished: run the same command again** until it ends otherwise. |
| `QA_SCENES=a,b $T <your id> node qa/press.mjs <area>` | only these scenes, while you write `expect` and `steps` |
| `… node qa/run.mjs <area> --sheets` | pictures and packs again, from the presses that are there |
| `… node qa/run.mjs <area> --frames` | the filled pages in the five apps of Telegram, list in `qa/out/pictures/frames-<area>.json` |
| `… node qa/run.mjs <area> --verdicts` | reads the answers of the lookers |
| `… node qa/run.mjs <area> --fresh` | forgets a run that was begun |
| `… node qa/run.mjs --changed <area>` | presses and draws again, hands out only what nobody judged |
| `… node qa/run.mjs --join` | all areas into `qa/out/index.html`; the lead only |

A command has 900 s in `t.sh`. The run stops after 540 s at the end of a scene (a scene with `again` behind a press, and
any other one that is still going after 720 s too), keeps what it has (`*.part.json`) and goes on with the next command. It starts anew by itself when a file of the area or one of your four files has changed; a change
elsewhere (the core, a tool in `qa/`) does not, so say `--fresh` after such a change. `QA_SECONDS` sets the time.

A run ends with 0 only when every line has a verdict and nothing is open, so before the looking 1 is the usual end.

## Order of work

1. `--list`, then write `expect` from the specification and `states`.
2. Try a few scenes with `QA_SCENES`, then run the whole area.
3. Read the end of the log (`wave2/logs/<your id>.log`) and clear every line of these kinds:

| Line | Meaning | What to do |
|---|---|---|
| `FAULT … sends what qa/expect does not name` | the press sent something that your file does not list | add it if the specification says so, else it is a fault of the page |
| `FAULT … does not send what qa/expect names` | the place is in `expect` and this press sent nothing | the page, or a `null` in the list (see below) |
| `FAULT … dead` | nothing seen, nothing sent | a fault of the page |
| `FAULT … focus …` | the focus of the keyboard is not seen, or does not come back from a sheet | try it once yourself before you report it |
| `FAULT … the step cannot be taken` | your step failed | repair the step |
| `FAULT … the scene cannot be run` | the steps of a scene or a state threw; it is not pressed or drawn | repair the scene |
| `CONTRAST`, `FRAME` | measured on the drawn page | a fault of the page |
| `MISSING <line>` | nothing reached it | a state, a scene or a step; last of all `exempt` |
| `NO PICTURE <line>` | no picture shows it, so no looker can judge it | the same |

4. `--frames`.

## `qa/states/<area>.mjs`

Every page of the area needs each of `filled loading empty error offline locked longest shared no-desktop`, or a reason
why it cannot be. A scene of `src/areas/<area>/scenes.mjs` that shows a state is named with `from(name)`.

```js
export const impossible = { 'wifi:empty': 'a PC with this page has at least one adapter' };
export const answers = { 'claude.account': { claude: 'ajay', github: 'ajay' } };   // for an action no scene answers
export function states(from) {
  return {
    'wifi:filled': from('wifi'),
    'wifi:locked': Object.assign(async (page, { settle }) => { await settle(); }, {
      set: { door: 'tg', path: ['mercy', 'settings', 'wifi'], pcs: { mercy: { unlocked: false } } }, wait: 600,
    }),
  };
}
```

`core`, `login` and `pcs` share `scripts/scenes.mjs`: write `export const only = ['<name>', …];` with the scenes that are
yours, else each of the three presses and draws all of them. `files` and `transfer` share the scenes of files; the tools
give each its own.

`set` is what the stage is opened with (`scripts/stage.mjs`, function `stage`). A `set.size` keeps a scene on the phone or on
a computer, as in `fit.mjs`: it is pressed and drawn only there. `filled` is also drawn at 360, 768, 1024 (one pixel
for one, so that a terminal is drawn by the graphics card, as on most computers) and
1920 pixels, is the page of the Telegram frames, and `longest` is made from it by itself. The PCs of the stage are `mercy`
and `girni` (shared). **A sheet that says something else on a shared PC** is pressed once only; open it in the state
`<page>:shared`, so that it is pictured there. What one scene has pressed is not pressed again in a later one; a state
whose function carries `again: true` (the same buttons with the fingerprint switched on) is pressed whole.

## `qa/steps/<area>.mjs`

For what no scene shows: a listener, a row that appears after a job, a second PC that goes off.

```js
export const steps = {
  '<the line, exactly as in list.json>': Object.assign(async (page, { pcs, sent, settle }) => {
    pcs.mercy.change({ id: 'c1', kind: 'rev', what: 'DNS', net: true, seconds_left: 47, state: 'pending' });
    await settle();
  }, { scene: 'wifi' }),
};
```

A step starts on the scene that it names in `scene`, else on the first scene of the area. It is taken only when nothing else
ran that line. The controls of that line are pressed after it; a line without a control gets the two pictures of the step.
A line of the shortcut list (`useKeys.ts`) and a line of a page in `public/` have no listener that could run, so the step is
their only proof: it has to throw when it does not see what the key or the link does.

A press on a computer is a click, Enter and Space. A form, and a box round controls of its own that only keeps the cursor
where it is (`onMouseDown`, `onPointerDown`), get the click only; a chosen radio, tab or option, the link to the open
page (`aria-current`) and a box that only scrolls and stands at its end are not called dead when pressing them does nothing;
with the PC gone, neither is a control that went grey. Of the controls that one line of the code draws
(a row of a list) the first, one with another word and the last are pressed.

In every picture the answer time of the foot line reads 5 ms and "does not answer since" reads 09:41 (`world.mjs`), so that
one state is one picture and its verdict stays.

## `qa/expect/<area>.json`

What each press has to send, **written from the specification and never copied from what a press sent**.

```json
{ "src/areas/system/Power.tsx#Power/Row.onClick[0]": [{ "pc": "mercy", "id": "power.lock", "args": {} }] }
```

Each thing a press may send is one entry, with exactly these arguments (a slider has one for each value). `"*"` as the value
of one argument takes anything that is there, for what is new in every run (the id of a device paired a second ago); say in
your report why. `null` among them: one piece of code serves several rows, and some send nothing. A line that sends
nothing is not listed.

## `qa/exempt/<area>.json`

`{ "<line>": "why, so that somebody can check it" }`. More than 3 in 100 lines fail the run.

## Packs and verdicts

`qa/out/<area>/packs/<n>/` holds up to 30 sheets and their captions, two with a planted fault; `packs.json` lists them.
A planted copy never lies in the pack of the picture it was made from, so the two do not share a caption there.
A pack is about 100 cells; one looker takes at most two packs. His brief is `qa/LOOK.md` (put area and number into its
paths), his answer is `qa/out/<area>/packs/<n>.jsonl`, written with the Write tool. `--verdicts` says for each pack whether
it counts: every cell judged, both planted faults found, `reads` true in all but one cell. A line stays open while the worst
verdict on it is `blocks` or `wrong`: repair the page and run again. Drawing again reads the answers first and keeps them; a
verdict stays as long as the pixels of its picture stay, and figures of the test data move, so a new run hands many out
again.

Pictures of your own (chat, setup, machines): `node qa/sheets.mjs --from <list.json>` with
`[{ "file", "place", "text", "what", "covers"?, "planted"? }]`; `file` is relative to the list. A list in `qa/out/chat/`
or `qa/out/setup/` makes the packs of that area. Two entries with `planted` per pack are yours to make. Their answers are
read with `node qa/run.mjs <chat|setup|machines|frames> --verdicts`, which ends with 0 when every pack counts and no
`blocks` or `wrong` fault is left.

## Side by side

No port and no server is used: each run builds into a temporary folder of its own, starts its own Chrome, and writes only
into `qa/out/<area>/` (frames: `qa/out/pictures/<area>/` and `frames-<area>.json`). So **one run for one area**, and
different areas at the same time, as many as `t.sh` lets through (five picture runs, about 2.5 GB each at the peak).
`qa/out/` is not committed (`.gitignore` of the repository, line `vpc/web/qa/out/`).
