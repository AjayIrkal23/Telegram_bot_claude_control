# R6: what similar tools offer, what to copy and what to reuse (23 December 2026)

**Run** = a command on mercy or girni. **Read** = the project's own page or source. **Mine** = my conclusion. All links were opened on 23 December 2026;
versions come from the GitHub API.

## 1. Answer

- No product drops in. None meets the design (opened inside Telegram, the PC decides, the relay sees only ciphertext) on both mercy (Wayland) and girni (X11) (Mine).
- The closest whole product is MeshCentral (desktop, terminal and files in a browser, both agents dial out, Apache-2.0). Its server reads the sessions
  and has its own logins, so the production server at Docketrun would control both PCs. Do not use it; learn from it (Mine).
- Build a thin app and agent and reuse: **xterm.js** (terminal, inside tmux), **Guacamole's input modules** (keys, phone touchpad, on-screen keys), GNOME's own
  **Mutter D-Bus API** (input and clipboard, present on both PCs, Run) and **NetworkManager checkpoints** (a4).
- For the mouse-and-keyboard order: absolute mouse on computers; buttons for the keys a browser keeps; "Open in browser" for full capture (agrees with r1);
  on the phone, touchpad mode by default.
- Largest gaps in his own list: files, clipboard, alerts, terminals that survive a dropped link, saved commands, a warning about who works on girni, view only.

## 2. Functions that these tools offer

"Asked" is what he named. "Not named" is what he did not say and will miss. "(today)" marks what the bot already does.

| Group | Asked | Not named, he will miss it | Seen in |
|---|---|---|---|
| Access and safety | full access as user and root; Telegram and pc.docketrun.in; GitHub login (today) | list and removal of devices, view only, per-feature switches, notice on the PC when watched, app auto-lock, lock the PC after leaving, action log, one button that closes all | RustDesk, MeshCentral, Cockpit, KDE Connect |
| Overview | CPU, RAM, network use, speed test; both PCs (today) | each core, GPU and video memory, temperatures, fans, disk space and health, uptime, history graphs, "restart needed" | Netdata, Beszel, Cockpit |
| Alerts and automation | none named | PC offline, disk full, hot CPU or GPU, someone logs in to girni, long command finished, GPU free again, planned actions, saved command buttons | Beszel, DS finder, pdagent, KDE Connect, Webmin |
| Terminal | a real terminal, sudo and user, in any folder | several tabs that survive disconnects, extra keys, copy and paste, search in output, output sent as a file, snippets | ttyd, Termux, MeshCentral |
| Screen and input | all monitors live, computer mouse and keyboard, finger as mouse, smooth | monitor picker and zoom, special keys, type and paste text, clipboard both ways, screenshot to the chat, quality setting, sound from the PC, blank the monitor | Guacamole, noVNC, AnyDesk, RustDesk, PiKVM |
| Files | implied by "complete access" | browse, search, upload, download, rename, move, delete to trash, edit text, zip, "what fills the disk" | FileBrowser, Webmin, KDE Connect |
| Network and Bluetooth | Wi-Fi and Bluetooth on and off, change IP | Wi-Fi scan, join and forget, DNS, VPN, firewall, open ports, ping, public IP, Bluetooth pair, forget and battery | Cockpit, Webmin |
| Settings, sound, devices | "even the settings" | volume and output, microphone, media keys, brightness, resolution, night light, wallpaper, keyboard layout, date and time, printers, USB eject, camera picture | Unified Remote, KDE Connect |
| Power and session | restart; enable or disable anything | lock, log out, suspend, shutdown with delay, message and cancel; who is logged in; power-on (girni only, a7) | Cockpit, DS finder, JetKVM |
| Processes, services, software, users | "each and every part" | search and kill processes, units with logs, cron and timers, Docker start, stop and logs, apt, snap and firmware updates, users, passwords, SSH keys | Cockpit, Webmin, Portainer, Unraid |
| Apps, phone and PC | none named | start an app, switch and close windows, open a link on the PC, send a photo or file to it, find it by a beep, PC notifications in the chat | KDE Connect, DS finder, pdagent |

## 3. How the good ones solve five problems (copy these)

**Access rights**
- Cockpit has a visible switch between limited and administrative access and asks for the password to raise it ([superuser-dialogs](https://github.com/cockpit-project/cockpit/blob/main/pkg/lib/superuser-dialogs.tsx)); idle logout is a setting, off by default ([cockpit.conf](https://github.com/cockpit-project/cockpit/blob/main/doc/modules/man/pages/cockpit.conf.5.adoc)).
- RustDesk has `full`, `view` and `custom` access, a switch per feature (keyboard, clipboard, files, audio, restart), one-time and permanent passwords,
  approval by click, idle disconnect and "lock after session end" ([settings](https://rustdesk.com/docs/en/self-host/client-configuration/advanced-settings/)).
- MeshCentral can ask or notify the person at the PC, shows a privacy bar, drops idle users and offers root, user or login shell ([schema](https://github.com/Ylianst/MeshCentral/blob/master/meshcentral-config-schema.json)).
- KDE Connect: the phone sends only the id of a command that was defined on the PC ([runcommand.js](https://github.com/GSConnect/gnome-shell-extension-gsconnect/blob/main/src/service/plugins/runcommand.js)), and remote input has an off switch.
- Netdata needs a higher permission to see process command lines ([docs](https://learn.netdata.cloud/docs/top-consumers/processes)). Portainer sells finer roles in its paid edition ([roles](https://docs.portainer.io/admin/user/roles)). Webmin limits each user per module, down to "only reboot or shutdown" ([ACL](https://webmin.com/acl.html)).

**Reconnect**
- Home Assistant's library reconnects, subscribes again by itself and reports `ready` and `disconnected` ([README](https://github.com/home-assistant/home-assistant-js-websocket)).
- Guacamole retries after a 15 s countdown only for errors that can heal ([source](https://github.com/apache/guacamole-client/blob/main/guacamole/src/main/frontend/src/app/client/directives/guacClientNotification.js)); noVNC has `reconnect` and `reconnect_delay`.
- Cockpit says "The machine is rebooting" and offers "Reconnect" instead of a bare error ([failures](https://github.com/cockpit-project/cockpit/blob/main/pkg/shell/failures.tsx)).
- ttyd's pattern `tmux new -A -s name` keeps the shell while the browser is away ([README](https://github.com/tsl0922/ttyd)).
- Beszel: the agent dials out with a token and a machine fingerprint, and the hub proves itself by signing the token ([security](https://beszel.dev/guide/security)).

**Long lists**
- Cockpit's log page follows from a journal cursor, stops a query at 5,000 entries, then offers "Load earlier entries", with filters for priority, boot, time and text
  ([logsJournal](https://github.com/cockpit-project/cockpit/blob/main/pkg/systemd/logsJournal.jsx)). Its services page filters by name or description.
- The bot today pages 20 buttons and searches by typing. Mine: sort, filter and limit on the PC, send at most a few hundred rows, keep rows still under a finger.

**Dangerous actions**
- Cockpit's restart and shutdown dialog has a delay (none, 1, 5, 20, 40, 60 minutes or a time) and a message to logged-in users ([dialog](https://github.com/cockpit-project/cockpit/blob/main/pkg/lib/cockpit-components-shutdown.jsx)).
- Cockpit changes the network under an NM checkpoint (7 s there). If it cannot remove the checkpoint afterwards, the change was undone, and it asks whether to
  apply it anyway ([interfaces.js](https://github.com/cockpit-project/cockpit/blob/main/pkg/networkmanager/interfaces.js)).
- Home Assistant: any action can carry a confirmation with its own title, text and buttons; tap, hold (0.5 s) and double tap are separate ([actions](https://www.home-assistant.io/dashboards/actions/)).
- PiKVM asks "Are you sure?" before a power button ([atx.js](https://github.com/pikvm/kvmd/blob/master/web/share/js/kvm/atx.js)).
- Mine: hold to restart or power off; on girni the dialog lists who is logged in and what runs (a7, section 9).

**Small screens, touch, computer input**
- Guacamole has two phone modes: absolute (tap clicks, hold right-clicks) and touchpad (drag moves, tap clicks, two fingers right, three middle, two-finger
  drag scrolls, tap then drag drags). Its menu opens with Ctrl+Alt+Shift or a swipe from the left, and on-screen keys send what the browser keeps ([manual](https://guacamole.apache.org/doc/gug/using-guacamole.html)).
- noVNC: one, two, three finger taps = left, right, middle; long press right; two-finger drag scrolls; pinch sends Ctrl+wheel ([rfb.js](https://github.com/novnc/noVNC/blob/master/core/rfb.js)).
- AnyDesk: mouse, touchpad and touch-to-touch modes; two-finger zoom, three-finger scroll; buttons for special keys, Ctrl+Alt+Del, screen switch and privacy screen ([help](https://support.anydesk.com/docs/anydesk-for-android)).
- JetKVM releases all keys on blur and when hidden and locks the keyboard in full screen ([source](https://github.com/jetkvm/kvm/blob/dev/ui/src/components/WebRTCVideo.tsx)); it offers saved key macros and typed paste ([site](https://jetkvm.com/software)).
- Termux shows two rows of extra keys: `ESC / - HOME UP END PGUP` and `TAB CTRL ALT LEFT DOWN RIGHT PGDN` ([source](https://github.com/termux/termux-app/blob/master/termux-shared/src/main/java/com/termux/shared/termux/settings/properties/TermuxPropertyConstants.java)).
- Mine: pinch zooms the picture locally (not Ctrl+wheel); one bottom bar holds keys, keyboard, monitor and mode; one search box finds any action.

## 4. Projects, versions, licences

Rule (Mine): take code from MIT, Apache-2.0, BSD and Zlib (keep the notices); MPL-2.0 files may be used as separate files that stay MPL; use LGPL only as an
unchanged library; only learn from GPL, AGPL and closed products, because they would bind the whole app if it were ever shared.

| Project | Newest seen (2026 unless said) | Licence | Code? |
|---|---|---|---|
| Apache Guacamole | 1.6.0 (23 Jun 2025), commits Dec | Apache-2.0 | yes |
| xterm.js | 6.0.0 (22 Dec 2025) | MIT | yes |
| noVNC; Selkies | 1.7.0 (28 Apr); 2.3.1 (19 Dec) | MPL-2.0 | separate files |
| MeshCentral and MeshAgent | 1.3.2 (25 Nov) | Apache-2.0 | yes |
| Home Assistant; Beszel | 2026.12.3 (19 Dec); 0.21.2 (12 Nov) | Apache-2.0; MIT | yes |
| Webmin; Portainer CE | 2.680 (28 Nov); 2.45.6 (17 Dec) | BSD-3; Zlib | yes |
| ttyd | 1.7.7 (Mar 2024), commits Nov | MIT | yes |
| FileBrowser Quantum (the original project is archived) | 2.1.1 (21 Dec) | Apache-2.0 | yes |
| Cockpit | 375 (16 Dec) | LGPL-2.1+ | learn |
| KDE Connect; GSConnect | 26.12; v74 (18 Oct) | GPL | learn |
| PiKVM; JetKVM | 4.180 (9 Jul); 0.5.12 (10 Dec) | GPL-3; GPL-2 | learn |
| Netdata | 2.13.1 (17 Dec) | agent GPL-3+, UI NCUL1 | learn |
| RustDesk | 1.5.5 (8 Dec) | AGPL-3.0 | learn |
| AnyDesk, TeamViewer, Unified Remote, Synology DS finder, Unraid | not checked | closed | learn |
| Telegram PC bots: [pdagent](https://github.com/techgniouss/pdagent) (MIT); pc-controller-bot (GPL-3) | commits Dec, Windows only | | ideas |

From the Telegram bots: buttons first, file access only in approved folders, schedules and watchers (pdagent); a phone "trackpad" over a faint picture (pc-controller-bot).

## 5. Parts to use as they are, and what works on which PC

| Part or function | mercy (26.04, GNOME 50, Wayland) | girni (22.04, GNOME 42, X11) |
|---|---|---|
| `@xterm/xterm` 6.0.0, `addon-fit` 0.11.0, `addon-webgl` 0.19.0 | in the web page | in the web page |
| Guacamole 1.6.0 `Keyboard`, `Mouse.Touchpad`, `Mouse.Touchscreen`, `OnScreenKeyboard`, `InputSink` | in the web page | in the web page |
| Mutter `RemoteDesktop` and `ScreenCast` D-Bus (input, clipboard, monitors) | present (Run) | present (Run), not tried on X11 |
| NetworkManager checkpoint (a4) | yes | yes |
| tmux (terminals survive) | 3.6a | 3.2a |
| Selkies as a whole screen product | no: "an already-running Wayland session cannot be captured" ([docs](https://docs.selkies.io/latest/native/)) | possible, but with its own server and login |
| MeshAgent's screen capture through DRM (root, no GNOME API, [PR 351](https://github.com/Ylianst/MeshAgent/pull/351), merged 4 Sep) | a fallback; NVIDIA not checked | not needed |
| `guacd` (RDP and VNC gateway) | not in apt | 1.3.0 only |
| Installed remote desktops as an emergency door outside Telegram | AnyDesk 8.1.0, running | AnyDesk 6.3.0, RustDesk 1.4.0, TeamViewer 15.62.4 |
| Cockpit (apt 360 / 264), Portainer, Netdata, file manager pages | cannot sit inside the app (section 8) | same |

## 6. Exact calls

The JavaScript ran in a Node sandbox with made-up events, not in a browser. The D-Bus calls were read, not run. Copy `Event.js`, `Position.js`,
`Mouse.js` and `Keyboard.js`, with their Apache headers, from [guacamole-client 1.6.0](https://github.com/apache/guacamole-client/tree/1.6.0/guacamole-common-js/src/main/webapp/modules); these four load alone.

```js
const pad = new Guacamole.Mouse.Touchpad(layer);             // layer lies exactly over the drawn picture
pad.currentState.x = layer.offsetWidth / 2;                  // otherwise it starts at 0,0
pad.currentState.y = layer.offsetHeight / 2;
pad.onEach(['mousedown', 'mousemove', 'mouseup'], ({state: s}) => send({t: 'ptr',
  x: s.x / layer.offsetWidth, y: s.y / layer.offsetHeight,   // 0..1 of the monitor, as in r1
  left: s.left, middle: s.middle, right: s.right, wheelUp: s.up, wheelDown: s.down}));
const kb = new Guacamole.Keyboard(view);                     // gives X11 keysyms; view must be focusable
kb.onkeydown = (k) => { send({t: 'keysym', k, down: true}); return false; };   // false = preventDefault
kb.onkeyup = (k) => send({t: 'keysym', k, down: false});
window.addEventListener('blur', () => kb.reset());           // releases every held key
```

Run: tap gave a left click, two-finger tap a right click, two-finger swipe down the wheel, sideways nothing; a 30 px drag moved 73 px (it accelerates).
The keyboard gave 0x61 for `a`, 0xffe3 for Control, 0xff09 for Tab, and `reset()` released the held keys.

The same calls on both PCs, session bus ([interface, mutter 50.2](https://github.com/GNOME/mutter/blob/50.2/data/dbus-interfaces/org.gnome.Mutter.RemoteDesktop.xml); 42.9 has them too). GSConnect injects this way ([input.js](https://github.com/GSConnect/gnome-shell-extension-gsconnect/blob/main/src/service/components/input.js)).

```text
org.gnome.Mutter.RemoteDesktop  CreateSession() -> rd            (read rd.SessionId)
org.gnome.Mutter.ScreenCast     CreateSession({'remote-desktop-session-id': SessionId}) -> sc
sc.RecordMonitor('DP-4', {'cursor-mode': u 1}) -> stream          (one per monitor; 1 = cursor drawn in)
rd.Start()                                                        (starts both)
rd.NotifyPointerMotionAbsolute(stream, x*width, y*height)         (s d d; size from the stream's Parameters)
rd.NotifyPointerButton(0x110, true)                               (i b; 0x110 left, 0x111 right, 0x112 middle)
rd.NotifyPointerAxisDiscrete(0, 1)                                (u i; axis 0 vertical, + is down; 1 horizontal)
rd.NotifyKeyboardKeysym(0xffe3, true)                             (u b; the number Guacamole gives)
```

Terminal: `tmux -L vpc new-session -A -s <name> -c '<folder>/'`, then `term.onData` to the PC and `term.onResize` for the size. Count the bytes done in the
`term.write(data, done)` callback and pause the PTY above about 500 KB not yet processed ([flow control](https://xtermjs.org/docs/guides/flowcontrol/)).

## 7. Traps

1. `Guacamole.Keyboard(document)` also swallows typing in the app's own fields. Attach it to the screen view and call `reset()` on leaving.
2. `return false` on Ctrl+V stops the `paste` event, which is how the computer's clipboard arrives. Let Ctrl+V pass and listen for `paste` (r1).
3. Guacamole's coordinates are CSS pixels of the element. Its touchpad scrolls vertically only and has no zoom: add both, and call `disableVerticalSwipes()`.
4. Do not queue restart, kill or network commands while offline. Home Assistant's library can hold messages until it reconnects, which suits reads only.
5. Without flow control a command such as `yes` freezes the phone.
6. xterm.js 6 is weak by touch ([issue 5377](https://github.com/xtermjs/xterm.js/issues/5377), open; users report worse scrolling in 6.0): test early, add scroll buttons.
7. tmux expands `#(...)` in `-c`: double each `#` (the repository's own rule).
8. Command lines and environments of processes carry tokens: show them only at the higher level.
9. girni is shared. A restart without the list of users and running programs, or a screen view without a notice, hurts colleagues.

## 8. Not possible

- Telegram Web and Desktop cannot take every key: browser and system keep some (Guacamole says the same of itself). Full capture needs a top-level page in
  Chrome or Edge, full screen started by script and `navigator.keyboard.lock()` ([MDN](https://developer.mozilla.org/en-US/docs/Web/API/Keyboard/lock), [spec](https://wicg.github.io/keyboard-lock/)). Firefox and Safari lack it. Windows keeps Ctrl+Alt+Del: send it by button.
- The computer's clipboard cannot be read on its own inside Telegram; only what he pastes arrives (r1).
- Cockpit, Portainer, MeshCentral, Netdata or a file manager cannot be shown inside the app as they are: each is its own web server and login, and a relay
  that sees only ciphertext cannot serve their pages (Mine).
- No one product gives the live screen for both PCs under this design (section 5). mercy cannot be powered on from afar (a7).

## 9. Must be installed

Nothing on either PC for these parts. The web build takes the three `@xterm` packages from npm. Copy the Guacamole files into the repository: the npm package
`guacamole-common-js` is a third party's repack.

## 10. What the other parts must know

- Input: r1 sends `code` and `key`; Guacamole gives keysyms that Mutter takes directly. Choose one wire format before building. I advise the keysym (Mine),
  plus `code` only if shortcuts must follow the PC's layout (noVNC sends both when it can). Mutter's session also has clipboard calls (`EnableClipboard`, `SetSelection`, `SelectionRead`).
- Screen: record each monitor with `RecordMonitor`. The DRM way (MeshAgent) is the second choice if the GNOME way fails.
- App design: confirm dialog as in Home Assistant, a floating button (and Ctrl+Alt+Shift) that reaches the toolbar while keys are captured.
- Security: Telegram Web K's frame grants no passkey permission, Web A's does ([Web K](https://github.com/morethanwords/tweb/blob/master/src/components/webApp.tsx), 14 Dec; [Web A](https://github.com/Ajaxy/telegram-tt/blob/master/src/util/browser/iframe.ts), 19 Dec), so rely on passkeys only in the browser door. Add "view only".
- Chat: offline alerts need no new service, since mercy and girni already watch each other.

## 11. Not confirmed

- Nothing was tried on a phone, in a browser or inside Telegram, and no Mutter session was opened. The touchpad's feel and terminal scrolling are untested.
- AnyDesk's help page may be older than the app. TeamViewer, DS finder and Unraid serve only as sources of ideas, read from search summaries of vendor pages.
- Which MeshCentral release carries the DRM capture, and whether it works with NVIDIA.
- One GitHub search found no maintained Linux Telegram bot worth reusing; that does not prove there is none.

## 12. For the owner

Should girni's screen show a notice while he watches or controls it, since colleagues use the same login? Recommended: yes.
