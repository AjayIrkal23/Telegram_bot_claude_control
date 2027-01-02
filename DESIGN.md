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
  Elsewhere only ‹ (back), › (path) and ↻ (again). No emoji. In a list of PCs only a PC has its sign at the edge; what is wrong
  with it stands below, a step in, or it would be read as one more PC. A page with nothing on it says so with ○.
- **Type**: `code` for what a machine said (account, path), `pre` for figures and terminal output, plain text for ours.
- **Colour** (button style) has one meaning each: blue = the next step (one per page; on the first page every PC is one,
  under files every `Save on …`), green = ready to open, red = ends something and appears only behind a second tap. Everything else is neutral.
  Where something failed, `↻ Try again` is the one blue button, and the way back leads to another page than the one that failed.
- **Buttons**: the main action first and full width; two in a row only when both labels are short (`views.paired`, 18 characters: a phone of
  360 px cuts more); destructive ones on a row of their own; the last row is `‹ back` left and `↻ Refresh` right, below each other when the
  name is long. When a label has to be cut, its end stays: the age of a chat, what tells two devices apart.
- **Words**: a button says what happens ("New session", "Stop it", "Keep it running"); an action keeps its name through
  the flow; an error says what happened and offers the way on. No greeting, no explanation of what a button already says.
- **Gauges** are the one ornament: aligned bars, on every page in the order RAM, CPU, Disk.
- Long machine text is a folded quote under the sentence that sums it up, and is left out when it says only that sentence again.

## Looking at it

`vpc/tests/chatlook` walks through the whole chat, presses every button and draws every page as a phone of 360 and 412 px and the desktop show
it, light and dark, into `vpc/web/qa/out/chat/`. It fails when a button is cut off, dead or sends something else than
`vpc/web/qa/expect/chat.json`, and when a page function has a line that no picture shows: a new state of a page needs a scenario in `world.py` or
a line in `rare.py`. Look at the pictures after a change of a page; a test only finds what can be measured.

## Files

- What he sends together gets one question, as the panel under his files; his own messages stay. It has no PC yet, so its
  first line is what he sent: `3 files · 14 MB`.
- The main buttons say what they do (`Save on mercy`), the text above says once where that is. A folder that he knows
  keeps its name: `mercy · Downloads`.
- What he needs to hear only once (that Telegram keeps a copy, how another folder is allowed) stands in his first question.
- The end names what did not arrive and why, one line for each reason, with `Try again` and `Somewhere else`.
- What the chat cannot do leads into the app with one tap, and the button says so: `Send it with the app`, `Allow in the app`.
- A question that he leaves open has a button on the first page: `3 files: where to?`.

## Docketrun Assist

- On the page of a PC: `Open mercy` (green) on a row of its own, `Screen` and `Terminal` beside each other, then `Status`; without a page that
  loads, only `Status`. A button that opens the app is a `web_app` button, never a key of a reply keyboard.
- Status is the one page with figures (gauges, rates, last speed). A figure that the PC could not read is left out, never written as "None".
- What changes a PC asks first, in one sentence that says what happens and how it comes back; the button that does it is red and alone on its row,
  the one below says how it stays ("Not now", "Keep it on"). `/lock` and the buttons under a message of `vpc-root` act at once: they are urgent and
  only take access away. Two of those ask first all the same, because they shut a door for him too: the web password off, the browser door.
- The chat never restarts, approves or opens anything: it looks, or takes access away. Changing a network or a PIN stays in the app.
