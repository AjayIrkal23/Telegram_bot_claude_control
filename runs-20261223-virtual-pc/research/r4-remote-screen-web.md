# R4: the live screen and control in a web view

Checked on 23 December 2026. **Proven** = output from mercy or girni. **Read** = official page or source. **Mine** = my conclusion or estimate.

## 1. Answer

- Build a small streamer on each PC and one plain-JavaScript client. No existing product both mirrors mercy's running GNOME Wayland desktop and fits a Mini App with Telegram sign-in (Mine, section 5).
- Carry picture and input over a **WebRTC DataChannel**: direct between client and PC when possible, through **Cloudflare TURN** when not. The Coolify relay does signalling and is the last fallback.
  The relay is in Stockholm, so for a client in India a picture and an input event that both cross it add about 0.35 s (Mine). That is not smooth.
- Encode **H.264 without B-frames** and decode with **WebCodecs**. Fallbacks, chosen by decoding a real test frame: **VP8**, then **JPEG** pictures. Media Source Extensions are not needed.
- The client draws the pointer. A phone starts in trackpad mode. A computer sends absolute positions, with pointer lock as a switch.
- The whole keyboard (Alt+Tab, Super, Ctrl+W) can be captured at `pc.docketrun.in` in Chrome or Edge, full screen. Telegram Web cannot do it and Telegram Desktop cannot be counted on, so those keys also get on-screen buttons.

## 2. Facts that decide

| Fact | How known |
|---|---|
| `pc.docketrun.in` is in AWS eu-north-1 ([ip-ranges](https://ip-ranges.amazonaws.com/ip-ranges.json), 22 Dec). TCP connect from mercy: 167 to 187 ms. Cloudflare edge: 18 ms, Chennai | Proven |
| STUN to Cloudflare: 19 ms. mercy's NAT gives two servers the same mapped port, which helps a direct path. mercy has global IPv6 | Proven |
| Chrome 159 and Firefox 161 decode streams from vah264enc, nvh264enc and x264 zerolatency with **0 frames held** (with `optimizeForLatency: true`) | Proven |
| Without that flag vah264enc output is held 1 frame (Chrome) or 3 (Firefox). x264 without zerolatency is held 2 to 5 frames | Proven |
| WebKitGTK 2.52.6 (the engine of Telegram Desktop on Linux): no `RTCPeerConnection` even with `enable-webrtc`; H.264 fails to configure; VP8 decodes with 0 held; 1080p JPEG decodes and draws in 4 ms | Proven |
| Its H.264 path needs GStreamer `h264parse` ([source](https://github.com/WebKit/WebKit/blob/webkitgtk-2.52.6/Source/WebCore/platform/graphics/gstreamer/VideoDecoderGStreamer.cpp)); mercy lacks it | Read, Proven |
| `navigator.keyboard.lock()` inside an iframe fails: "must be called from a primary top-level browsing context". Telegram Web is always an iframe | Proven (Chrome 159) |
| Telegram Web [A](https://github.com/Ajaxy/telegram-tt/blob/master/src/util/browser/iframe.ts) (19 Dec) and [K](https://github.com/morethanwords/tweb/blob/master/src/components/webApp.tsx) (14 Dec) allow pointer lock, full screen and `clipboard-write`, not `clipboard-read` | Read |
| Telegram Desktop uses WebView2, WKWebView or WebKitGTK and refuses script clipboard reads in all three ([lib_webview](https://github.com/desktop-app/lib_webview), 19 Dec) | Read |

Estimated input-to-photon (Mine): same Wi-Fi direct 40-70 ms; mobile data direct 80-140 ms; through Cloudflare TURN 100-170 ms; through the Stockholm relay about 400 ms.

## 3. What works where

| Client (engine) | Video | WebRTC | Pointer lock | Keyboard lock | Script reads clipboard |
|---|---|---|---|---|---|
| Telegram Android (System WebView) | H.264 | yes | not needed (touch) | not needed | do not count on it |
| Telegram iOS (WKWebView, iOS 16.4+) | H.264 | yes | no | no | do not count on it |
| Telegram Desktop, Windows (WebView2) | H.264 | yes | likely | not verified | denied |
| Telegram Desktop, macOS (WKWebView) | H.264 | yes | no | no | off |
| Telegram Desktop, Linux (WebKitGTK) | VP8 (H.264 only with plugins-bad) | **no** | yes | no | denied |
| Telegram Web in Chrome, Edge | H.264 | yes | yes | no | no |
| Telegram Web in Firefox | H.264 | yes | yes | no | no |
| `pc.docketrun.in` in Chrome, Edge | H.264 | yes | yes | yes, full screen | yes, asks once |

Phone rows come from [MDN compatibility data](https://github.com/mdn/browser-compat-data) (main, 23 Dec), not from a device. Desktop pointer lock comes from source: WebKit [denies it in WKWebView](https://github.com/WebKit/WebKit/blob/main/Source/WebKit/UIProcess/Cocoa/UIDelegate.mm) unless the host implements a private delegate, and Telegram does not.
Neither PC has Telegram Desktop installed; mercy has Chrome and Firefox.

| Controlled PC | mercy (26.04, Wayland) | girni (22.04, X11) |
|---|---|---|
| H.264 encoder tested | vah264enc (AMD), x264enc | nvh264enc (NVIDIA NVENC) |
| Forced key frame carries SPS and PPS | yes | **no**; yes after `h264parse config-interval=-1` |
| SPS says "no reordering" | yes | **no** (`bitstream_restriction` absent) |
| VP8, JPEG, PNG encoders | present | present (also webpenc, nvjpegenc) |
| WebRTC in GStreamer | `webrtcbin`, `nice`, GstWebRTC typelib missing | `webrtcbin` cannot start without `nice`; typelib missing |
| `websockets` in `/usr/bin/python3` | missing | 16.0 |
| ufw | disabled | disabled |

All rows Proven, the video ones with test patterns. Capture of the real screen was not tried here.

## 4. Recipe

### 4.1 Transport

Signalling goes through the relay inside the end-to-end encrypted channel, so the relay cannot swap DTLS fingerprints. The browser offers; the PC answers.

```js
const rtc = new RTCPeerConnection({iceServers});          // received from the PC
const video = rtc.createDataChannel('video');             // reliable, ordered; binary frames in 16 KiB parts
const ctl = rtc.createDataChannel('ctl');                 // reliable: keys, buttons, clipboard, acks
const move = rtc.createDataChannel('move', {ordered: false, maxRetransmits: 0});   // pointer positions
video.binaryType = 'arraybuffer';
rtc.onicecandidate = e => e.candidate && signal({ice: e.candidate});
await rtc.setLocalDescription(); signal({sdp: rtc.localDescription});   // then setRemoteDescription, addIceCandidate
```

```python
# system python3 with gi; webrtcbin sits in a PLAYING pipeline
web.set_property("bundle-policy", "max-bundle")
web.set_property("stun-server", "stun://stun.cloudflare.com:3478")
web.emit("add-turn-server", f"turn://{quote(user, safe='')}:{quote(cred, safe='')}@turn.cloudflare.com:3478")
web.connect("on-ice-candidate", on_ice)        # (webrtc, mline, candidate) -> signal it
web.connect("on-data-channel", on_channel)     # channel: "on-message-data", "on-message-string", emit("send-data", GLib.Bytes(b))
_, msg = GstSdp.SDPMessage.new(); GstSdp.sdp_message_parse_buffer(offer.encode(), msg)
desc = GstWebRTC.WebRTCSessionDescription.new(GstWebRTC.WebRTCSDPType.OFFER, msg)
web.emit("set-remote-description", desc, Gst.Promise.new_with_change_func(on_offer_set, None, None))
# on_offer_set: emit("create-answer", None, promise2); its callback: emit("set-local-description", answer, Gst.Promise.new()), signal answer.sdp.as_text()
web.emit("add-ice-candidate", mline, candidate)      # for each candidate from the browser
```

- Calls follow the [official example](https://github.com/GStreamer/gstreamer/blob/1.20/subprojects/gst-examples/webrtc/sendrecv/gst/webrtc_sendrecv.py) and [webrtcbin docs](https://gstreamer.freedesktop.org/documentation/webrtc/index.html). `send-data` is deprecated from 1.22 but still there.
- TURN credentials: `POST https://rtc.live.cloudflare.com/v1/turn/keys/{KEY_ID}/credentials/generate-ice-servers`, header `Authorization: Bearer <key token>`, body `{"ttl": 3600}`; pass the returned `iceServers` to the browser
  ([docs](https://developers.cloudflare.com/realtime/turn/generate-credentials/)). Price seen 23 Dec: first 1,000 GB a month free, then $0.05 per GB sent to clients ([FAQ](https://developers.cloudflare.com/realtime/turn/faq/)). At 4 Mbit/s that is 1.8 GB an hour.
- Keep messages at 16 KiB ([RFC 8831 §6.6](https://www.rfc-editor.org/rfc/rfc8831#section-6.6)).
- Fallback: if there is no `RTCPeerConnection`, or `video` is not open after 4 s, send the same frames as binary messages on the relay WebSocket. Show which path is in use: Direct, TURN or Slow relay.

### 4.2 Choosing the codec and decoding

At start, decode one embedded key frame of each codec; the first codec that returns a picture wins. Do not rely on `isConfigSupported`: WebKitGTK answered "yes" for H.264 4:4:4 and "no" for baseline, and
[noVNC](https://github.com/novnc/noVNC/blob/master/core/util/browser.js) test-decodes because Firefox has reported false support.

```js
const ctx = canvas.getContext('2d', {alpha: false, desynchronized: true});
function start(codec) {                     // 'avc1.PPCCLL' read from the SPS, or 'vp8'
  dec = new VideoDecoder({
    output: f => { const seq = f.timestamp; ctx.drawImage(f, 0, 0); f.close(); send({t: 'ack', seq, q: dec.decodeQueueSize}); },
    error:  () => { start(codec); send({t: 'key'}); needKey = true; }        // also after the browser reclaims the decoder
  });
  dec.configure({codec, optimizeForLatency: true});   // no `description` means Annex B (AVC registration)
}
dec.decode(new EncodedVideoChunk({type: isKey ? 'key' : 'delta', timestamp: seq, data}));
```

JPEG (or WebP) fallback: `ctx.drawImage(await createImageBitmap(new Blob([data], {type: 'image/jpeg'})), x, y)`, only changed tiles, at most 10 a second.

### 4.3 Encoders on the PCs (after the capture element, which is r5's part)

```
mercy: vah264enc name=e b-frames=0 ref-frames=1 rate-control=cbr bitrate=4000 key-int-max=1024 ! video/x-h264,stream-format=byte-stream,alignment=au
girni: nvh264enc name=e preset=low-latency-hq zerolatency=true gop-size=-1 rc-mode=cbr bitrate=4000 ! h264parse config-interval=-1 ! video/x-h264,stream-format=byte-stream,alignment=au
both:  vp8enc name=e deadline=1 cpu-used=8 lag-in-frames=0 threads=4 end-usage=cbr target-bitrate=4000000 keyframe-max-dist=3000
```

- Key frame on demand (Proven on x264enc, vah264enc, nvh264enc): `e.send_event(GstVideo.video_event_new_upstream_force_key_unit(Gst.CLOCK_TIME_NONE, True, 1))`. Send one on connect, on request, on monitor or size change.
- `bitrate` of the H.264 encoders can be changed while running (gst-inspect).
- On girni add `bitstream_restriction` to the SPS (`max_num_reorder_frames=0`, `max_dec_frame_buffering=max_num_ref_frames`), as libwebrtc's [SpsVuiRewriter](https://webrtc.googlesource.com/src/+/main/common_video/h264/sps_vui_rewriter.cc) does, so that phone decoders do not wait.
- vp8enc encoded 150 synthetic 1080p frames on mercy in 1.6 to 3.8 s including the test source, fast enough for 30 frames a second.

### 4.4 Frames and messages (same on both paths)

Binary, little endian: `u8 kind` (1 video, 2 sharp still, 3 pointer image), `u8 flags` (1 key), `u8 codec`, `u8 monitor`, `u32 seq`, `u32 ms`, `u16 x, y, w, h`, payload.
Over the DataChannel each part starts with `u32 message, u16 part, u16 parts`. Everything else is JSON:

- To the PC: `hello{codecs,w,h,dpr,touch}`, `view{mon,rect,maxw,fps}`, `ack{seq,q}`, `key`, `m{x,y}` (monitor pixels), `mr{dx,dy}`, `b{n,down}`, `w{dx,dy}` (pixels), `k{code,down}` (evdev), `text{s}`, `clip{text}`, `release`.
- To the client: `monitors[{id,name,x,y,w,h,scale}]`, `codec`, `cursor{x,y,shape}`, `clip{text}`, `path`, `error`.

### 4.5 Slow phones

- The PC keeps at most `clamp(ceil(rtt*fps)+1, 2, 8)` frames unacknowledged. Above that it does not encode (a leaky one-buffer queue before the encoder). Never drop an already encoded delta frame.
- Each second: ack delay above minimum + 150 ms gives bitrate × 0.7; below minimum + 50 ms for 3 s gives × 1.15. Ladder: 1080p60 12 Mbit (LAN), 1080p30 4, 720p30 2, 720p15 0.8, then stills on change.
- A phone gets a scaled or cropped picture (`videocrop`, `videoscale`, present on both): zoomed in, it receives the visible part at 1:1.
- Pause when the page is hidden or Telegram sends `deactivated`; on return ask for a key frame.

### 4.6 Sharp text and the pointer

- H.264 4:2:0 blurs coloured text, and 4:4:4 cannot be relied on in phone decoders. Tiles alone (as in VNC) stay sharp but cost far more in motion, so use video plus stills: after 500 ms without screen damage, send one lossless still (PNG, or JPEG 92 with 4:4:4)
  and draw it on a second canvas above the video; clear the damaged rectangles of that canvas when the screen changes again. Selkies calls this [paint-over](https://docs.linuxserver.io/selkies/components/pixelflux/).
- The pointer is **not** in the video. The PC sends its image, hotspot and position. Computer, absolute mode: `surface.style.cursor = "url(data:image/png;base64,…) hx hy, default"` (at most 128 px), so the local pointer itself looks remote and has no lag.
  Phone: draw it as an overlay and move it at once from the finger; the PC's position corrects it.

### 4.7 Phone: fingers

Make trackpad mode the default; [Chrome Remote Desktop](https://support.google.com/chrome/answer/1649523?co=GENIE.Platform%3DAndroid) has it for every operating system. The rest follows the [Windows App](https://learn.microsoft.com/en-us/windows-app/input-keyboard-mouse-touch-pen) (17 Nov 2026) and [Guacamole](https://guacamole.apache.org/doc/gug/using-guacamole.html).

| Gesture | Trackpad mode | Direct touch mode |
|---|---|---|
| One finger moves | pointer moves, with acceleration | scroll |
| Tap, double tap | click, double click at the pointer | at the finger |
| Tap, then hold and move | left drag | left drag |
| Hold 500 ms without moving (haptic) | right click | right click |
| Two-finger tap, three-finger tap | right click, middle click | the same |
| Two-finger drag | scroll, natural direction | pan the view |
| Pinch | zoom the view only, never sent | the same |
| Pointer near the edge while zoomed | view follows | (none) |

Start values (Mine): movement slop 8 px, tap up to 250 ms, second finger within 250 ms. [noVNC](https://github.com/novnc/noVNC/blob/master/core/input/gesturehandler.js) (MPL-2.0) has a working recogniser, with slower limits (50 px, 1000 ms).
Add a drag-lock button and a switch for the two modes. CSS on the surface: `touch-action: none; user-select: none; -webkit-touch-callout: none`. Use Pointer Events with `setPointerCapture`, handle `pointercancel`.

**Phone keyboard.** A button focuses a hidden textarea inside its own tap, with autocorrect and capitalisation off. Android keyboards report `keyCode 229` and no usable `code`
([MDN](https://developer.mozilla.org/en-US/docs/Web/API/Element/keydown_event)), so read `beforeinput` and composition events and send `text`; keep a dummy character in the field so that Backspace still fires (Mine).
Above the keyboard: Esc, Tab, Ctrl, Alt, Super, Shift (one tap = next key, two taps = locked), arrows, F1-F12, and Ctrl+C/V/X/Z, Alt+Tab, Ctrl+Alt+T, Ctrl+W, Print Screen, Ctrl+Alt+Del.

### 4.8 Computer: mouse, keys, wheel, clipboard

- Mouse: `pointermove` to monitor pixels, at most one message per 8 ms; `setPointerCapture`; `preventDefault` on `contextmenu` and the side buttons. Browser buttons 0,1,2,3,4 are evdev `0x110, 0x112, 0x111, 0x113, 0x114`.
- Wheel: listener with `{passive: false}`; convert `deltaMode` lines to pixels. A trackpad pinch arrives as `wheel` with `ctrlKey` ([MDN](https://developer.mozilla.org/en-US/docs/Web/API/Element/wheel_event)); use it for local zoom.
- Pointer lock (switch "relative mouse"): `requestPointerLock({unadjustedMovement: true})`, retry without the option on `NotSupportedError`. It needs a click, must be asked before full screen in the same click, and Esc always ends it ([spec](https://w3c.github.io/pointerlock/)).
- Keys: send `KeyboardEvent.code` translated to evdev, from a table generated from Chromium's [dom_code_data.inc](https://github.com/chromium/chromium/blob/main/ui/events/keycodes/dom/dom_code_data.inc) (second number), so the PC's layout applies. X11 keycode = evdev + 8.
  `preventDefault` on everything except Ctrl+V and ⌘+V. Send `release` on `blur`, `visibilitychange` and lost pointer lock. On a Mac offer "⌘ acts as Ctrl". Test that a held key repeats on both desktops; only if not, forward `e.repeat`.
- Keyboard lock (browser door): `await document.documentElement.requestFullscreen(); await navigator.keyboard.lock();` with **no argument**. A long Esc leaves ([Chrome](https://developer.chrome.com/docs/capabilities/web-apis/keyboard-lock)).
  On Wayland an Escape-only lock [does not take system shortcuts](https://chromium.googlesource.com/chromium/src/+/78141ba63b3e66e6c934c3a7e95cdb19b53a41c7). Chrome [dropped the planned permission prompt](https://developer.chrome.com/blog/keyboard-lock-pointer-lock-permission) (updated 17 Mar 2026).
- Clipboard to the PC: the `paste` event gives the text; send `clip`, the PC sets its clipboard and presses Ctrl+V. On phones use a paste box.
- Clipboard from the PC: show "Copied on the PC, tap to copy" and call `writeText` inside that tap. For Ctrl+C on a computer, create a `ClipboardItem` holding a promise inside the keydown, because [WebKit](https://webkit.org/blog/10855/async-clipboard-api/) allows writing only during a user gesture.

### 4.9 Monitors and positions

Stream one monitor at a time and offer a switcher plus an "All" overview composed on the PC at up to 1280 px wide. Positions are pixels of the streamed monitor; the PC adds the monitor's offset (X11) or names the screencast stream (Mutter).
In trackpad mode the client keeps the pointer position itself and still sends absolute positions, so the drawn pointer cannot drift; relative moves (`mr`) are only for pointer lock. Crossing an edge switches the monitor.
mercy has three 1080p monitors. On girni hide the two board outputs (VGA-1, Unknown-1).

### 4.10 Telegram calls on the screen view (r1 is the authority)

`requestFullscreen()` (8.0), `lockOrientation()` (8.0), `disableVerticalSwipes()` (7.7), `safeAreaInset`, `contentSafeAreaInset`, `activated`/`deactivated` ([Mini Apps](https://core.telegram.org/bots/webapps)). Element full screen does not exist in iOS web views.

## 5. Existing projects

| Project, latest release | How it works | Licence | For us |
|---|---|---|---|
| noVNC 1.7.0, 28 Apr 2026 | VNC over WebSocket, JPEG and H.264 (WebCodecs), local pointer, gestures | MPL-2.0 | copy gesture and decode-test ideas; needs a VNC server |
| Apache Guacamole 1.6.0, 22 Jun 2025 | a gateway turns VNC or RDP into drawing commands; touchpad and touchscreen modes | Apache-2.0 | touch model; Java and C server is too much |
| Selkies 2.3.1, 19 Dec 2026 | WebSocket + WebCodecs by default, WebRTC optional, paint-over, frame acks, key frame requests ([protocol](https://docs.linuxserver.io/selkies/developer-guide/protocol/)) | MPL-2.0 | best model; [cannot capture a running Wayland session](https://github.com/selkies-project/selkies/blob/main/docs/native.md); own login |
| Sunshine (15 Sep 2026) + [moonlight-web-stream](https://github.com/MrCreativ3001/moonlight-web-stream) 3.1.0, 16 Dec 2026 | WebRTC with TURN, or WebSocket + WebCodecs; keyboard lock | GPL-3.0 | second app with its own pairing |
| KasmVNC 1.5.2, 24 Oct 2026 | VNC server with its own X display (Xvnc) | GPL-2.0 | does not mirror the real desktop |
| RustDesk 1.5.5, 8 Dec 2026 | native app; [web client](https://rustdesk.com/blog/rustdesk-web-client-v2-preview) only with a larger paid Server Pro plan | AGPL-3.0 (app) | no |
| xpra (html5 22.1, 1 Dec 2026) | [shadow mode](https://github.com/Xpra-org/xpra/blob/master/docs/Usage/Shadow.md) mirrors a running desktop | MPL-2.0 (html5) | possible for girni only; Wayland not stated |
| neko 3.2.0, 15 Oct 2026 | browser inside Docker over WebRTC | Apache-2.0 | no |

## 6. Traps

1. `isConfigSupported` is not a test. Decode a real frame.
2. A missing `optimizeForLatency` or B-frames in the stream hold 1 to 5 frames.
3. girni's forced key frames lack SPS and PPS, so a new or reset decoder stays black without `h264parse config-interval=-1`.
4. A browser may reclaim a decoder that was idle for 10 s or hidden ([WebCodecs](https://w3c.github.io/webcodecs/) draft, 19 Nov 2026). A still desktop sends no frames: rebuild and ask for a key frame.
5. `preventDefault` on Ctrl+V kills the `paste` event. Stuck modifiers follow every lost focus unless `release` is sent.
6. girni has `webrtcbin`, but going to PLAYING fails with "libnice elements are not available" (Proven). TURN user and password need percent-encoding in the `turn://` URI.
7. Without `disableVerticalSwipes()` a downward drag closes or minimises the Mini App.
8. From Android 17, an app targeting SDK 37 needs a [local network permission](https://developer.android.com/privacy-and-security/local-network-permission). Telegram Android 13.4.6 targets 36; after it moves, the direct LAN path can fail, so keep TURN.
9. The relay must cap what it buffers for a slow client and drop that client, or memory grows without limit.

## 7. Impossible

- Capturing Alt+Tab, Super, Ctrl+W/T/N with the real keyboard in Telegram Web and in Telegram Desktop on Linux or macOS (on Windows it is not verified). Use the buttons, or `pc.docketrun.in` in Chrome or Edge. Ctrl+Alt+Del on a Windows computer always stays local (Mine).
- Reading the computer's clipboard by script inside Telegram. Use Ctrl+V or the paste box.
- Smooth control when picture and input cross the Stockholm relay.
- A direct or TURN path in Telegram Desktop on Linux: that engine has no WebRTC. It gets VP8 through the relay; Chrome is the better way there.
- Pointer lock on an iPhone and in Telegram Desktop on macOS.

## 8. To install (nothing was installed)

| Where | Package (candidate version) | For |
|---|---|---|
| mercy | `gstreamer1.0-plugins-bad` 1.28.2, `gstreamer1.0-nice` 0.1.23, `gir1.2-gst-plugins-bad-1.0` | WebRTC, `h264parse` |
| mercy | `python3-websockets` (or a venv with system packages) | the PC agent runs on system python |
| girni | `gstreamer1.0-nice` 0.1.18, `gir1.2-gst-plugins-bad-1.0` | WebRTC |
| a Linux computer using Telegram Desktop | `gstreamer1.0-plugins-bad` (optional) | H.264 instead of VP8 |
| Cloudflare | account and one TURN key | TURN |

`aiortc` is no shortcut: 1.18.0 needs Python 3.11, and girni has 3.10.

## 9. For the other parts

- **Capture and input (r5):** damage-driven frames with damage rectangles; pointer as metadata; absolute motion per monitor, relative motion, smooth scroll, evdev keys, Unicode text, release-all; clipboard watch only while a screen session is open.
- **Relay and security:** signalling and relay frames end-to-end encrypted; TURN key stays on the PC; short-lived credentials; bounded buffers; PIN before a screen; notice in Telegram when one opens.
- **Mini App and design:** the screen surface, key bar, paste box, mode and monitor switchers, path badge, and an "Open in browser" button for full keyboard capture.

## 10. Not confirmed

- Nothing ran on a phone or in a real Telegram client; the owner's phone is unknown. His Windows 11 laptop (from the machine notes) is the natural first desktop test.
- Whether WebKitGTK decodes Annex B once `h264parse` is installed: its code labels the input `avc`. If not, send an `avcC` description (Proven to work in Chrome).
- Keyboard lock in Telegram Desktop's WebView2, and the NAT type of the phone's mobile network.
- Chrome may later gate WebRTC to LAN addresses behind a permission; its [post](https://developer.chrome.com/blog/local-network-access) says it is not yet. TURN keeps working then.
- The direct path between a phone outside and these PCs has not been tried; the NAT facts in section 2 only make it likely.
