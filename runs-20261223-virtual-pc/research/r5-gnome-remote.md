# r5: GNOME's own ways to a remote desktop on mercy (50.1, Wayland) and girni (42.9, X11)

Studied 23 December 2026, about 01:50 to 02:25. Nothing was typed, clicked, locked or switched on either PC and no picture was stored.
Trials: short Mutter screen-cast sessions with frames counted into `fakesink` (GNOME showed its sharing mark for those seconds), one transient system unit on mercy,
one idle inhibitor taken and dropped. One girni trial hung and was ended by its time limit; no session or process was left on either PC (checked).
Marks: **run** = output from that PC; **source** = read in code at the installed version; **mine** = my conclusion.

## 1. Answer

Use Mutter's D-Bus API directly (`org.gnome.Mutter.RemoteDesktop` with `ScreenCast`), the API gnome-remote-desktop itself uses. It exists on both
PCs and showed no prompt. A process needs only `XDG_RUNTIME_DIR` and `DBUS_SESSION_BUS_ADDRESS` (**run** on mercy from a system unit, on girni over ssh).
Frames come through PipeWire into GStreamer, input goes through the `Notify*` calls. It does **not** work while the screen is locked or at the login screen;
the app must detect the lock, unlock through logind after the PIN, and then create the sessions. The portal and gnome-remote-desktop add nothing here.
The API is private: "No compatibility between versions are promised" (RemoteDesktop XML, line 10).

## 2. Versions and sources

| | mercy (**run**) | girni (**run**) |
|---|---|---|
| mutter / gnome-shell | 50.1-0ubuntu2.5 (2.6 is offered) / 50.1 | 42.9 / 42.9 |
| gnome-remote-desktop, libei | 50.2 (disabled), 1.5.0 | 42.9 (disabled), none |
| PipeWire, GStreamer | 1.6.2, 1.28.2 | 0.3.48 (media-session), 1.20.x |
| portal / portal-gnome | 1.21.1 / 50.0 | 1.14.4 / 42.1 |
| NVIDIA, systemd | 595.112.07, 259 | 550.144.03, 249 |

Newest upstream today (git tags): mutter 51.2 and 50.7, gnome-remote-desktop 51.1 and 50.2, libei 1.6.0.
File references below mean these trees (add the path to the address):
- M50 `https://gitlab.gnome.org/GNOME/mutter/-/blob/50.1/` (8e9bb80, 2026-04-14); M42 `.../mutter/-/blob/42.9/` (78248ea, 2023-03-19)
- S50 `https://gitlab.gnome.org/GNOME/gnome-shell/-/blob/50.1/` (e0fdc4c); S42 `.../42.9/` (ce669ef). Ubuntu's installed JS on both PCs has the same lock logic (**run**, `gresource extract`).
- G50 `https://gitlab.gnome.org/GNOME/gnome-remote-desktop/-/blob/50.2/` (60423c8, 2026-07-01); G42 `.../42.9/`
- PW `https://gitlab.freedesktop.org/pipewire/pipewire/-/blob/1.6.2/src/gst/`; portal `https://github.com/flatpak/xdg-desktop-portal/blob/1.21.1/`
- logind `https://github.com/systemd/systemd/blob/v259/src/login/logind-session-dbus.c` (and v249)

## 3. What works on which PC

| Function through GNOME | mercy | girni | How known |
|---|---|---|---|
| See each monitor | DP-4, HDMI-2, HDMI-3 | DP-3 | run (1 monitor cast per PC) |
| Pointer, buttons, wheel, keys | yes | yes | methods present (run, XML); nothing injected |
| Touch events (`SupportedDeviceTypes`) | 7 = yes | 3 = no | run |
| Type any Unicode by keysym | no, current layout only (`us`) | yes, through spare keycodes | source |
| Clipboard methods | present | present | XML; not tried |
| `ConnectToEIS` (libei) | yes | no | run / XML |
| Portal RemoteDesktop | v2, restore token after one dialog | v1, dialog every time | run + source |
| gnome-remote-desktop | RDP: sharing, headless, remote login | sharing only (RDP, VNC) | README, source |
| See or control the lock or login screen | no | no | source |
| Unlock from outside, no password | yes | yes | source; not tried |
| Hardware H.264 from the frames | `vah264enc` (AMD) | `nvh264enc` | run |
| Pointer drawn into the picture | yes | yes, moves in 100 ms steps | source |

Layout on mercy, left to right: HDMI-3 (x=0), DP-4 (x=1920, primary), HDMI-2 (x=3840), all 1920x1080@60 at scale 1 (**run**, `GetCurrentState`).

## 4. Recommended way: exact calls

```
env  XDG_RUNTIME_DIR=/run/user/1000  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus      (both PCs: uid 1000)
run  /usr/bin/python3 (the bot venv on mercy cannot import gi); one Gio session-bus connection for the session's whole life

RD = org.gnome.Mutter.RemoteDesktop  /org/gnome/Mutter/RemoteDesktop
SC = org.gnome.Mutter.ScreenCast     /org/gnome/Mutter/ScreenCast
1 rd  = RD.CreateSession() -> o
  sid = Properties.Get(rd, "org.gnome.Mutter.RemoteDesktop.Session", "SessionId") -> s
2 sc  = SC.CreateSession(a{sv}{"remote-desktop-session-id": <s sid>, "disable-animations": <b true>}) -> o
  for each connector from DisplayConfig.GetCurrentState:
     st = sc:ScreenCast.Session.RecordMonitor(s connector, a{sv}{"cursor-mode": <u 1>}) -> o     (0 hidden, 1 embedded, 2 metadata)
     subscribe st:ScreenCast.Stream "PipeWireStreamAdded"(u node_id)
     st property "Parameters" -> position, size (42 and 50); output-name, mapping-id (50 only)
3 rd:Session.Start()          (never ScreenCast.Session.Start: "Must be started from remote desktop session", run on both)
4 per watched monitor, one GStreamer pipeline:
  mercy: pipewiresrc path=N do-timestamp=true keepalive-time=100 ! video/x-raw,format=BGRx,max-framerate=30/1 !
         vapostproc ! video/x-raw(memory:VAMemory),format=NV12 ! vah264enc ! appsink
  girni: pipewiresrc path=N do-timestamp=true keepalive-time=100 ! video/x-raw,format=BGRx,max-framerate=30/1 !
         videoconvert ! video/x-raw,format=NV12 ! nvh264enc ! appsink
5 input on rd:Session:  NotifyPointerMotionAbsolute(s stream_object_path, d x, d y)   x,y = pixels of that monitor's frame
  NotifyPointerButton(i evdev, b down)   272 left, 273 right, 274 middle, 275 back, 276 forward
  NotifyPointerAxis(d dx, d dy, u flags) 10.0 = one wheel notch; flags 1 finish, 2 wheel, 4 finger, 8 continuous
  NotifyPointerAxisDiscrete(u axis (0 vertical, 1 horizontal), i steps (not 0))
  NotifyKeyboardKeycode(u evdev, b down)  KEY_A = 30     NotifyKeyboardKeysym(u keysym, b down)
  clipboard: EnableClipboard(a{sv}); SetSelection(a{sv}{"mime-types": as}); on SelectionTransfer(mime, serial):
     SelectionWrite(serial) -> fd, write, SelectionWriteDone(serial, true); SelectionRead(mime) -> fd
6 end: release every held key and button, then rd:Session.Stop(). Listen for "Closed" at all times.
```

Encoder chains proven (**run**): `BGRx ! vapostproc ! NV12 ! vah264enc` and `BGRx ! videoconvert ! NV12 ! nvh264enc`, both H.264 byte-stream, one access unit per buffer.
`keepalive-time` and `max-framerate` were proven separately (the cap on girni only), not inside one encoder chain.

Why these details matter (**source**):
- Notify calls and `Start` are accepted only from the D-Bus name that created the session (M50 `src/backends/meta-remote-desktop-session.c:619-647`).
  One `gdbus call` per event cannot work. A session ends when its client leaves the bus (`meta-dbus-session-watcher.c:92-98`; seen in girni's journal).
- Record all monitors before `Start`; a stream added later needs its own `Stream.Start` (42 and 50). A stream records only while a consumer is streaming
  (M50 `meta-screen-cast-stream-src.c:1731-1742`), so an unwatched monitor costs nothing (**mine**, from that code).
- A stream closes when its monitor disappears or its rectangle changes (M50 `meta-screen-cast-monitor-stream.c:55-96`). Then rebuild the session.
- Absolute position = monitor origin + stream pixel / scale (same file, 197-221). The client never needs to know the scale.
- D-Bus round trip to gnome-shell: 0.15 ms mercy, 0.53 ms girni (**run**, 500 property reads), so 60 to 120 events a second are no load (**mine**).

## 5. Lock screen, unlock, blanking, suspend

- Only the `user` session mode sets `allowScreencast: true`; `unlock-dialog` and `gdm` inherit `false` (S50 `js/ui/sessionMode.js:31,86`, S42 `:31,84`).
  Then `inhibit_remote_access()` runs (S50 `js/ui/main.js:138-145`, S42 `:132-139`): every session is closed and `CreateSession` fails with
  "Session creation inhibited" (M50 `meta-dbus-session-manager.c:406-411, 491-512`). Only headless sessions are exempt.
- The idle curtain does the same even with lock switched off, because it enters `unlock-dialog` (S50 `js/ui/screenShield.js:311, 586-599`). Today `idle-delay` is 0 on both.
- Detect: session bus `org.gnome.ScreenSaver.GetActive`, and logind `LockedHint` of the seat0 session (both read on mercy, **run**).
- Unlock: `loginctl unlock-session <id>`. The session's own user needs no polkit (logind `:245-258`, v249 `:209-224`), and gnome-shell answers the
  signal with `deactivate()` (S50 `screenShield.js:149-150`, S42 `:110-111`). `org.gnome.ScreenSaver.SetActive(false)` does the same (S50 `shellDBus.js:548-553`).
  Neither asks for a password. Pick the session with `Seat=seat0`; girni has many ssh sessions. Lock again: `loginctl lock-session <id>`.
- Now (**run**): mercy `lock-enabled=false`, locks on suspend (`ubuntu-lock-on-suspend=true`); girni `lock-enabled=true`, delay 0, so Super+L locks it.
  Both: autologin, `sleep-inactive-ac-type='nothing'`, `idle-delay=0`.
- Keep awake while someone watches: `org.gnome.SessionManager.Inhibit(s app, u 0, s reason, u 12)` (4 suspend + 8 idle), released by `Uninhibit` or by leaving
  the bus. Taken and dropped from the service-like environment on mercy (**run**). XML: gnome-session 50.0 `gnome-session/org.gnome.SessionManager.xml`.
- Monitors off by DPMS: wake with `DisplayConfig` property `PowerSaveMode=0` (not tried). Mutter 50 keeps painting at about 10 a second while off
  (M50 `src/backends/native/meta-renderer-native.c:783-825`, **source**).

## 6. Frames: damage, rate, cursor, conversion, scale, HDR

- Frames follow screen changes. Idle mercy monitor: **1 frame in 3 s**; with `keepalive-time=33`: 91 (**run**). A new viewer needs the keepalive or a forced key frame.
- girni's screen was changing all the time: 111 frames in 3 s, and 44 in 5 s with `max-framerate=10/1` against 195 without (**run**). The cap works
  (M50 `meta-screen-cast-stream-src.c:1339-1360`); caps say `framerate=0/1` (variable).
- Formats: 42 offers **only BGRx** (M42 `src/backends/meta-screen-cast-stream-src.c:1046-1120`); 50 offers BGRx and BGRA, plus 10-bit and FP16 when a
  monitor is in BT.2100 (M50 `meta-screen-cast-monitor-stream-src.c:1049-1111`). Damage rectangles exist, but GStreamer does not pass them on.
- mercy: all three monitors hang on the NVIDIA card, the VA encoder is the AMD iGPU (**run**). DMABuf from `pipewiresrc` failed with "No supported formats
  found"; take system memory. Cause not studied. There is no NVENC element on mercy (see 11).
- girni: `nvh264enc` 1.20 refuses BGRx and Mutter 42 refuses a BGRA request, so `videoconvert` is needed (**run**). GPU 0 of `nvidia-smi` is the A5000,
  which `a2-screen-girni.md` found busy; it recommends an A2.
- Cursor mode 1: painted into the frame, the local hardware cursor is replaced by a software one while recording (M50 `meta-screen-cast-monitor-stream-src.c:486-520`).
  Mode 2: `pipewiresrc` 1.6.2 passes only the position (PW `gstpipewiresrc.c:812-816`), 0.3.48 nothing; shapes would need an own PipeWire client.
- girni only: X11 cursor tracking polls every **100 ms** (M42 `src/backends/x11/meta-cursor-tracker-x11.c:30,97-146`), so the pointer in the picture moves in
  steps. Draw the pointer in the client (**mine**). Not measured, nothing was moved.
- Scale: all 1.0, `experimental-features` empty on both. With fractional scale the frame stays in mode pixels (M50 `...monitor-stream-src.c:118-138`; not tried).
- HDR: mercy's monitors list colour modes [0, 2] (default, SDR native), so no BT.2100. girni's 42 has none. Asking for BGRx gives SDR.

## 7. Input

- Physical keyboards: send evdev **keycodes** from `KeyboardEvent.code`; the PC's layout applies (both `us`). Super and Alt+Tab reach GNOME like real keys (**mine**).
- Keysym on Wayland 50: looked up in the current layout only, otherwise dropped with a warning while the call succeeds (M50
  `src/backends/native/meta-virtual-input-device-native.c:468-517, 583-588`). Text outside US ASCII must go through the clipboard and Ctrl+V.
- Keysym adds Shift or AltGr itself and releases it after the key (same file, 519-565, 610-631). Do not mix it with a Shift the client is holding (**mine**).
- Keysym on X11 42: a missing symbol is put on a spare keycode (M42 `src/backends/x11/meta-virtual-input-device-x11.c:188-205`). Fast typing of many such
  symbols corrupted text in a2's XTest trial; prefer the clipboard there too.
- Stuck keys: Wayland releases held keys when the session ends (M50 native file, 158-200, 1071-1100). The X11 device has no such step, so on girni the helper
  must release them. The X server also repeats a held key (a2), so send ordinary keys as press and release together and hold only modifiers and buttons.
- Scroll: browser `deltaY` is about 100 per notch in common browsers (not checked here); Mutter's notch is 10.0. Scale it, or use the discrete call.

## 8. PipeWire and D-Bus from the bot's service

`claude-rc-bot` is a system unit with `User=mercy` and only `HOME` and `PATH` set (read). The two variables of section 4 are enough: a transient system unit
with uid 1000 created the sessions and got 91 frames from node 79 (**run**). PipeWire finds its socket `pipewire-0` through `XDG_RUNTIME_DIR`
(https://docs.pipewire.org/page_native_protocol.html). Run the helper as the desktop user, not as root. Connect lazily: the bus and PipeWire appear only
with the graphical session, and `org.gnome.Mutter.RemoteDesktop` vanishes when gnome-shell restarts.

## 9. The other GNOME ways

- **libei / EIS** (mercy only): `ConnectToEIS` returns a socket; the client sends evdev codes under the server's keymap, absolute regions carry `mapping-id`
  (https://gitlab.freedesktop.org/libinput/libei). A C library; no gain over the `Notify*` calls at our rates (**mine**).
- **Portal** `org.freedesktop.portal.RemoteDesktop`: version 2 has `persist_mode` 2 and a single-use `restore_token` (portal
  `data/org.freedesktop.portal.RemoteDesktop.xml:118-134, 182-188`); GNOME 50 shows its dialog only without restore data (portal-gnome 50.0
  `src/remotedesktop.c:819`). Someone must click once at the PC. girni's backend 42.1 has no restore code at all. At lock it dies too, being built on Mutter.
- **gnome-remote-desktop**: desktop sharing serves the running session and "locking the screen also closes the remote desktop connection" (G50 `README.md:25-33`).
  Headless and remote login (`grdctl --headless`, `--system`) make **separate** sessions, not the monitors on the desk (same file, 111-175); 42.9 has neither.
  A browser would need an RDP gateway. Ubuntu's 50 build shows no VNC in `grdctl --help`. Do not use it (**mine**).

## 10. What changed from 42 to 50 (and 51)

- RemoteDesktop: new `ConnectToEIS`, `SetKeymap`, `SetKeymapLayoutIndex`, `KeymapCapabilities`, `CurrentKeymap`; lock-key properties deprecated.
  `Version` stays **1**, so test for a method by introspection, not by version.
- ScreenCast: `Version` 4 on both; new `Stream.Stop`, `RecordVirtual` "modes", `output-name`.
- DisplayConfig: same `GetCurrentState` and `ApplyMonitorsConfig` signatures; new colour-mode and RGB-range properties.
- 51.2 compared with 50.1: RemoteDesktop and ScreenCast XML identical, DisplayConfig only documents colour mode 2.

## 11. Traps and installs

1. Connector names are Mutter's, not the kernel's: `HDMI-2`, `HDMI-3` (not `HDMI-A-2/3`), girni `DP-3` (not `DP-2`). Read them, do not configure them.
2. An idle screen sends one frame. Without keepalive or a key frame on join the viewer sees nothing new.
3. A failed format negotiation on girni (0.3.48) hung `set_state(NULL)` until the process was killed (**run**). Put each capture in a killable process.
4. A `Closed` signal means lock, curtain, monitor change, gnome-shell restart, or the person at the PC pressing "Turn off" on the sharing mark.
5. The signal `SelectionOwnerChanged` carries `mime-types` as `(as)`, while `SetSelection` wants `as` (M50 `meta-remote-desktop-session.c:1276-1291, 1374-1377`).
6. Python: `gi` lives in `/usr/bin/python3` (3.14 on mercy, 3.10 on girni); mercy's venv is 3.12.
7. Install for capture and input: **nothing**. Only if the video part chooses them: mercy `gstreamer1.0-plugins-bad` (h264parse, webrtcbin, NVENC;
   not installed, candidate 1.28.2; file list on packages.ubuntu.com/resolute) and `gstreamer1.0-nice` (WebRTC); girni `gstreamer1.0-nice` (WebRTC).

## 12. Impossible with GNOME's own ways

- Seeing or typing on the lock screen or login screen, on either PC. Before someone is logged in there is nothing to connect to. Autologin covers reboot.
- Arbitrary Unicode by keysym on mercy. Touch events on girni. Cursor shapes through GStreamer. DMABuf from NVIDIA into the AMD encoder (failed here).
- Unattended use of the portal on girni.
- A way below GNOME (root: KMS capture and `uinput`) should reach the lock screen (**mine**, not studied). mercy's `/dev/uinput` is already writable by the user (**run**).

## 13. What other parts must know

- **Video/transport:** variable frame rate, BGRx sRGB in, H.264 byte-stream out; ask for a key frame on join and zero B-frames (neither tried).
- **Client:** send absolute positions in stream pixels, also in touchpad mode (the client keeps the pointer position and draws it); keycodes for physical keys,
  keysym or clipboard for phone text; release everything on blur and disconnect; a browser cannot capture some system shortcuts, so offer buttons.
- **Security:** any process of the user can use these calls without a prompt (the 50.1 sender allow-list is used only by the accessibility manager). The PIN guards
  only the app's path. Unlock needs no password, so the app must ask the PIN before it, and should lock again if it unlocked.
- **girni:** AnyDesk, RustDesk and TeamViewer processes run there (**run**). Mutter casting shows colleagues "Screen is Being Shared" with "Turn off"
  (S42 `js/ui/status/remoteAccess.js:41-51`). The X11 way of `a2-screen-girni.md` gives cursor shapes at full rate and has measured costs; no GNOME mark
  appears with it (**mine**). Both work. Which one girni gets decides whether colleagues can see that someone is watching.
- **Display settings:** `ApplyMonitorsConfig` closes running streams.

## 14. Not confirmed, and what would change the answer

- Not tried: injecting input, clipboard calls, lock then unlock (do this once on mercy with the owner awake), DPMS off, a monitor switched off, three streams at once,
  CPU load over minutes, EIS, portal dialog, fractional scale, HDR.
- Changes the answer: GNOME turning lock or idle settings on (more `Closed`), switching autologin off (no access after reboot), a girni upgrade to a Wayland
  GNOME (keysym limit and no X11 fallback), a new GNOME major release (re-read the XML).
