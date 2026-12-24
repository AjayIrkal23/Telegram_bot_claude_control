# Screen: all monitors live, with mouse, keyboard, touch, clipboard and sound

Part of [SPEC.md](SPEC.md). Two packages: "screen on the PC" and "screen view in the app". Wire format: [contracts.md](contracts.md) 14.
Background with trial code and figures: `/home/mercy/.claude/runs/20261223-virtual-pc/study/a1-screen-mercy.md`, `a2-screen-girni.md`,
`study/a2-trials/`, `research/r4-remote-screen-web.md`, `research/r5-gnome-remote.md`, `research/r1-mini-apps.md`.

## 1. What he sees

Phone:

```
[‹]  (M) mercy · Samsung ▾ · Direct            [⛶]     3 px frame and name chip in the line colour
┌──────────────────────────────────────────────┐
│               picture (letterboxed)          │
└──────────────────────────────────────────────┘
[Esc][Tab][Ctrl][Alt][Super][Shift][← ↑ ↓ →][…]        key row, only with the phone keyboard
[Trackpad ▾] [Keyboard] [Clipboard] [Monitors] [More]
```

Computer (box from 960 px): the picture, and a right panel: **Monitors** (each one, plus **All**), **Quality** (Auto, Sharp text, Smooth),
**Keys** (Alt+Tab, Super, Ctrl+Alt+Del, Ctrl+W, Ctrl+Alt+T, Print screen, Lock), **Clipboard** (Paste to PC, Copy from PC), **Listen** (mercy),
**Relative mouse**, **Open in browser** (Telegram only), and the badge "Keyboard goes to mercy".

**Monitors**: one at a time, or **All**: one stream per monitor (640 px, 10 fps each), laid out as on the desk (mercy: TCL left, Samsung
middle, LG right); a tap or click on one opens it. girni shows only its real monitor (the board outputs are hidden).

States (each with its one next step):

| State | Shown |
|---|---|
| connecting | the last picture greyed, "Connecting…"; after 10 s [Retry] |
| still screen | nothing special: no frames is normal |
| desktop locked (GNOME) | "mercy's desktop is locked." [Unlock] (`power.unlock`, held + PIN), then reopens |
| Face Guard locked (mercy) | the curtain picture, banner "Face Guard is locked. Your input is held." [Unlock Face Guard] (`guard.unlock`) |
| view only (girni) | banner "Looking only." [Take control]; a notice on girni's screen says somebody watches |
| a colleague at the desk (girni) | "A person is using girni. Input is held." [Take over]; after it, a small chip stays while they type |
| nobody logged in | "Nobody is logged in at girni, so there is no desktop." |
| monitor gone / layout changed | reopens by itself on the new layout |
| slow path | badge "Through the server (about 0.4 s)"; "Direct" when WebRTC runs |
| app hidden, `deactivated` | `pause`; `resume` on return. After 60 s away the PC has locked again what the app had unlocked (contracts 7), and the "locked" row above shows |
| unlock ran out | the unlock sheet over the last picture |
| codec | "This app cannot show the screen here. Open in a browser." (when no test decode works) |

## 2. Phone: fingers (trackpad mode by default, "Touch" mode as an option)

| Gesture | Trackpad mode | Touch mode |
|---|---|---|
| one finger moves | pointer moves, with acceleration | scroll |
| tap, double tap | click, double click at the pointer | at the finger |
| tap, then hold and move | left drag | left drag |
| hold 500 ms still (haptic) | right click | right click |
| two-finger tap / three-finger tap | right / middle click | same |
| two-finger drag | scroll, natural direction | pan the view |
| pinch | zoom the view only (never sent) | same |
| pointer near the edge while zoomed | the view follows | — |

Movement slop 8 px, tap up to 250 ms, second finger within 250 ms. A **drag lock** button. When zoomed in, the PC sends the visible part at
1:1 (`rate {maxw}` up to the monitor width). The surface has `touch-action: none; user-select: none; -webkit-touch-callout: none`; use Pointer
Events with `setPointerCapture`; handle `pointercancel` as release.

**Mouse area with an edge he can drag** (his order of 23 December: "I can drag up and down the mouse area [...] selecting the edges to make it
adjustable"). In trackpad mode the page is divided into the picture and a mouse area below it; sideways the mouse area is at the right. The edge
between them is a handle (`role="separator"`, focusable, arrow keys move it by 5 %, `aria-valuenow`): a fine line to see, 44 px to touch.

- Dragging moves the edge with the finger, without a delay. Up to the height at which the whole monitor fills the width, the picture is shown whole. When he gives it more, it
  comes closer instead of leaving empty bars: it fills the height, the view follows the pointer softly, and a small map of the whole monitor with
  the visible part stands in the corner that the pointer is not in (tap or drag on it moves the view; it goes after 2 s without a movement).
  Pinching still works and wins until the edge is moved again. [Whole] in "More" turns this off for this PC (part of the design he chose at 11:02). The mouse area goes from 15 %
  to 80 % of the free height (sideways: width). Below 15 % it closes; then the picture itself is the trackpad, and the handle stays at the edge.
- It snaps lightly within 12 px of 25, 50 and 75 %. A double tap returns to the default: upright the edge lies right below the
  whole picture at full width, so that no empty strip is left; sideways the mouse area has 30 %.
- The place is kept on the device for each PC, for upright and sideways separately. With the phone keyboard open the mouse area shrinks to what
  is left, at least 15 %, and returns to its place afterwards.
- A drag that began on the handle never moves the PC's pointer or clicks, and one that began on the mouse area never moves the edge.
- While dragging no new `rate` is sent; one is sent 200 ms after the end, so that the stream is not started anew at every step.
- On the computer the right panel is adjustable at its edge in the same way (240 to 480 px, double click for the default).

- **[Left] and [Right]** stand at the bottom of the mouse area, as in the design he chose, at least 48 px high. Each is a real mouse button: down with
  the finger, up when it leaves or the line dies, so that one finger holds [Left] while another one moves, and a double tap is a double click. They
  go when the area is lower than 120 px; tapping and holding on the area works all the same. For a left-handed PC they change places with its setting.

Tests: both limits, closing and opening, snapping, double tap, kept per PC and direction, keyboard open, no input to the PC from the handle, one
`rate` per drag, keys; at 360 x 640, 430 x 932 and 844 x 390.

Phone keyboard: a hidden textarea focused inside the tap on [Keyboard] (autocorrect, capitalisation off). Android sends `keyCode 229` and no
usable `code`: read `input` and composition events, keep one space in the field so that Backspace still fires, send `text` and `tap
{code: "Backspace"}`. Key row (the name of the Super key from `useSystem`, contracts 24): one tap latches Ctrl, Alt, Super, Shift for the next key, two taps lock; arrows repeat while held; F1-F12 and
the combos in "…". Every button `preventDefault()`s `pointerdown` so the keyboard stays.

## 3. Computer: mouse and keyboard

- Mouse: absolute; `pointermove` mapped to 0..1 of the drawn picture (not the element), at most one `mv` per 8 ms; `btn` with the browser's
  numbering; `contextmenu` and side buttons prevented. Wheel with `{passive: false}`, `deltaMode` kept; a trackpad pinch (`wheel` with
  `ctrlKey`) zooms the view.
- **Relative mouse** switch: `requestPointerLock({unadjustedMovement: true})` (retry without), asked in the same click before full screen; the
  app keeps the pointer position and still sends absolute `mv`.
- Keys: `KeyboardEvent.code` as `key {code, down}`; `preventDefault` on everything except Ctrl+V / ⌘+V, whose `paste` event sends `paste {s}`.
  A Mac switch "⌘ acts as Ctrl". `release` on `blur`, `visibilitychange`, lost pointer lock and leaving.
- The capture badge: keys go to the PC only while the picture has focus; without focus the picture is covered with "Click to control mercy"
  (in Telegram Web, typing elsewhere would land in the chat).
- Full capture (Alt+Tab, Super, Ctrl+W): only in Chrome or Edge at the browser door: full screen, then `navigator.keyboard.lock()` with no
  argument; a long Esc leaves. In Telegram these keys are buttons.
- Clipboard to the PC: paste; on phones a paste box. From the PC: [Copy from PC] sends `copy`, the answer `clip` shows the text with
  [Copy], which calls `navigator.clipboard.writeText` inside that tap.

## 4. Picture and sound in the app

- Codec test at start: decode one built-in key frame per codec (not `isConfigSupported`, which lies). `VideoDecoder` with
  `{codec, optimizeForLatency: true}` (Annex B, no `description`); draw on a `desynchronized`, `alpha: false` canvas; close every frame; send
  `ack {seq}` after drawing. JPEG: `createImageBitmap(new Blob(...))`. On decoder error or after being hidden: new decoder, `keyframe`.
- Pointer: drawn by the app. girni: the PC's cursor image at the PC's position (absolute mode: CSS `cursor: url(data:…) hx hy` so the local
  pointer looks remote with no lag). mercy: the picture contains the pointer; the app adds a small ring at the position it sends.
- Sound (mercy): [Listen] tap starts `AudioContext` + `AudioDecoder` (`opus`), 60 ms buffer; without `AudioDecoder` the button is absent.
  Off every time the screen is opened.
- WebRTC per contracts 14.3; show "Direct" or "Through the server".

## 5. The PC side (`vpc/screen/`, `vpc/agent/areas/screen.py`)

The agent area answers `screen.open` with a ticket (30 s, once), serves the topic `monitors` (names, places and sizes as the backend of this PC
reports them; girni without the board outputs), accepts `/ws/screen`, starts one child per monitor (contracts 14.4), passes its output and the
messages of the socket, and kills it on socket close, on a lock and at the end of the app unlock (SIGTERM, after 2 s SIGKILL). It writes the audit
lines `screen_open` and `screen_close` (`{monitor}`) with `root.log`. At most 4 children. The config key `screen_cmd` (default the child) exists so
tests can put a fake child there.

The child, not the area, obeys what the app sends, because on the direct path only the child sees it. The area acts on what the child reports (type 3
of contracts 14.4): `pause` and `resume` become `ctx.paused(True)` and `ctx.paused(False)`, `audio` with `on` the audit line `listen`. While Face
Guard is `locked` on mercy (`face_guard.call("GET", "/api/status")` before the start and every 2 s) it tells the child to `hold`. Unlocking and
locking again is not its job: the actions `power.unlock` and `guard.unlock` belong to other areas, and the agent core locks again (contracts 7).
`view_only` and `notice` of the child come from `ctx.switches`, so girni opens for looking only and with its notice.

**Wheel, both backends:** the child adds up the deltas per axis and sends one notch per 100 px or 3 lines, a page as 3 notches; what is left over
counts for the next message. Positive is down and right.

**mercy (`mutter.py`)**: one Gio session-bus connection per child. `RemoteDesktop.CreateSession` → `ScreenCast.CreateSession({
'remote-desktop-session-id'})` → `RecordMonitor(connector, {'cursor-mode': 1})`, subscribe `PipeWireStreamAdded` before
`RemoteDesktop.Session.Start`. Pipeline:

```
pipewiresrc path=<node> keepalive-time=1000 stream-properties="p,node.dont-fallback=true,node.dont-reconnect=true"
 ! video/x-raw,format=BGRx,max-framerate=31/1 ! vapostproc ! video/x-raw(memory:VAMemory),format=NV12[,width,height]
 ! vah264enc rate-control=cbr bitrate=4000 cpb-size=400 key-int-max=1024 b-frames=0 ref-frames=1
 ! video/x-h264,profile=constrained-baseline,stream-format=byte-stream,alignment=au ! appsink sync=false
```
Key frame on demand with `GstVideo.video_event_new_upstream_force_key_unit`. Input: `NotifyPointerMotionAbsolute(stream, x, y)` (stream pixels),
`NotifyPointerButton(272 left, 273 right, 274 middle, 275 back, 276 forward, down)`, wheel `NotifyPointerAxisDiscrete(axis, notches)` (axis 0
vertical, 1 horizontal), `NotifyKeyboardKeycode(evdev, down)`, `NotifyKeyboardKeysym` for layout characters; clipboard by
`EnableClipboard`/`SetSelection`/`SelectionRead`. Before the first input: motion of 0, tap of keycode 240, wait 100 ms, then **take the pointer back
from Deskflow**: tap Super+Shift+Escape (evdev 125, 42, 1; Mutter's `cancel-input-capture`). Deskflow passes mercy's pointer on to the Windows laptop,
and while it is there Mutter hands injected input to the laptop too: his clicks would do nothing on mercy, and what he types, passwords included,
would land on the laptop. Send it again before input that follows a pause of 60 s; without a capture it does nothing. Release held keys before
stopping (releasing a key that is not down is an error). `Closed` or `MonitorsChanged`: report and end. Use Mutter's connector names (`DP-4`,
`HDMI-2`, `HDMI-3`), never the kernel's. Keep the desktop awake while a stream runs, on both PCs: `org.gnome.SessionManager.Inhibit(…, 12)`, given
back with `Uninhibit` on `pause` and at the end. Never use `cursor-mode 2` (a full core of gnome-shell).

**girni (`x11.py`)**: monitors from `xrandr --listmonitors` (never the root window, which is wider than the monitor). Pipeline:

```
ximagesrc use-damage=false show-pointer=false startx… endx… ! video/x-raw,framerate=30/1 ! videoconvert ! video/x-raw,format=BGRA
 ! nvh264device1enc preset=low-latency-hq zerolatency=true rc-mode=cbr bitrate=4000 gop-size=-1 ! h264parse config-interval=-1
 ! video/x-h264,stream-format=byte-stream,alignment=au ! appsink sync=false
```
(`CUDA_DEVICE_ORDER=PCI_BUS_ID`, device 1 is an idle A2; on failure `x264enc tune=zerolatency speed-preset=veryfast scenecut=0`, then VP8,
JPEG.) Set `XSetErrorHandler` to a handler that returns 0 (a resize otherwise kills the process). Input through `libXtst` with ctypes and
`XSync`: `XTestFakeMotionEvent` (monitor offset added), `XTestFakeButtonEvent` (1/2/3/8/9, wheel 4-7 per notch), `XTestFakeKeyEvent(evdev +
8)`; text: keysym via `XkbKeycodeToKeysym`, else a least-recently-used pool of spare keycodes (never reuse one within 100 ms), restored at the
end. Cursor: `XFixesGetCursorImage` + `XFixesSelectCursorInput`. Presence: XI2 raw events whose source is not an XTEST device; an XTEST raw event
while we send nothing means that another remote tool is working, and counts as somebody at the desk too. Clipboard: GTK with a main loop while
owning. Notice on girni's screen: `notify-send` at start and end when `screen_notice`. Block `Ctrl+Alt+F1…F12`.

`keymap.py`: `KeyboardEvent.code` → evdev for every key of a 105-key keyboard plus media keys (from Chromium's `dom_code_data.inc`); X11 = evdev + 8.

**WebRTC (`rtc.py`)**: `webrtcbin` with `stun-server stun://stun.cloudflare.com:3478`, the browser offers, data channels as contracts
14.3. It needs the three GStreamer packages of install.md 1; everything else of the screen works without them. So `GstWebRTC` is looked up only
when a viewer offers WebRTC, and the modules import without it.

## 6. Tests

PC: `keymap` covers every code the app sends; a fake child session checks frame headers, ack window (raw frames dropped, never encoded deltas), and
that at 30 fps with acknowledgements 0.36 s late at least 28 frames a second still go out; bitrate steps, dead-man release after 2 s, release on EOF;
`pause` ends the frames and gives the inhibitor back, `resume` takes both up again with a key frame; with girni's switches in `ctx.switches` the
child's config says `view_only` and `notice` true, with mercy's false; wheel deltas of 40, 40 and 40 px make one notch down. **On both paths**, over
the socket and over an open `ctl`: `pause` and `resume` reach `ctx.paused`, sound writes `listen` once, and while Face Guard is locked no input comes
through and a held key is released.

The X11 backend against `Xvfb` (key press/release, Unicode through spare keycodes, resize does not kill). mercy has no Xvfb, and without it girni's half
would stay untried: unpack it without installing it (`apt-get download xvfb`, `dpkg-deb -x` into a scratch folder) and give the path in `VPC_XVFB`. The
Mutter backend against a private headless GNOME Shell (`dbus-run-session gnome-shell --headless --virtual-monitor 1280x720`): a click and a key arrive in
a test window, and Super+Shift+Escape goes out before them. WebRTC: a loop between two `webrtcbin` in one process carries a key frame and a `ctl`
message.

`vpc/.venv` has no `gi`: every test of Mutter, `ximagesrc`, GTK or WebRTC starts its code with `/usr/bin/python3`. A test that lacks its program is
skipped with the reason, but on mercy, where all of them are there, a skip is a failure.

App: gesture recogniser (every row of section 2), coordinate mapping with letterboxing, wheel modes, key latching, release on blur; end to end
with a fake child that sends JPEG and VP8. On the real devices (owner, morning): phone touch and keyboard, Telegram Desktop or Web with mouse
and keys, sound, all three monitors.
