# `areas/screen/`: the live screen

One monitor is one `Stage` (`stage.ts`), a plain object that lives as long as the monitor is on view: `Surface` (box, canvas, mark of the pointer), `Hands` (all input),
`Viewer` (ticket, line, decoder, coming back). React draws the bars, sheets and states around it and reads two small states (`viewer.get`, `stage.input`).
Wire format: contracts 14. Rules of the gestures and of the movable edge: ui-screen.md 2.

## Decisions and traps

- **Nothing between a finger and the picture waits for React.** Pointer, zoom and the movable edge write their styles in the event itself. A `setState` in that way costs a picture.
- **Two paths, one order** (`line/line.ts`). The socket takes a third of a second longer than the direct path. Input changes over only when the PC has confirmed the path, nothing is held and
  the socket was silent for 800 ms; else "button up" overtakes "button down" and the button stays down. At every change of path the PC lets go of everything (`vpc/screen/session.py`), and we say
  `release` too: a press of ours may have arrived after that. A drag ends there. The new offer after a loss also closes the old path at a PC that has not noticed. It comes after 2, 10 and 60 s, then not any
  more: every loss freezes the picture for a moment and lets go of what is held. A path that stood for 30 s begins at 2 s again.
- **A long paste takes the socket** and input stays there until it is through: the browser throws at a message of more than 64 KiB on the direct path, and that looks like a dead path.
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
- **On the picture a mouse or a pen stands on the place it means; on the mouse area it is a finger like any,** because the area knows only ways. While he only looks, a pressed mouse moves the view.
- **`pastes()` in `input/keys.ts` is the only place that knows which key pastes** (⌘V on Apple's keyboards, Ctrl+V on all others). The other one goes to the PC as a key.
- **⌘ goes to the PC as Ctrl:** on a Mac by the switch "⌘ acts as Ctrl" (`Keys`), on an iPad or iPhone with a real keyboard always (`bindField`). Super stands in the key row.
- **Hidden means no stream** (`away.ts`, `Viewer.away`). A live picture is paused, one that is not live yet is dropped, because a pause on a socket that is still opening is lost and
  the PC would go on sending, and stay awake, for nobody. `pause` and `resume` also take the socket while input goes the direct way (`Line.send`).
- **A socket that ends with a reason ends the view,** also without the message `closed`: `vpc/agent/sockets.py` sends only `error` and closes. Only a socket that ends without a word is opened again by itself.
- **`busy` is asked again every 5 s without a word on the page:** the PC keeps the program of a socket that a phone has lost for up to 30 s, so after a change of network the screens "already open" are often his own.
- **What the open request said can be out of date** when the first picture comes: the viewer then sends the present `rate` once.
- **One picture of each PC is kept for Home and the questions** (`picture/last.ts`): in memory only, never while the shown desktop, the app or Face Guard is locked. With "All" it is the main monitor.
- **A phone counts as being on mobile data until it says that it is on Wi-Fi** (`picture/network.ts`): the closer picture then comes with fewer pictures a second, not with more Mbit/s.
- **"All" says what stops every picture once, with the `Cover` of the single view** (`AllScreens.tsx`); it only needs a `start` that starts all of them. While they connect it lies over the tiles and lets taps through.
- `--ground` is a picture, not a colour: in `color-mix` or a shadow it makes the whole line invalid, and no check says so. `--page` is the colour.
- `t` stands first in every message: the PC's agent recognises input by the first field.
- `VideoDecoder`, `AudioDecoder` and `createImageBitmap` stand only in `picture/engine.ts` and `sound/player.ts`; the tests replace those. `RTCPeerConnection` stands in `core/net/peer.ts`,
  on which `line/direct.ts` puts the screen's channels (a conversation puts its own on it, and `areas/talk/sound/asCall.ts` makes two more for Android's echo canceller).

`testing/table.ts` joins real events with the messages for the PC; `scenes.mjs` draws a desktop and plays the PC's side of `/ws/screen`.
