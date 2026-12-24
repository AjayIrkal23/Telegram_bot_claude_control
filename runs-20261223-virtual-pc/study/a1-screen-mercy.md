# A1: seeing and controlling mercy's three monitors (tried 23 December 2026, 01:35 to 02:15)

"Tried" means a command on mercy showed it. "Private" means it was tried in a throwaway headless GNOME Shell
(own D-Bus, own HOME, settings in memory, no system bus), so no click or key reached the real desktop.
"Source" means read in mutter 50.1, gnome-shell 50.1, systemd 259, WirePlumber or Face Guard code, not tried.

## 1. Recommendation

One small screen agent on mercy, run by `/usr/bin/python3` (gi: Gio, GStreamer, libsoup 3 with WebSocket). It talks to
`org.gnome.Mutter.ScreenCast` and `org.gnome.Mutter.RemoteDesktop`, sends one H.264 stream per watched monitor, converted
and encoded on the AMD graphics chip, and injects input through the same session. Nothing has to be installed.
The bot's venv (Python 3.12) has no `gi`, so the agent is a separate process.

Three things must be designed in from the start (section 5): Face Guard is locked whenever he is away, a careless
`pipewiresrc` can switch to the webcam, and Deskflow can send the input to the Windows laptop.

## 2. Exact calls

### Environment (tried)
`XDG_RUNTIME_DIR=/run/user/1000` is enough from a stripped environment (D-Bus uses `$XDG_RUNTIME_DIR/bus`, PipeWire the
same folder). With only `DBUS_SESSION_BUS_ADDRESS` PipeWire fails to connect. The system service sets neither.

### Monitors (tried)
`org.gnome.Mutter.DisplayConfig.GetCurrentState` gives the names. Use Mutter's, not the kernel's:

| Mutter name | kernel name | x position | screen |
|---|---|---|---|
| HDMI-3 | HDMI-A-3 | 0 | TCL, left |
| DP-4 | DP-4 | 1920 | Samsung, primary |
| HDMI-2 | HDMI-A-2 | 3840 | LG, right |

All are 1920x1080 at 60 Hz, scale 1, all on the NVIDIA card.

### Session (tried)
```
rd  = RemoteDesktop.CreateSession()                                 # /org/gnome/Mutter/RemoteDesktop
sid = Properties.Get(rd, 'org.gnome.Mutter.RemoteDesktop.Session', 'SessionId')
sc  = ScreenCast.CreateSession({'remote-desktop-session-id': <s sid>})
st  = sc.Session.RecordMonitor('DP-4', {'cursor-mode': <u 1>})      # 1 = pointer drawn into the picture
subscribe st signal PipeWireStreamAdded(u node_id)                   # before Start
rd.Session.Start()                                                  # starts the screencast too; 46 ms to the node
st Properties: Parameters -> {'position': (1920,0), 'size': (1920,1080), 'output-name': 'DP-4', ...}
later: RecordMonitor, then <stream>.Stream.Start() adds a monitor; <stream>.Stream.Stop() removes one
rd.Session.Stop()                                                   # also happens when the process disconnects
```
`RecordVirtual({'cursor-mode': ..})` also works (private): the reader's size request (for example 720x1280) creates a
monitor of that size and changes the layout. No dialog appears: frames arrived 25 to 45 ms later with nobody there.

### Video (tried)
```
pipewiresrc path=<node_id> keepalive-time=1000 stream-properties="p,node.dont-fallback=true,node.dont-reconnect=true"
 ! video/x-raw,format=BGRx,max-framerate=31/1
 ! vapostproc ! video/x-raw(memory:VAMemory),format=NV12            # phone: add width=1280,height=720
 ! vah264enc rate-control=cbr bitrate=4000 cpb-size=400 key-int-max=1024     # phone: bitrate=1500 cpb-size=150
 ! video/x-h264,profile=constrained-baseline,stream-format=byte-stream,alignment=au
 ! appsink emit-signals=true sync=false
```
- Keyframe for a viewer who joins: `appsink sink pad.push_event(GstVideo.video_event_new_upstream_force_key_unit(
  Gst.CLOCK_TIME_NONE, True, 1))`. It took 103 ms on a still screen; `keepalive-time` bounds it at 1 s.
- Every keyframe carries SPS and PPS; codec string `avc1.42C028`; colour BT.709 (the stream itself does not say so).
- `cursor-mode` 2 (position as metadata) is unusable: gnome-shell took a full core while such a stream was open,
  moving or not (measured with the pointer hidden). `pipewiresrc` cannot read that data anyway.

### Input on the `rd` session
| action | call | values |
|---|---|---|
| move | `NotifyPointerMotionAbsolute(s stream, d x, d y)` | 0..1919, 0..1079 of that stream; exact, clamped (private) |
| button | `NotifyPointerButton(i button, b down)` | 272 left, 273 right, 274 middle, 275 back (private) |
| wheel | `NotifyPointerAxisDiscrete(u axis, i steps)` | axis 0 vertical (+ is down), 1 horizontal (private) |
| touchpad scroll | `NotifyPointerAxis(d dx, d dy, u flags)` | pixels; send `flags=1` at the end (private) |
| physical key | `NotifyKeyboardKeycode(u code, b down)` | Linux evdev code, A = 30, Ctrl = 29 (private) |
| character | `NotifyKeyboardKeysym(u keysym, b down)` | only characters of the layout (`us`); Shift is added for you |
| any text | clipboard, then Ctrl+V | Devanagari, Kannada, emoji arrived intact (private) |

Clipboard (private, both directions):
```
EnableClipboard({})
SetSelection({'mime-types': <as ['text/plain;charset=utf-8','text/plain']>})
signal SelectionTransfer(mime, serial) -> SelectionWrite(serial) returns fd; write; close; SelectionWriteDone(serial, true)
PC to phone: signal SelectionOwnerChanged -> SelectionRead('text/plain;charset=utf-8') returns fd; read to the end
```
Real desktop: only pointer motions of 0 or 1 pixel were sent (there and back, some repeated at 30 to 60 Hz to force
frames), no clicks or keys. The idle timer (`org.gnome.Mutter.IdleMonitor.GetIdletime`) fell from over 1 s to 50 ms
after each one, also for a motion of 0.

### What the agent must watch
`Closed` on both sessions; `DisplayConfig.MonitorsChanged` (rebuild every stream); `NameOwnerChanged` for
`org.gnome.Mutter.ScreenCast`; GStreamer bus errors of each pipeline; Face Guard's state.

## 3. What works on which PC

| | mercy (GNOME 50, Wayland) | girni (GNOME 42, X11) |
|---|---|---|
| picture of each monitor, no question | yes (tried) | not studied here |
| pointer | yes (tried: motion; the rest private) | not studied |
| keys, buttons, wheel, clipboard | yes (private) | not studied |
| hardware H.264 | `vah264enc` on the AMD chip (tried) | not studied |
| locked GNOME screen, login screen | no (source) | not studied |

## 4. Measurements

Real monitors (they showed the Face Guard curtain, so a still picture):
- First picture 108 to 145 ms after `CreateSession`, for all three; keyframe 157 KiB each.
- Still screen: mutter sends no frames at all. With `keepalive-time=1000` about 1 frame and 0.05 KiB a second;
  three streams cost 1.3 % of one core (agent) and 0.5 % (gnome-shell). Picture age at the reader 5 to 8 ms.

Private compositor on the same NVIDIA card, 1920x1080, capped with `max-framerate=31/1`, 8 to 10 s each.
CPU is per cent of one core of 16. Scroll: all text moves. Worst: every line is new in every frame.

| encoder | fps | KiB/s scroll | KiB/s worst | encode delay | CPU agent + shell |
|---|---|---|---|---|---|
| vapostproc + vah264 qp 28 | 30 | 211 | 510 | 11.6 ms | 6 + 8 |
| vapostproc + vah264 cbr 4000 | 30 | 405 | 520 | 11.6 ms | 6 + 8 |
| same, 720p cbr 1500 | 30 | 144 | 207 | 7.6 ms | 6 + 8 |
| videoconvert + vah264 qp 28 | 30 | 215 | (qp 23: 689, qp 33: 356) | 12 ms | 14 + 8 |
| DMA-BUF via NVIDIA GL + vah264 qp 28 | 30 | 207 | not run | 9.2 ms | 8 + 3 |
| x264 ultrafast qp 28 | 30 | 242 | 241 | 5 ms | 37 to 41 + 8 |
| NVENC through ffmpeg qp 28 | 30 | 100 | 805 | not measured | 14 (+3 ffmpeg) + 8 |
| JPEG quality 75 / 50 | 30 | 14557 (q75) | 10293 (q50) | 6.5 ms | 21 + 8 |

- Typing (one line growing): 10 frames a second; 1 KiB/s (vah264 qp 28), 67 (cbr 4000), 75 (x264).
- Text sharpness (PSNR of the brightness, one synthetic text frame): vah264 qp 23 43.3 dB, qp 28 38.4, qp 33 33.4,
  cbr 4000 42.5; x264 ultrafast qp 23 30.5, qp 28 29.7, cbr 4000 32.5. x264 is not the fallback to prefer for text.
- Delay parts (private): input to application 7.7 ms median; input to changed frame at the reader 7 to 11 ms; encode
  11.6 ms. About 20 ms on the PC, before network and decoding.
- At 60 Hz content only 40 to 43 fps arrive, because mutter drops a frame that comes sooner than 1/max-framerate
  after the last one. `max-framerate=30/1` gave 23 fps, `31/1` gave 29.8. Do not plan 60 fps.

## 5. Face Guard, the webcam and Deskflow

- **Face Guard is locked now** (`GET http://127.0.0.1:8765/api/status`: `locked`, `absent`, since 22 December 13:00).
  Its overlay is a fullscreen window on every monitor with the pointer set to none (source). So a remote viewer sees the
  curtain, and that is very likely why no pointer appeared in any real stream here.
- **Its input lock does not hold injected input** (source, not tried): it grabs kernel devices (`EVIOCGRAB`), and
  mutter's virtual devices are not kernel devices. Input would reach the compositor under the curtain, shortcuts such as
  Super included. The agent must not inject while the state is `locked`.
- Design: before control read the status; if locked, ask for the PIN, then `POST /api/unlock` with `X-Face-Guard: 1` and
  `X-Face-Guard-Source: telegram`. That also pauses auto-lock for its override time (repeat to extend). On leaving,
  `POST /api/lock` if it was locked before.
- **Webcam fallback** (happened once, 01:45:47): a reader pointed at a removed stream was linked by WirePlumber to the
  default video source, the USB camera. It was refused only because Face Guard was using the camera. With both `stream-properties`
  above and `format=BGRx` (no webcam offers it), a removed or wrong node gives an error and nothing else (tried).
- **Deskflow** runs on mercy and passes the pointer to the Windows laptop over the right edge of HDMI-2. While it is
  there, mutter's input capture takes every event, injected ones too (source), so typing would land on the laptop.
  Super+Shift+Escape cancels a capture (not tried). Use absolute motion only. No laptop was connected tonight.

## 6. Locked, blank, unplugged, session ended

- **GNOME lock screen** (source): gnome-shell calls `inhibit_remote_access()`: every session is closed and
  `CreateSession` fails with "Session creation inhibited". `loginctl unlock-session <id>` needs no password for the
  session's own user (logind), and gnome-shell obeys it; gate it behind the PIN. `<id>` is the `seat0` line of
  `loginctl list-sessions` (2 tonight).
- **Blank**: mercy has `idle-delay 0`, screen lock off and no suspend on AC (tried), so nothing blanks by itself. With
  monitors in power save mutter still paints every 100 ms (source), so capture should continue at up to 10 fps.
- **Unplugged or layout changed**: mutter closes the stream of every monitor whose position, size or scale changes,
  and of one that is gone (source). Private: after a layout change the moved monitor's reader got
  `defined target not found`; the session stayed; a monitor that was only disabled kept streaming its old area.
  So on `MonitorsChanged` drop all streams and record again in the same session (adding streams works).
- **Compositor gone** (private, killed): readers error within 0.05 s, the bus name disappears, input calls fail with
  `ServiceUnknown`. Wait for the name and start again. After a logout the login screen belongs to user `gdm` and
  this agent cannot see it; after a reboot autologin brings the session back. The bot starts before the desktop.

## 7. Traps

1. `pipewiresrc path=` is a node id, `target-object=` an `object.serial`. Without video caps behind it, linking fails
   with `target not found`. Always use the caps and properties of section 2.
2. Releasing a key that is not down is a D-Bus error. Keep a list of held keys and buttons; release them when the
   viewer drops or is silent for 2 s. After `Stop()` or a crash new input is clean, but an application may never get
   the release.
3. Private compositor: the first events of a new session were lost until the virtual devices existed. Send a motion of
   0, then press and release keycode 240, then wait 100 ms. Not checked on mercy.
4. The service uses `KillMode=process`: a child agent survives a bot restart with its session open. Make it exit when
   its pipe to the bot closes.
5. GNOME shows a screen sharing indicator in the top bar while a session runs; a click on it closes the session (source).
6. H.264 encoders shift timestamps (x264 by 1000 hours); do not match frames by timestamp.
7. The AMD chip cannot import NVIDIA DMA-BUF (`no more input formats`). Use normal memory.
8. A touch device makes mutter hide the pointer (source). Turn phone touches into pointer events, not `NotifyTouch*`.

## 8. Not possible

- Mutter gives no picture and takes no input on the lock screen or the login screen.
- There is no call that returns the pointer position.
- A character that the keyboard layout lacks cannot be typed by keysym (é, €, क, 😀 vanished without an error).
- A steady 60 fps from 60 Hz monitors with normal memory.

## 9. Alternatives looked at

- **gnome-remote-desktop 50.2** is installed, off, with no certificate or credentials (tried). RDP only; it needs a
  certificate, a password kept in the TPM or keyring, port 3389 and an RDP gateway for a browser (guacd or IronRDP).
  It uses the same Mutter calls, so desktop sharing stops on the lock screen too. Not recommended.
- **ffmpeg kmsgrab** fails as `mercy` ("No handle set on framebuffer"). As root it reads one monitor's scanout, through
  `hwmap=derive_device=vulkan,hwdownload` (about 26 fps, 11 % of a core), without the pointer. It would show lock and login
  screens, but needs a root helper and gives no input.
- `/dev/uinput` is writable by `mercy` (rule of `steam-devices`), a second input path without root. Face Guard grabs
  such devices within 1 s, and at the login screen the right moves to `gdm`.

## 10. To install

Nothing for the recommended way. Only for NVENC inside GStreamer or for WebRTC: `gstreamer1.0-plugins-bad`
(1.28.2, mercy, brings `nvh264enc`, `h264parse`, `webrtcbin`).

## 11. What the other parts must know

- Mini App: it gets Annex B access units (H.264 constrained baseline), one stream per monitor; request a keyframe on
  every (re)connect; still screens send almost nothing, so no data does not mean disconnected.
- It sends positions per monitor in that monitor's pixels, button codes, wheel steps, evdev key codes for real
  keyboards (from `KeyboardEvent.code`) and plain text for phone keyboards (pasted through the clipboard).
- It should draw its own pointer mark at the position it sends, for zero felt delay.
- Network: plan 1.5 Mbit/s for a phone (720p) and 4 Mbit/s for a computer (1080p) per watched monitor.
- Bot and PIN: unlocking Face Guard or GNOME is a PIN action. The unit needs `Environment=XDG_RUNTIME_DIR=/run/user/1000`,
  or the agent sets it itself.

## 12. Open points

- Pointer in the real streams with Face Guard unlocked, and any real lock or unlock: not tried (he was asleep).
- Network delay, decoding inside Telegram's web views, audio: not studied.

## 13. How it was tried (scripts in `/tmp/claude-1000/s/913393529009/scratchpad/a1/`, temporary)

```
./svc.sh python3 oneframe.py        # svc.sh = env -i with HOME, PATH, XDG_RUNTIME_DIR, DBUS address
  -> start->PipeWireStreamAdded 46 ms; DP-4/HDMI-3/HDMI-2 1920x1080 first frame after 25..43 ms
./svc.sh python3 real_enc.py va     -> first picture 122/108/145 ms; forced keyframe 103 ms, 158 KiB
./svc.sh python3 idle_inject.py     -> relative 0,0: idle before 24634 ms, after 50 ms
./svc.sh python3 cursor_probe.py    -> "cursor id=0" on all three; gnome-shell 101 % of a core
./sandbox.sh ./run_inject.sh        -> buttons [1,3,2,8]; keysym "aB?~é€क😀" -> entry 'aB?~'; paste matches True
MODE=scroll ./sandbox.sh ./run_bench.sh 10 vapp-q28@30 ...   (also MODE=churn, MODE=type)
MONITORS="--virtual-monitor 1920x1080 --virtual-monitor 1280x720" ./sandbox.sh ./run_life.sh
./svc.sh python3 vanish.py          -> after Stream.Stop: "defined target not found", 0 camera log lines
```
Left behind: nothing running and no stream objects (checked); pictures were held in memory, the one saved synthetic
frame is deleted. WirePlumber logged errors during the wrong-link tries; it and PipeWire were not restarted and work.
