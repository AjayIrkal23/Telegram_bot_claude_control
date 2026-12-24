# `areas/screen/`: the live screen

One monitor is one `Stage` (`stage.ts`), a plain object that lives as long as the monitor is on view: `Surface` (box, canvas, mark of the pointer), `Hands` (all input),
`Viewer` (ticket, line, decoder, coming back). React draws the bars, sheets and states around it and reads two small states (`viewer.get`, `stage.input`).
Wire format: contracts 14. Rules of the gestures and of the movable edge: ui-screen.md 2.

## Decisions and traps

- **Nothing between a finger and the picture waits for React.** Pointer, zoom and the movable edge write their styles in the event itself. A `setState` in that way costs a picture.
- **Two paths, one order** (`line/line.ts`). The socket takes a third of a second longer than the direct path. Input changes over only when the PC has confirmed the path, nothing is held and
  the socket was silent for 800 ms; else "button up" overtakes "button down" and the button stays down. At every change of path the PC lets go of everything (`vpc/screen/session.py`), and we say
  `release` too: a press of ours may have arrived after that. A drag ends there. The new offer 2 s after a loss also closes the old path at a PC that has not noticed.
- **`mv` before a click and while something is held goes over `ctl`,** not over `move`, which may lose or reorder it: the click would land somewhere else.
- **Pictures are numbered on across both paths** (`Order` in `line/frames.ts`). A lower number is late and is dropped; another path has to begin with a whole picture. The codec is read from the picture,
  because over the direct path it may arrive before the message `video`.
- **`Held` is the only sender of `btn` and `key`.** The PC lets go after 2 s without a word, but every movement is a word: a button that we have forgotten stays down for as long as he moves.
- **A tap presses at once and lets go after 250 ms,** so that "tap, then hold and move" is one press. A whole click in front of the drag is a double click for the PC, and that maximises the window he wants to move.
- **Three can hold the left button: a tap, the lock ([Drag]) and a finger on [Left]** (`Clicks`). It goes up when the last one lets go, and while one of the last two holds it (`drags`), the other finger only moves: no tap, no right
  click after half a second. A place that still waits is sent before every "button up", or the thing is dropped beside it.
- **The phone's field is compared, not listened to** (`input/typing.ts`). Android gives every key the number 229. While a word is put together nothing may be written into the field, or the keyboard loses or doubles letters.
- **The picture comes closer by the place of the edge alone** (`fit.fillZoom`, `Surface.refill`): the zoom is a function of the box, so nothing jumps when he pulls the edge over the place where the whole monitor
  just fits, and there is no snapping to 1:1 there. A pinch, the button and the map belong to him: a pinch counts until the edge is moved, a view that he has moved until the pointer moves.
- **The default place of the edge is a rule, not a figure** (`usualPart`): right below the whole picture, so it is measured anew with every change of the room, and `null` is kept for it. `EVEN` in `fit.ts` belongs to it:
  the display rounds, and a zoom of 1.0003 would show the small map at every movement.
- **The style says where the small map stands** (`.map`, `--edge-below`), away from the 44 px of the edge; `MiniMap` measures it when it appears.
- **`Surface.view` is where the view belongs, not what is seen.** `Glide` lets the rest of the way melt. What maps a finger to the monitor takes `rect` (seen), what the PC is asked for takes `view`.
- **The view never moves under a real mouse or under a finger in "Touch"**: the place under it would change, the pointer with it, and the view again.
- **`isPhone` decides what fingers and keyboard do, the width decides the layout.** A tablet has no side panel: its place belongs to the mouse area.
- `--ground` is a picture, not a colour: in `color-mix` or a shadow it makes the whole line invalid, and no check says so. `--page` is the colour.
- `t` stands first in every message: the PC's agent recognises input by the first field.
- `VideoDecoder`, `AudioDecoder`, `RTCPeerConnection` and `createImageBitmap` stand only in `picture/engine.ts`, `sound/player.ts` and `line/direct.ts`; the tests replace those.

`testing/table.ts` joins real events with the messages for the PC; `scenes.mjs` draws a desktop and plays the PC's side of `/ws/screen`.
