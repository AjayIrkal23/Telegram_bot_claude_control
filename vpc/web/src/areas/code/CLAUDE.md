# `areas/code/`: the editor

`work/` holds what is open of one PC (`Desk`, `OpenFile`) in plain objects that outlive the page; `editor/` is CodeMirror, `project/` the side with tree, search and changes,
`diff/`, `terminal/` (panes of `areas/terminal`), `frame/` the page around them. Rules: ui-code.md; messages: contracts 23.

## Decisions and traps

- **`base` is the only right to save.** It is the version from which his text began, or one that stood beside it before his eyes, and every saving sends it. It moves in `OpenFile.since` alone. The PC
  refuses a saving over any other version, so a mistake here shows both texts and loses none.
- **The topic says that something is different, never what.** `look` reads the file again, and once more when a saving went through, or somebody asked anew, while the answer was
  on its way: that answer may be the older one. `work/orders.test.ts` plays every order of unlock, save, read, watch and Claude; a change in `versions.ts` has to pass it.
- **What he reads stays where it is when Claude writes above it**, by a snapshot of the place in `become`. The editor's own anchor is set anew by every change before the next frame, so a second change in the same frame loses it
  (`check.mjs place`).
- **"Keep mine" hides the line, it does not settle the matter.** The next Save shows both first.
- **A change of Claude is no step of his**: `addToHistory: false`. "Take the PC's" is his own step, and Undo brings his text back.
- **A draft is never kept of a text that holds a secret.** The PC says so for what lies there, `lib/secrets.ts` for what he has just typed. Both sides read the same cases, `vpc/tests/data/code/secrets.json`.
- **What a lock leaves on the screen** (`hooks/useLock.ts`, `frame/Held.tsx`): the text that he was writing, if a draft of it may be kept, and nothing else. After a lock that is meant ("Lock everything", removed, turned
  off) not even that. Save asks for the unlock and goes on at once (`unlockNow`): `requestUnlock` answers only when the offer of a passkey after it is closed too.
- **The looks of the page by itself (`files.list` every 20 s) must not count as use**, or the PC never locks. The PC decides that by the registry's `log`: an action that the page calls without his hand has to be a mere look.
- **No `lineSeparator`.** With it a pasted line feed would become a letter in the line. `lib/shape.ts` takes line ends and the mark at the beginning off and puts them on again; a file whose ends are mixed keeps
  its `\r` as visible signs in the text.
- **Enter on Android does not go through CodeMirror's own waiting** (`editor/enter.ts`): 6.44 drops it when a letter comes in the same frame. Try a new version with `check.mjs quick` before this goes.
- **No own selection layer on Android.** `drawSelection` hides the handles of the system there, and marking with a finger ends.
- **"He has stopped typing" comes 250 ms late** (`hooks/usePage.ts`). A tap takes the cursor out of the text first; if the bars came back at once, the button would move away under the finger.
- **A save button must not take the cursor**: `onMouseDown` in `Workbench` prevents that, except on a tab, which could not be dragged then.
- **Everything heavy is fetched late**: the page itself, each language, the terminal (`xterm.js` is larger than the editor). `check.mjs later` counts the files.
- **Text of the PC is only ever text**: no `innerHTML`, no link made from it. The CodeMirror theme takes its colours from `--code-*` and `--term-*`; a colour written there would not follow the look.

## Tests

`vpc/web/check.sh code` (jsdom, `testing/disk.ts` answers like the PC; a test waits for the event, 15 s at most, and never for a time), `node src/areas/code/check.mjs [part…]` in the installed Chrome: keyboard, finger, 2 MB, drafts in the real database. What no
test here sees: the real keyboards of an Android phone and an iPhone.
