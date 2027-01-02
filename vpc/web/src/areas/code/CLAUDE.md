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
- **An answer never touches a text that is open already** (`work/opening.ts`): two taps on one link ask twice, and the later answer must not replace what he has typed since. What could not be read for lack of a
  connection is read again when it is back (`answers`, `work/versions.ts`).
- **"Keep mine" hides the line, it does not settle the matter.** The next Save shows both first.
- **A change of Claude is no step of his**: `addToHistory: false`. "Take the PC's" is his own step, and Undo brings his text back.
- **A draft is never kept of a text that holds a secret.** The PC says so for what lies there, `lib/secrets.ts` for what he has just typed. Both sides read the same cases, `vpc/tests/data/code/secrets.json`.
- **What a lock leaves on the screen** (`hooks/useLock.ts`, `frame/Held.tsx`): the text that he was writing, if a draft of it may be kept, and nothing else. After a lock that is meant ("Lock everything", removed, turned
  off) not even that. Save asks for the unlock and goes on at once (`unlockNow`): `requestUnlock` answers only when the offer of a passkey after it is closed too.
  Of the refusals only those on which the core deletes its own things empty the desk (`unknown_device`, `revoked`): another one waits for him.
- **The page head itself says that the PC does not answer** (`useSaid`, `frame/Status.tsx`): with the keyboard open the page covers the app's notices.
- **A lock unmounts the page**, so the sheet that asks for a name waits on `Desk.naming`.
- **A rename is refused where two tabs would get one name** (`Desk.holds`), because both would share one draft.
- **Tree and search results stay on the chosen row by its key** (`project/Lines.tsx`), since rows come and go above it, and nothing is drawn or scrolled before a row was measured.
- **On a phone on its side the terminal covers the page** (`lying`, `frame/Workbench.tsx`), so its own bar carries the way back.
- **The looks of the page by itself (`files.list` every 20 s) must not count as use**, or the PC never locks. The PC decides that by the registry's `log`: an action that the page calls without his hand has to be a mere look.
- **No `lineSeparator`.** With it a pasted line feed would become a letter in the line. `lib/shape.ts` takes line ends and the mark at the beginning off and puts them on again; a file whose ends are mixed keeps
  its `\r` as visible signs in the text.
- **Enter on Android does not go through CodeMirror's own waiting** (`editor/enter.ts`): 6.44 drops it when a letter comes in the same frame. Try a new version with `check.mjs quick` before this goes.
- **No own selection layer on Android.** `drawSelection` hides the handles of the system there, and marking with a finger ends.
- **"He has stopped typing" comes 250 ms late** (`hooks/usePage.ts`). A tap takes the cursor out of the text first; if the bars came back at once, the button would move away under the finger.
- **A save button must not take the cursor**: `onMouseDown` in `Workbench` prevents that, except on a tab, which could not be dragged then.
- **What is put into the find bar is a portal**, and React hands its events to whoever wrote it, not to the box around it on the screen: `FindBar` tells the page of its own focus.
- **A difference watches its own file** (`code_files`, `diff/Diff.tsx`): git's letters stay the same when a changed file is written again. The same texts keep what is drawn, and the place where he reads:
  in one column the text scrolls by itself (`.cm-scroller`), in two the box around both (`diff/draw.ts`), and both follow the topmost line, not a number of pixels.
  What he has unfolded stays open (`diff/folds.ts`): the library begins every drawing with all of it folded, and computes a fold from the change before it, so that is computed here in the same way.
- **Two texts are compared by lines first** (`lib/compare.ts`), also for the marks beside the lines and for the place that stays when Claude writes. The library alone goes sign by sign and gives up
  in a text of more than 16,000 signs: five changed lines made all lines between them red and green, and what he read jumped to the first of them.
- **A new or deleted file is not merged with nothing.** The merge view would show an empty line as deleted and take all colours away, so its text stands there once, on the ground of what came or went.
- **Enter after an open bracket goes one step in** (`editor/indent.ts`), not under the bracket as CodeMirror's languages do. A text over several lines, a comment and a tag of JSX keep what the language says.
- **An expression stands in the editor as valid only for a text that it has been through** (`editor/guard.ts`): `(\w+\s?)+$` never comes to an end on some lines, and nobody can stop it in the page.
  The step that changes the text or the expression holds it back as a query that is not valid (the library runs nothing else of it), a worker tries it (`editor/tryout.ts`, ended after a second), and
  only its answer lets it through. Never dispatch a regexp past the guard, and never run one on an older state than the view's (`FindBar`, `count`). The marks of the moment before stand in while it
  waits, or they would blink at every letter (`check.mjs expression`).
- **The library forgets "Replace with" when Ctrl F takes a marked text.** `FindBar` says both again, or Replace would delete what it finds.
- **What hangs of a broken line hangs by two fifths of the width at most** (`hangOf`, `cqi`), so every box with a text in it is a container (`.host`, `.both`).
  The old lines of a difference take no decoration: `hangingOld` sets it on what the library has drawn.
- **Two versions are always shown with broken lines** (`wrapped`, `editor/parts.ts`), on a computer too: a text scrolled sideways took the two answers of each piece out of the window.
- **Cut takes away only what the clipboard took**: `copyText` of the terminal answers false when it did not (`editor/clipboard.ts`).
- **Everything heavy is fetched late**: the page itself, each language, the terminal (`xterm.js` is larger than the editor), the preview of the Files tab (`editor/LookInto.tsx`). `check.mjs later` counts the files.
  Behind a button that goes through `editor/late.ts`: a `lazy` that did not load without a connection takes the page away and never tries again.
- **Text of the PC is only ever text**: no `innerHTML`, no link made from it. The CodeMirror theme takes its colours from `--code-*` and `--term-*`; a colour written there would not follow the look.

## Tests

`vpc/web/check.sh code` (jsdom, `testing/disk.ts` answers like the PC; a test waits for the event, 15 s at most, and never for a time), `node src/areas/code/check.mjs [part…]` in the installed Chrome: keyboard, finger, 2 MB, drafts in the real database. What no
test here sees: the real keyboards of an Android phone and an iPhone.
