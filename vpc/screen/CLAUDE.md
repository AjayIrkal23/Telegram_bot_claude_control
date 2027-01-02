# `vpc/screen/`: the live picture of one monitor for one viewer

The agent (`vpc/agent/areas/screen.py`) starts one process `main.py` for each monitor that somebody watches and talks with it through its pipes
(contracts 14.4). It runs under `/usr/bin/python3`, because only that has `gi`, on Python 3.10 to 3.14 and GStreamer 1.20 to 1.28.

```
main.py ─ session.py (joins everything) · paths.py (socket or direct path: what goes where) · loop.py (every call on the main loop)
   picture: mutter.py (Wayland) or grab.py + x11.py (X11) → video.py (which picture, when) → encode.py (recipes.py, cards.py: NVIDIA's
            beside the main loop) → frames.py or rtc.py (the direct path; ice.py: its addresses)
   input:   input.py (the only gate: who may, what is held) → mutter_input.py (line.py, layout.py) or x11_input.py (line.py, spare.py)
   beside:  flow.py (window, bit rate) · sound.py · presence.py · stamp.py (what the children tell each other) · desktop.py (D-Bus)
            keeper.py (X11: lets go after a crash and empties the spare keys)
```

`flow`, `video`, `input`, `recipes`, `monitors`, `frames`, `keymap` and `line` import no `gi`: their tests run in the agent's venv. The agent itself uses
`monitors` and `capture.py`, which runs only there (dbus-fast) and knows whether Deskflow has the mouse and keyboard.

## Decisions

- **Raw pictures are dropped, encoded ones never.** Only the newest raw one is kept. It also makes a key frame on a screen that stands still, and is
  encoded again after a large change until the text is sharp (`Video._again`).
- **On X11 no `ximagesrc`**: it encodes thirty equal pictures a second and ends the process when the monitor changes its size. `grab.py` compares.
- **An awake NVIDIA card comes before the graphics chip** (30 instead of 41 ms from a key press to the picture), a sleeping one is not woken.
- **On a weak line the processor encodes** (`recipes.WEAK`): `vah264enc` answers every new bit rate with a key frame, and `nvh264enc` leaves the text
  blurred there (25 dB after the stop, x264 35).
- **Super+Shift+Escape only when Deskflow has the pointer** (`Hands._ready`). Then injected keys, also of a password, would go to the laptop. At any
  other time Mutter passes that Escape on to the program in front. What he holds goes up before it and down again after it: a release that the
  laptop gets leaves the key or button down here.
- **A change of the layout keeps the viewer.** Only the capture starts again (`Watch._changed`); the child ends when the monitor is gone.
- **Every input is written down when it goes in** (`put` of `Hands`), not when his message comes: typing can take seconds, and what comes back as
  movement then looked like somebody at the desk. The last viewer of a monitor says "Nobody is watching" (`stamp.Watching`).
- **After a Ctrl+V the next input waits** (`pasted`), or the next text replaces the clipboard before a busy program has fetched it: "ನಡ" once arrived as "ಡಡ".
  Mutter tells when somebody asks for the text; it makes a copy of its own first, always before it answers `SetSelection`. GTK on X11 tells nothing, so
  there a text stays for a second before the next one replaces it.
- **No click and no wheel before there is a picture** (`placed`): after a pause no movement goes in until the capture runs, but a click would, at the old
  place.
- **X11: a letter that the layout lacks gets a spare key** (`spare.py`), and each child has its own (`stamp.Claims`): two viewers of one PC once typed each
  other's letters. What a text needs is found out when its turn comes, not when the message does, because another layout takes the spare keys back.

## Traps

- **GLib throws away a timer or a watch whose Python function raises.** Everything goes through `loop.py`, or the release of held keys dies with it.
- **Colours:** the raw picture is declared as BT.709 (`encode.COLOUR`). With the curve of sRGB the graphics chip lifts dark grey 31 to 41.
- **A buffer of the capture is written again once it is let go**, so `Encoder._in_use` keeps it until its picture has come out.
- **`pipewiresrc` joins the webcam** when its stream ends, unless both `stream-properties` and `format=BGRx` are there. The sound server hands out the
  microphone for an unknown name: `sound.py` takes the name from a fresh list, wants `.monitor` and checks what it got. PulseAudio (22.04) also
  moves a running recording to the default source, the microphone, when its output goes: then `sound.py` starts over.
- **A new pointer stands at 0, 0, in the hot corner of GNOME**, which holds the first movement out of it at x = 0. So every press and wheel first says once
  more where the pointer is (`Gate._there`).
- **Mutter refuses a capture that asks for more pictures a second than the monitor has** ("no more input formats"): `Desktop.refresh`.
- **The pipes of Mutter's clipboard do not wait**: `read()` answers `None` while the program still writes, so every third copy got no answer
  (`pipes.py`).
- **Mutter**: calls count only from the connection that made the session; a new session loses its first input (`Hands._ready`); it drops letters that the
  layout lacks without a word (`layout.py`); GNOME 42 may end the session at a change of the layout, 50 only the stream. A shell that dies says
  nothing, and PipeWire 0.3.48 reports no error: `mutter.py` watches the name on the bus.
- **GStreamer's thread and the main loop** share only a `deque(maxlen=1)`: a check and a write in two steps once lost the last picture for good.
- **X11**: one connection for each thread; GTK sets handlers of its own for errors and for the end of the server, so `calm()` comes again after it, else
  the child ends without `closed`; what a dead client held, and the letters on its spare keys, stay for ever (`keeper.py`).
- **Ctrl+Alt+F1 to F12, Power and Sleep** never go through: from a text console nothing leads back.
- **GStreamer loads one part at a time**, and NVIDIA's takes seconds: every element that the child newly uses has to stand in `cards.BEFORE`. An
  encoder of a card opens and closes only through `Cards.beside`.
- **`nvh264enc` of GStreamer 1.20** needs NV12 as BT.709 and answers a change of the bit rate with a key frame (`encode._PAYS`).
- **A GStreamer object whose signals lead back to its owner is never freed**, with its files: the owner lets go of it (`Encoder._end`, `Peer.close`),
  and a signal gets a number, never the pipeline (`mutter.py`, `sound.py`).
- **The direct path**: only number addresses reach `webrtcbin` (`.local` is looked up beside it), and no name, not even that of the STUN server;
  UPnP and TCP addresses are off (`ice.prepare`). Closing `video` or `ctl` ends the path, and a message of more than 64 KiB closes `ctl`
  (`rtc.LARGEST`).

## Tests

`VPC_XVFB=$HOME/.cache/vpc-xvfb/usr/bin/Xvfb vpc/.venv/bin/python -m pytest vpc/tests/test_screen_*.py -q -rs`. `test_screen_world.py` has the private
desktop, the window and the viewer; the real desktop is never touched. `vpc/tests/data/screen/measure.py` prints how long a key press takes until
the picture has changed in Chrome. A PC without WirePlumber uses the one unpacked in `VPC_TOOLS` (`~/.cache/vpc-tools`); without pipewire-pulse the
sound tests run a PulseAudio of their own. The Deskflow tests that need InputCapture skip below GNOME 45. The private GNOME opens its overview when its
start is over, on a busy PC seconds after it is on the bus; `desk.py` waits for it and closes it, or no key reaches the window.
