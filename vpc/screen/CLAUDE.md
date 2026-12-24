# `vpc/screen/`: the live picture of one monitor for one viewer

The agent (`vpc/agent/areas/screen.py`) starts one process `main.py` for each monitor that somebody watches and talks with it through its pipes
(contracts 14.4). It runs under `/usr/bin/python3`, because only that has `gi`, on Python 3.10 to 3.14 and GStreamer 1.20 to 1.28.

```
main.py ─ session.py (joins everything) · paths.py (socket or direct path: what goes where) · loop.py (every call on the main loop)
   picture: mutter.py (Wayland) or grab.py + x11.py (X11) → video.py (which picture, when) → encode.py (recipes.py) → frames.py or rtc.py
   input:   input.py (the only gate: who may, what is held) → mutter_input.py (line.py, layout.py) or x11_input.py
   beside:  flow.py (window, bit rate) · sound.py · presence.py · desktop.py (D-Bus) · keeper.py (X11: lets go after a crash)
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

## Traps

- **GLib throws away a timer or a watch whose Python function raises.** Everything goes through `loop.py`, or the release of held keys dies with it.
- **Colours:** the raw picture is declared as BT.709 (`encode.COLOUR`). With the curve of sRGB the graphics chip lifts dark grey 31 to 41.
- **A buffer of the capture is written again once it is let go**, so `Encoder._in_use` keeps it until its picture has come out.
- **`pipewiresrc` joins the webcam** when its stream ends, unless both `stream-properties` and `format=BGRx` are there. The sound server hands out the
  microphone for an unknown name: `sound.py` takes the name from a fresh list, wants `.monitor` and checks what it got.
- **A new pointer stands at 0, 0, in the hot corner of GNOME**, which holds the first movement out of it at x = 0. So every press and wheel first says once
  more where the pointer is (`Gate._there`).
- **Mutter refuses a capture that asks for more pictures a second than the monitor has** ("no more input formats"): `Desktop.refresh`.
- **The pipes of Mutter's clipboard do not wait**: `read()` answers `None` while the program still writes, so every third copy got no answer
  (`pipes.py`).
- **Mutter**: calls count only from the connection that made the session; a new session loses its first input (`Hands._ready`); it drops letters that the
  layout lacks without a word (`layout.py`); GNOME 42 ends the session at every change of the layout, 50 only the stream.
- **X11**: one connection for each thread; GTK sets its own error handler, so `calm()` comes again after it; what a dead client held stays down for ever.
- **Ctrl+Alt+F1 to F12, Power and Sleep** never go through: from a text console nothing leads back.

## Tests

`VPC_XVFB=$HOME/.cache/vpc-xvfb/usr/bin/Xvfb vpc/.venv/bin/python -m pytest vpc/tests/test_screen_*.py -q -rs`. `test_screen_world.py` has the private
desktop, the window and the viewer; the real desktop is never touched. `vpc/tests/data/screen/measure.py` prints how long a key press takes until
the picture has changed in Chrome.
