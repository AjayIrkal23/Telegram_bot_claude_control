# Code: the editor and the terminal of one project

Part of [SPEC.md](SPEC.md). Package P20, behind P8. Contracts: [contracts.md](contracts.md) 23, 24, 10.3 (Code), 10.4 (`code_files`, `git`), 17. The terminal itself: [ui-terminal-files.md](ui-terminal-files.md) 1.
His words (23 December, 09:05): "very weak for coding, not professional". So this page is measured against a real editor, not against a text field: he opens a project and works in it, on the phone too.

**Not in this version, in one line:** language servers, completion by a model, a debugger, and commits or pushes by button; he does these through Claude or in the terminal.

## 1. Ways in

The page is `[pc, 'files', 'code', path, line?, 'root'?]`; `path` is a file, or the folder of a project. It is loaded only when it is opened.

- **Files**: a tap on a text file opens it here; "Open as a project" in the menu of a folder.
- **Claude** (P14): [Code] on a project, beside [New session].
- **Terminal**: a path in the output (`src/app.ts:42:7`, `./x.py`, `/etc/hosts`) is a link; it shows the whole path first, then opens the file at the line. [Code] in the terminal's bar opens the folder that the terminal
  is in.
- Search of the app: "Code", and the projects that were open last.

The PC says which **project** a path belongs to (contracts 23.1). "Terminal" stands here for the word of the PC's system (contracts 24).

## 2. Layout

Computer (from 960 px of the page's own width; between 600 and 960 the tree folds into a sheet):

```
(M) mercy › face_detect   ⎇ main ↑1        [Find file  Ctrl P] [Search  Ctrl ⇧ F] [Terminal  Ctrl `]
┌ Files ───────────┐ app.ts ●  │ guard.py  │ README.md                                    ×
│ ▾ src            │  38    if (state === 'locked') {
│    app.ts      M │  39      return hold(reason);
│    guard.ts      │  40    }                                          syntax colours, line numbers, folding
│ ▸ tests          ├──────────────────────────────────────────────────────────────────────
│  README.md     A │ mercy:~/CODE_FILES/face_detect ❯ npm test        the terminal of the same project
│ Changes (3)    ▸ │ ✓ 42 passed
└──────────────────┘ Ln 39, Col 12 · 2 spaces · TypeScript · LF · saved
```

Every edge between tree, editor and terminal can be dragged (also with the arrow keys) and stays where he put it, for each PC. The terminal stands below or at the right (one tap changes it), and goes away with
the same key that brings it. `Ctrl G`, `Ctrl P` and the others belong to the editor only while it has the focus; in the terminal they go to the PC, except the few of ui-terminal-files.md 1. Two files side by side: drag a tab to the right edge, or "Open beside".

Phone: one thing at a time, the whole width.

```
‹ app.ts ●                    [☰ Files] [⌕] [⋯]
  38    if (state === 'locked') {
  39      return hold(reason);
[Code] [Terminal]                                    one tap apart; both keep their place
[Tab][{ }][( )][[ ]][< >]["][;][/][↶][↷][←→][Find][Save]    above the keyboard, swipes sideways
```

Files, search results and changes are sheets from the bottom. The lines do not wrap at first (switch in ⋯); the editor scrolls sideways inside its own box. Pinching sets the size of the type. **Esc, then Tab** leaves the
editor for whoever works without a mouse, because Tab alone indents; the help (`?` in ⋯) says so.

## 3. The editor

CodeMirror 6, put together here, without a ready-made skin. **Tried on 23 December** in Chrome 159 under the content policy of contracts 4: it needs only `style-src 'unsafe-inline'`, which is there; the editor is 155 KB packed and a
language 1 to 33 KB, fetched when a file of it is opened; a file of 2 MB opens in 25 ms and takes a key in 3 ms on this PC. No program is installed on the PC for any of this.

- **Languages**: TypeScript, JavaScript, JSX and TSX, Python, Go, JSON, YAML, CSS, HTML, Markdown, SQL; shell, Dockerfile, TOML, `.env` and `.ini` with the older, simpler colouring; everything else, Pine among it, as plain text. By the
  name of the file, else by its first line (`#!`); to be changed in the status line.
- **Writing**: line numbers, folding, the present line, matching brackets and closing them, undo and redo to the opening, indent and outdent (Tab, Shift+Tab, a selection too), the file's own indentation recognised, comment on and off
  (`Ctrl /`), move and copy lines, several cursors on the computer, spaces at the end and tabs shown on demand.
- **Find** (`Ctrl F`): in the file, with case, whole word and regular expression, count, next and previous, replace one or all. The bar is ours (`search({ createPanel })` with the parts of the core), one line on the phone with replacing behind an arrow; the library's own looks like a raw form. **Go to line** (`Ctrl G`), also ours. **Find file** (`Ctrl P`): by parts of the name.
- **Tabs**: a dot is unsaved. At most 12 open; the last ones come back at the next opening, with their place. Closing one with changes asks: Save, Throw away, Cancel.
- **Saving** (`Ctrl S`, a button on the phone): keeps line ends (`EditorState.lineSeparator` as the file has it; in a file with both kinds the odd ones stand there as signs and stay), mark at the beginning, mode and owner; says "Saved" in the status line only when the PC said so.
- On touch, selecting works with the system's own handles (on an iPhone the editor draws its own), and the menu has Cut, Copy, Paste, Select all. Autocorrection and capital letters are off.
- While something is unsaved the page is held (`holdPage`), so no new version is offered and closing asks.
- Colours are variables (`--syn-keyword`, `-string`, `-comment`, `-number`, `-type`, `-function`, `-property`, `-tag`, `-invalid`, `--diff-added`, `--diff-removed`) with values of their own until the design brings its ones; light and dark; 4.5:1 for each on the
  editor's ground.

## 4. In the project

- **Tree**: folders first, loaded when opened (`files.list` with `hidden`, all its pages), `.gitignore`d ones pale, with git's letters. New file (`code.save` with an empty `sha256`), new folder, rename, move to the trash, "Terminal here", "Copy path" are the actions of the Files tab.
- **Search** (`Ctrl ⇧ F`): text, case, whole word, regular expression, "only in" (`*.ts`, `src/`). Results come while it looks, grouped by file, with the line and the found part marked; a tap opens the place, and the list stays. At most 1,000 lines, and
  it says so. Replacing in many files is not here: he asks Claude, or uses the terminal.
- **git**, only reading: branch, how far it is ahead and behind, the changed files with their state, and the difference of a file against the last commit or against what is staged (one column on the phone, `unifiedMergeView`; two on the computer, `MergeView`), unchanged parts folded, without the buttons that would change something. A tap
  on a changed line opens the file there. Without a repository, or without `git` on the PC, this part is absent; a folder of somebody else: "git does not read this folder, because it belongs to somebody else."
- **Terminal**: the first [Terminal] opens one in the folder of the project, or takes the one that is open there; Claude's session of the project stands there too, when it runs.

**Not one tap runs or changes anything by looking**: opening a folder that somebody sent him starts no program that its git settings name (contracts 23.3).

## 5. When the file changed on the PC

Claude writes in the same folders all the time, so this is the normal case. Open files are watched (`code_files`, every 3 s).

- No changes of his: the new text appears, the place stays, and the changed lines are marked for a moment.
- His own unsaved changes: a line on top, "app.ts was changed on mercy at 09:12." [Compare] [Take the PC's] [Keep mine]. **Compare** shows both, piece by piece, and he takes over what he wants; saving then writes over the version that he has seen, and only
  that one. The PC refuses a save over a version that he has not seen, whatever the page says.
- Deleted there: "guard.py is gone on mercy." [Save it again] [Close].

## 6. Drafts

Unsaved text survives a closed app, a crash and a new version: every 2 s into the database `vpc-drafts-<pc>` of this device, with the version it began from. At the next opening the file has its dot again, and section 5 decides when the PC's version is
another one. A draft goes with the saving, after 14 days, with "Clear drafts" in ⋯, and when the PC removes this device (the core then deletes the database).

**Never kept**: a file that the PC calls `secret` (contracts 23.1: by its name or by what stands in it), and everything in a browser that is "Only for today". The status line then says "No draft: this file holds a secret", and the closing question does
the rest. A draft never leaves the device.

## 7. Size

| | |
|---|---|
| up to 2 MiB | opened and edited here. This replaces the 256 KiB of `files.read` and `files.write`, which stay for everything else and for files as root |
| above, or not text | not opened for editing: the preview of the Files tab in pieces of 256 KiB, search in it, [Download] |

A file above 2 MiB: "data.json has 14 MB. The editor takes up to 2 MB." [Look into it] [Download]. Of the 96,227 text files of his projects 96,048 are smaller than 256 KiB; 142 lie between 256 KiB and 1 MB, 16 up to 2 MB, 21 above (counted on 23 December), and those are data and logs. A larger limit would not fit into one message of the channel (4 MiB).

**As root**: the same editor through `rfiles.read` and `rfiles.write`, striped edge and "root" in the tab, 256 KiB, no project, no git.

## 8. Tests and done-when

- PC side (`test_code_*.py`, repositories made in a scratch folder): opening text with CRLF, a mark at the beginning, tabs, 2 MiB and one byte more, a binary file, a link out of the project; `secret` for `.env`, a private key, a file with a GitHub token, and not for a
  source file that merely has a variable `password`; saving over a changed version refused, mode kept, a full disk leaves the old file whole, a new file never over one that is there; the search with `-e --version`, a broken expression, one that never ends (`(a+)+$`, ended after
  20 s), an umlaut and an emoji before the place (`col` counts as the page does); git: renamed, staged and unstaged, a merge conflict, no commit yet, a detached head, a name with a space and umlaut, a folder of somebody else; a repository whose own `config` names programs (`core.fsmonitor`, a `filter` with `clean`, one more in an included file, a `textconv`, `diff.external`): none of them runs, neither for the topic nor for a difference nor for the names, and the index is not locked.
- Page (`check.sh code`): each language colours a sample; every key of section 3; the dot, the closing question, the twelve tabs and their return; the three cases of section 5; drafts written, brought back, thrown away, never for a secret file; a result opens its
  line; the difference in one and two columns; edges dragged and kept; the terminal beside keeps its content when the file changes.
- In the installed Chrome (`src/areas/code/check.mjs`, built on `scripts/built.mjs` and `stage.mjs` like `fit.mjs`, nothing that stays): the content policy, touch selection at 390×844, the key row above the keyboard, 2 MiB opened and a key in less than 50 ms.
- `fit.mjs code` without a finding: the editor at all sizes of ui-shell.md 2.1, with the keyboard open.
- Real, on his phone (tests.md 4): selecting with the finger, writing ten lines of TypeScript with the phone's keyboard, saving while Claude writes the same file.
