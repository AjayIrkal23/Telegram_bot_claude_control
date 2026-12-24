# The chat side of the bot

One person, on his phone, one hand, very few plain words.

## What he sent back (23 December 2026)

> "Currently I have to start and all those messages spam for the PC is active, etc. I want the Telegram bots UI UX and all
> the options and all those things to be very intuitive and professional in design and premium in design as well."

Reason: each action added messages, a reply keyboard took the lower third, his typed words stayed, buttons died after a
restart. So: one message that changes in place, and a second message only for what he has to notice while elsewhere.

## The rules

- **First line**: where he is, starting with the PC: `mercy › face_detect`. Bold names a place (PC, folder).
- **Second line**: how it stands, led by one symbol. ● on / running, ○ off / none, ◐ working, ✓ done, ✕ failed.
  Elsewhere only ‹ (back), › (path) and ↻ (again). No emoji.
- **Type**: `code` for what a machine said (account, path), `pre` for figures and terminal output, plain text for ours.
- **Colour** (button style) has one meaning each: blue = the next step (one per page; on the first page every PC is one,
  under files every `Save on …`), green = ready to open, red = ends something and appears only behind a second tap. Everything else is neutral.
- **Buttons**: the main action first and full width; two in a row only for short labels; destructive ones on a row of
  their own; the last row is `‹ back` left and `↻ Refresh` right.
- **Words**: a button says what happens ("New session", "Stop it", "Keep it running"); an action keeps its name through
  the flow; an error says what happened and offers the way on. No greeting, no explanation of what a button already says.
- **Gauges** are the one ornament: RAM and CPU as two aligned bars.
- Long machine text is a folded quote under the sentence that sums it up.

## Files

- What he sends together gets one question, as the panel under his files; his own messages stay. It has no PC yet, so its
  first line is what he sent: `3 files · 14 MB`.
- The main buttons say what they do (`Save on mercy`), the text above says once where that is. A folder that he knows
  keeps its name: `mercy · Downloads`.
- What he needs to hear only once (that Telegram keeps a copy, how another folder is allowed) stands in his first question.
- The end names what did not arrive and why, one line for each reason, with `Try again` and `Somewhere else`.
- What the chat cannot do leads into the app with one tap, and the button says so: `Send it with the app`, `Allow in the app`.
- A question that he leaves open has a button on the first page: `3 files: where to?`.

## Room for what comes

The page of a PC has a marked place in `views.pc_page` for the virtual PC (a `web_app` button), the terminal and quick
switches: their own rows, above the last row.
