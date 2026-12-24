# a2: the screen of girni, seeing and controlling it (X11, :0)

Studied on 23 December 2026, 01:37 to 02:05. Nothing was typed, clicked or switched on girni. Input was tried on a private
headless X server (Xvfb) on mercy. No frame was written to a disk; screen content was reduced to counts and sizes.
The trial scripts are in `study/a2-trials/` (`run.sh` pipes `bench.py` to girni over ssh and removes its temp folder).

## 1. Recommendation

One small sender process per watched monitor, started by the PC service, run by `/usr/bin/python3` as `docketrun`:
`ximagesrc` of one monitor, NVENC H.264 on an idle A2 card, input through `libXtst`, cursor through `libXfixes`, presence through
`libXi`, clipboard through GTK (`gi`). All of it is on girni already: **nothing has to be installed**. `xdotool`, `xclip`,
`python3-xlib` and `x11vnc` are absent and not needed (ctypes covers what they would do).

## 2. How a service of the same user reaches :0 (proven with `env -i` over ssh)

- Session: GDM **autologin** of docketrun, `Type=x11`, `Xorg -auth /run/user/1000/gdm/Xauthority -nolisten tcp`, up 26 days.
- The unit `claude-rc-bot` has no sandbox options (no `PrivateTmp`), so a service sees `/tmp/.X11-unix/X0`.
- Set `DISPLAY=:0`, `XAUTHORITY=/run/user/1000/gdm/Xauthority`, `XDG_RUNTIME_DIR=/run/user/1000`,
  `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus`, `NO_AT_BRIDGE=1`, `CUDA_DEVICE_ORDER=PCI_BUS_ID`.
- Read `DISPLAY` and `XAUTHORITY` at each start from `/proc/<pid of gnome-shell>/environ` (the number can change after a
  logout). No gnome-shell of this user means nobody is logged in: say so in the app.
- `xhost` shows `SI:localuser:docketrun`: every process of this user may open :0 even without the cookie.

## 3. Capture and encode

Monitors: `xrandr --listmonitors` gives one, `+*DP-3 1920x1080+0+0`. The X screen is 2944x1080, 1024 wider than that
monitor (the board's VGA `VGA-4-1` is connected and has no mode), and the extra strip holds leftover pixels.
**Capture per monitor, never the root window.** "All monitors" is the box around the listed monitors.

Recommended pipeline (parsed with `Gst.parse_launch`, frames taken from `appsink`):

```
ximagesrc use-damage=false show-pointer=false startx=0 starty=0 endx=1919 endy=1079 ! video/x-raw,framerate=30/1
 ! videoconvert ! video/x-raw,format=BGRA
 ! nvh264device1enc preset=low-latency-hq zerolatency=true rc-mode=cbr bitrate=4000 gop-size=-1
 ! video/x-h264,profile=high ! h264parse config-interval=-1 ! video/x-h264,stream-format=byte-stream,alignment=au
 ! appsink name=out emit-signals=true sync=false max-buffers=4
```

- The table below was measured with `show-pointer=true` and `bitrate=6000`; the two values above are the ones to ship.
- `gop-size=-1` with a keyframe on request: `out.send_event(GstVideo.video_event_new_upstream_force_key_unit(`
  `Gst.CLOCK_TIME_NONE, True, 1))`; the IDR came 5 to 50 ms later, with SPS and PPS (`h264parse config-interval=-1`).
- **A key frame is an access unit that holds NAL type 5**, not one without `DELTA_UNIT` (x264 marks plain I slices so).
- Codec string from the SPS: `avc1.640028` (1080p30), `avc1.64002A` (1080p60), `avc1.64001F` (720p30), `avc1.42C028`
  (constrained baseline).
- `bitrate` can be changed while playing (6000 to 1500 on noise: 6.6 to 2.5 Mbit/s). For another size restart the pipeline.
- Fallbacks, after the same source: x264 `I420 ! x264enc tune=zerolatency speed-preset=veryfast pass=qual quantizer=23
  key-int-max=1800 threads=4 option-string=scenecut=0`; VP8 `I420 ! vp8enc deadline=1 cpu-used=8 threads=4 end-usage=cbr
  target-bitrate=3000000 keyframe-max-dist=1800 lag-in-frames=0`; JPEG at 720p `jpegenc quality=60`, 10 a second.
- When the viewer is behind, drop raw frames **before** the encoder (pad probe on its sink pad). An encoded delta frame
  that is dropped corrupts the picture until the next IDR.

### Measured, 10 s each, DP-3 at 1920x1080 and 30 frames a second unless said

| Variant | frames/s | sender CPU (cores) | Xorg (cores) | A2 encoder % | KB/s (Mbit/s) | ms frame to packet |
|---|---|---|---|---|---|---|
| capture alone, raw | 29.6 | 0.01 | 0.09 | 0 | 245000 | - |
| NVENC, BGRA, key every 2 s | 29.5 | 0.08 | 0.09 | 6.7 | 160 (1.3) | 4.8 |
| **NVENC, BGRA, key on request** | 29.3 | 0.07 | 0.09 | 6.5 | **40 (0.33)** | 4.7 |
| NVENC, cudaupload + cudaconvert | 29.5 | 0.06 | 0.09 | 6.4 | 152 (1.2) | 4.2 |
| NVENC, NV12 made on the CPU | 29.9 | 0.33 | 0.08 | 6.4 | 150 (1.2) | 9.1 |
| NVENC, scaled to 720p | 29.5 | 0.15 | 0.11 | 3.1 | 139 (1.1) | 4.3 |
| NVENC, 60 frames | 59.2 | 0.12 | 0.12 | 14.1 | 184 (1.5) | 4.2 |
| NVENC, noise source, CBR 6000 | 30.1 | 0.44 | - | 9.3 | 822 (6.6) | 4.8 |
| x264 veryfast, CBR 6000 | 29.7 | 0.99 | 0.09 | - | 444 (3.6) | 12.9 |
| x264 veryfast, quality 23, key on request | 29.3 | 0.78 | 0.11 | - | 30 (0.24) | 11.1 |
| x264 veryfast, scrolling test picture | 30.1 | 1.64 | - | - | 754 (6.0) | 24 |
| VP8 1080p | 29.2 | 1.04 | - | - | 141 (1.1) | 16.8 |
| VP8 720p / VP8 1080p scrolling | 29.3 / 30.1 | 0.58 / 1.52 | - | - | 67 / 540 | 9.5 / 23 |
| JPEG 1080p q75 / 720p q60, 10 frames | 10 | 0.17 / 0.11 | 0.06 | - | 1896 / 781 | 18 / 10 |

The real screen stood still (night), so motion figures come from test sources. The A5000 (GPU 0, display and ollama) was at
97 to 99 % through all trials and held no encoder session. NVENC used 115 to 180 MiB on the A2, the sender 90 to 290 MB of
RAM. The first packet came 30 to 300 ms after `PLAYING`. An IDR of this desktop is 120 to 240 KB.

## 4. Input, text, cursor, clipboard

XTest 2.2 is on :0. These calls were proven on Xvfb through ctypes (`a2-trials/xtest_trial.py`), then `XSync`:

- Move: `XTestFakeMotionEvent(d, -1, mon.x + round(x*(mon.w-1)), mon.y + round(y*(mon.h-1)), 0)`.
- Buttons: `XTestFakeButtonEvent(d, n, down, 0)`; browser 0/1/2/3/4 is X 1/2/3/8/9. Wheel: one press and release of 4 up,
  5 down, 6 left, 7 right per notch; add up deltas (pixel mode about 100, line mode 3, page mode 1 per notch). Buttons 6
  to 9 were not tried.
- Keys: `XTestFakeKeyEvent(d, evdev + 8, down, 0)`; checked on girni's map (30+8 `a`, 28+8 `Return`, 125+8 `Super_L`).
- **The X server repeats a held XTest key** (seen on Xvfb; girni is set to 500 ms, then 33 a second), and a second press
  without release is ignored. So tap ordinary keys (press and release on every `keydown`, repeats included) and hold only
  modifiers and buttons. A late `keyup` over a slow line would otherwise type a row of letters.
- Text: keysym = code point for U+0020..7E and A0..FF, else `0x01000000 + code point`, newline `0xff0d`. If
  `XkbKeycodeToKeysym` (level 0 or 1) has it, use that key with or without Shift. Else map it onto a spare keycode
  (`XChangeKeyboardMapping(d, kc, 2, [ks, ks], 1)`); girni has 19 spare. **Never give a code a new meaning within 100 ms of
  its last use** (keep a least-recently-used pool): one reused code corrupted 10 of 24 characters. Restore them at the end.
- girni: rules `evdev`, layout `us,us`, group 0, Caps and Num off. Read Caps (`XkbGetState`) before typing letters.
- Cursor: `XFixesGetCursorImage` (0.02 ms, 24x24 on girni, ARGB premultiplied in an array of `unsigned long`),
  `XFixesSelectCursorInput` for changes. Send shape and position, let the app draw it: with a mouse it can be the CSS cursor,
  which does not lag.
- Clipboard: `Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)`, `set_text` and `wait_for_text` worked between two processes. The
  owner must run a GTK main loop while the text is to be pasted; mutter 42 takes over text (4 MB) when the owner exits
  (from its source). Read and write only when he taps, never by itself: it may hold a colleague's password.

## 5. Presence, locked and blank screen, colleagues

- A colleague sees everything: the one pointer moves, windows open, typed text appears. GNOME on X11 shows no sharing sign.
  Show a desktop notification at start and end (`notify-send` exists; not tried).
- Idle time does not stay usable: XTest input sets `XScreenSaverQueryInfo().idle` back to 0. Read it once before the first
  input (it said 6.9 h; `org.gnome.Mutter.IdleMonitor` agreed).
- Then listen to XI2 raw events (13 key, 15 button, 17 motion) on the root window. XTest events carry `sourceid` 4 or 5
  (`Virtual core XTEST ...`, proven on Xvfb); girni's Dell keyboard and mouse and the board's `American Megatrends` KVM have
  other ids. A physical event means "somebody is at the PC now": show it and hold our input until he taps "take over".
- XTest events while we send nothing mean another remote tool is at work: **RustDesk, TeamViewer and AnyDesk run on girni.**
- Lock: `gdbus call --session --dest org.gnome.ScreenSaver --object-path /org/gnome/ScreenSaver --method
  org.gnome.ScreenSaver.GetActive` (now `false`), signal `ActiveChanged`, or `loginctl show-session <id> -p LockedHint`.
- GNOME Shell 42.9 (`screenShield.js` lines 115 to 118) unlocks on logind's `Unlock`: `loginctl unlock-session <id>` needs no
  password. Offer it behind the PIN and lock again on leaving. Typing the password with XTest is the other way. Not tried.
- Blank: girni never blanks or locks by itself (`idle-delay 0`, DPMS times 0, `sleep-inactive-ac-type 'nothing'`). That
  input wakes a blanked screen is expected, not tried.

## 6. One interface for both PCs (message names follow research `r1`)

App to PC: `open {monitor, codecs, maxw, fps, kbit}`, `rate {kbit, fps, maxw}`, `keyframe`, `ack {seq}`, `ping`,
`move|down|up {x, y, button, buttons}` (x, y from 0 to 1 of the monitor), `wheel {dx, dy, unit}`,
`keydown|keyup {code, key, repeat}`, `tap {code}`, `text {text}`, `paste {text}` (set clipboard, Ctrl+V), `copy`, `releaseAll`.

PC to app: `monitors {list:[{name,x,y,w,h,primary}], current}`, `video {codec, w, h, cursor:"client"|"frame"}`, binary frames
(key flag, sequence, time, one H.264 Annex B access unit, VP8 frame or JPEG), `pointer {x, y}`, `cursor {png, hx, hy}`,
`presence {idle_s, local_now, locked}`, `clip {text}`, `error {code}`.

Key rule in the sender: modifiers are held as sent. With Ctrl, Alt or Meta down, or a named key, tap the physical `code`.
A printable `key` is tapped as `code` if girni's layout gives that character there, else typed as text (lift a held Shift
for that moment). Release all on `releaseAll`, disconnect, `/lock`, at start of the sender, and after 1 s without a
message while something is held (the app sends `ping` then). A new client can release what a dead one held (proven).

## 7. What works where

| Function | girni (X11) | mercy (Wayland; belongs to the Wayland part) |
|---|---|---|
| Picture of a monitor | proven | not this method (XShm does not see Wayland windows; not tried) |
| NVENC H.264 / x264 / VP8 / JPEG | proven on an A2 / proven / proven / proven | its own encoders |
| Mouse, keys, wheel | XTest present; behaviour proven on Xvfb, not on :0 | Mutter `RemoteDesktop` |
| Unicode text | proven on Xvfb with a GTK field; under GNOME Shell not tried | `NotifyKeyboardKeysym`, to check |
| Cursor apart from the picture | proven readable on :0 | probably only inside the frame |
| Clipboard | proven on Xvfb; object made on :0, not read | the session's selection calls |
| Person at the desk | XI2 (devices listed on :0, filter proven on Xvfb) | to check |
| Lock state / unlock | state read / from source, not tried | to check on GNOME 50 |
| WebRTC | `webrtcbin` there, `nicesrc` and `GstWebRTC` typelib missing | `webrtcbin`, `nicesrc`, typelib missing |

## 8. Traps

1. A screen size change while `ximagesrc` runs **kills the whole process** (`BadMatch`, `X_ShmGetImage`). With
   `XSetErrorHandler` returning 0 it lived on (keep the callback referenced). Do both: handler, and a process of its own.
   Restart the pipeline when the monitor list changes; a restart of X ends the process anyway.
2. Keys pressed with XTest stay down when the sender dies, and then repeat. See the release rules in section 6.
3. The bot's `.venv` has no system packages: no `gi` there. Use `/usr/bin/python3`, or a venv made with
   `--system-site-packages`. `websockets` 16.0 is only in `~/.local`, `python3-websockets` is not installed.
4. X and the kernel name the outputs differently: `DP-3` and `VGA-4-1` in X are `card4-DP-2` and `card1-VGA-1` in
   `/sys/class/drm` (the names in `02-FACTS.md`). Take names from `xrandr` and never write one into the code.
5. CUDA numbers follow speed unless `CUDA_DEVICE_ORDER=PCI_BUS_ID`. Then `nvh264device1enc` was nvidia-smi GPU 1 (an A2).
   If NVENC fails (driver updated, no reboot), fall back to x264.
6. `use-damage=true` costs 0.5 cores instead of 0.06. Keyframes every 2 s are three quarters of an idle stream.
7. `nvjpegenc` on girni takes only `memory:NVMM` (DeepStream); it cannot be linked. Use `jpegenc`.
8. `nvh264enc` 1.20 takes `BGRA`, not `BGRx`, which `ximagesrc` delivers: the `videoconvert` is needed (cheap).
9. Send Ctrl+Alt+F1..F12 through XTest and the office screen may switch to a text console. Block them (not tried).
10. A fresh GStreamer registry prints DeepStream load errors and one aborted `gst-plugin-scanner`; the run still works.
11. One Xlib `Display` per thread for our ctypes calls; `ximagesrc` has its own.

## 9. Impossible or limited

- Private remote work on girni: there is one pointer, one focus and one picture, shared with whoever sits there.
- A picture while nobody is logged in: the greeter belongs to `gdm`; only root could reach it. Autologin covers reboots.
- Smooth control through the relay: TCP to `pc.docketrun.in` took 172 to 189 ms from both PCs, so a click shows after
  about 0.4 s. A direct way (WebRTC, not in Telegram Desktop on Linux, see `r1`) or a nearer relay is needed for "smooth".
- Fine (pixel) scrolling: XTest knows only wheel notches.
- Telling our input from another remote tool's XTest input while both are active.
- Alt+Tab, Super and Ctrl+W typed on the viewing computer do not reach a Telegram web view: buttons in the app (`r1`).

## 10. To install

- girni: nothing for this design. Only for a later WebRTC stage: `gstreamer1.0-nice`, `gir1.2-gst-plugins-bad-1.0`.
- The relay library is the transport's choice; it must be importable by `/usr/bin/python3` (trap 3).

## 11. What other parts must know

- App: decode H.264 High or VP8 or JPEG, whichever `VideoDecoder.isConfigSupported` accepts (`r1`: Telegram Desktop on Linux
  lacks H.264 without a plugin); configure with the codec string of `video`; key chunks only when the key flag is set; ask
  `keyframe` after any gap. Draw the pointer itself and follow `pointer` when a colleague moves it.
- Transport: one channel per monitor; acknowledge frames so the sender can skip before encoding; plan 0.3 to 1.3 Mbit/s for a
  still screen, 3 to 7 for motion.
- Security: this screen is a shell of docketrun, and so root. Same unlock as the terminal; `/lock` stops senders.
- Wayland part: take the messages of section 6 and the same `code` to evdev table (Mutter takes evdev, X11 adds 8).

## 12. Open points and not tried

Not tried on girni: any input; GNOME Shell's reaction to remapped keycodes; capture and typing on a locked screen; unlock by
`loginctl`; waking a blank screen; a monitor plugged or resized under GNOME; setting the clipboard; the notification;
real motion on the real screen; a transient systemd unit (the `env -i` shell stands in for it).

For the owner, with what I would take: a notice on girni's screen while he watches or controls (yes); hold his input while a
colleague uses keyboard or mouse (yes, with "take over"); offer unlock without password behind the PIN (yes).

## 13. Commands, shortened output

```
$ env -i DISPLAY=:0 XAUTHORITY=/run/user/1000/gdm/Xauthority xrandr --listmonitors
 0: +*DP-3 1920/527x1080/296+0+0  DP-3
$ sh a2-trials/run.sh frame
{"label": "whole root window (no coords)", "width": 2944, "height": 1080, "right_of_1920": {"mean": 34.4, "colours": 25}}
{"label": "monitor DP-3", "width": 1920, "height": 1080, "bytes": 8294400, "all": {"black_pct": 0.5, "colours": 4890}}
$ sh a2-trials/run.sh nv_bgra_longgop
{"first_frame_ms": 154, "fps": 29.7, "bytes_per_s": 41175, "cpu_cores": 0.08, "idr": 1, "forced_kf_ms": 6.1, "codec": "avc1.640028"}
$ python3 - < a2-trials/probe_girni.py        (over ssh, read only)
XTEST present: True v2.2 ... spare codes 19 ... selection CLIPBOARD: owned (content not read) ... raw events in 5 s: 0
$ xinput list                                  (XTEST 4 and 5; Dell KB216, Dell MS116, American Megatrends KVM)
$ xtest_trial.py on Xvfb :94
2 raw ('button', 4, 'Virtual core XTEST pointer') ... ('key', 5, 'Virtual core XTEST keyboard')
3 XScreenSaver idle ms before 1501 after XTest input 0
4 shift still down after the injector died: True
5 one spare code, 30 ms after remap: WRONG chars=24 wrong=10   | pool of spare codes: OK   | 40 new letters, pool: OK
7 read while owner lives: 'from-owner é ಕ'
$ resize_trial2.py [--guard] on Xvfb (screen shrunk under the capture)
plain: capture exit status: 1, X Error BadMatch ... X_ShmGetImage     --guard: exit 0, frames go on at 1280x720
Control held after client 1 left: True; after client 2 sent the release: False
$ repeat_trial.py on Xvfb
held 1.5 s -> 22 characters; three presses without a release -> 1 characters
```

Leftovers: none on girni (temp folder removed) and no Xvfb on mercy (`apt-get download` and `dpkg-deb -x` into a temp folder,
since deleted; nothing was installed). The session's scratchpad is shared by all helpers: another one overwrote a file of
mine there, so keep per-helper subfolders.
