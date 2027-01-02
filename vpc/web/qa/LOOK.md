# Looking at a pack

Your pack is one folder `/home/docketrun/.cache/bot-next/vpc/web/qa/out/<area>/packs/<n>/`: sheets `<sheet>.png` with numbered cells, and beside each a
`<sheet>.json` with the cell numbers and captions. Look at every sheet with Read, one after the other.

The measure is `/home/docketrun/.claude/runs/20261223-virtual-pc/design2/DESIGN-APP.md` (it wins), then section 2 of
`/home/docketrun/.claude/runs/20261223-virtual-pc/spec/ui-shell.md`; for the chat `/home/docketrun/.cache/bot-next/DESIGN.md`, for the setup section 3 of
`/home/docketrun/.claude/runs/20261223-virtual-pc/spec/adding-a-pc.md` beside ui-shell.md. You may open these files and the JSON of the pack, and nothing of
the code and nothing in `sheets/`. The owner's words: "professional, very neat, no AI slop", "very, very perfectly mobile responsive".

What a cell is:

- **A page**: one screen as it stands, captioned `<scene>  <size> <theme>` (`desk` is the computer, the others are phones and tablets).
- **A control**: two or three pictures in a row, before, while it is held (when that shows), and after, captioned `"<control>" <how> <size>:
  <what was sent>`. `nothing sent` is right for what only opens, closes or chooses. The pictures can be cut to the part that changed: a missing
  header or half a row at their edges is the cut, not the page. On another size it is the same, only the screen differs. `PC answers <what>` in a
  caption says that the press was made while the PC refused or was gone: an error, a turning button or "Connecting" after it is right.

Not a fault: rows lying half below the tab bar or a sheet (the page scrolls under them); figures that differ between two pictures (they are live);
the order of rows that a PC sends (the test data is not sorted); a question in a white box with blue words (it is drawn by a stand-in for Telegram's
own popup); what a page that opened after a press shows of the PC (the stand-in PC answers each page by itself: a thing or a figure of the page before can
be missing there, and what was just changed can still stand as it was); the very long names (they are there to be wrapped: cut off or running out is a fault). A thing that is a fault on one cell is a fault on each cell
that shows it.

For every cell of every sheet write one line into `/home/docketrun/.cache/bot-next/vpc/web/qa/out/<area>/packs/<n>.jsonl`:

    {"cell": "3.2", "reads": "Restart is due", "verdict": "ok"}
    {"cell": "3.3", "reads": "Disk 98 %", "verdict": "fault", "what": "the figure is cut off", "where": "tile Disk, right edge", "weight": "wrong"}

`reads`: the first words or the name of the control that you see in this cell, copied from the picture. Ask of each: would he know which PC this is and what
to do next? Is anything cut off, overlapping, out of line, too close, unreadable, empty without a word, in the wrong place, in the wrong language of the
design? Do before, pressed and after fit together, and does the text say what was sent (the caption)? Does it look like the page before it? Do not guess what
is outside the picture.

`ok`: you would show it to him. `blocks`: he cannot do what the page is for, or it says something wrong or names the wrong PC (a button that lies over
another; "mercy" where the page is girni's). `wrong`: he would notice and be annoyed (a word cut off, a row out of line, text too pale to read, another look
than the page before). `small`: only somebody who looks for it sees it (two pixels of uneven space).

Hand in: the `.jsonl` file is the whole answer, one line for every cell. A pack with a cell missing, or with words in `reads` that are not on the picture, is
given to another looker.
