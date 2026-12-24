# Settings: network, devices, desktop

Part of [SPEC.md](SPEC.md). Packages "network and devices" and "settings and desktop". Contracts: [contracts.md](contracts.md) 10.3, 10.4,
10.5, 11, 17, 18. Reports with exact calls and trial results (background):
`/home/mercy/.claude/runs/20261223-virtual-pc/study/a4-network.md`, `a5-sound-bluetooth.md`, `a6-settings-inventory.md`, `a8-files-apps.md`,
`research/r8-speed-and-usage.md`.

The Settings tab is a list of groups, each a list of pages, searchable:

```
Network    Wi-Fi · Cable ports · Addresses and DNS · VPN · Hotspot · Proxy · Firewall · Ports · Usage · Speed test
Devices    Bluetooth · Sound · Media · Displays · Printers · Cameras · Drives · Mouse · Keyboard
System     (package "system": Power, Processes, Services, Containers, Logs, Updates, Users) · Date and time · Region · About
Desktop    Appearance · Dock · Multitasking · Notifications · Search · Apps · Windows · Clipboard · Accessibility · Privacy ·
           Sharing · Colour · Online accounts · Face Guard (mercy)
```
A page a PC cannot have (girni: Wi-Fi, Hotspot, Bluetooth, Cameras) stays in the list greyed with its sentence. A row never shows a value that
was not read; a set value shows "working" until the PC confirms, then the new value, or the old one with the reason. The quick switches of both
packages (Wi-Fi, Bluetooth, Sound; Night light, Do not disturb) stand with their order in the table of ui-overview.md 1.

## 1. Network pages (package "network and devices")

- **Status strip** on top: connection, address, internet (full / portal / limited / none), public address (on tap, `net.public_ip`).
- **Wi-Fi** (mercy): switch; "Off for 1, 5, 15 minutes"; "Flight mode for …"; scan list (signal bars, lock), [Scan]; tap → connect (saved) or
  password sheet (join); **Saved networks**: autoconnect, priority, metered, forget, **Share** (password and QR code, `D`).
  While Wi-Fi is mercy's only link the switch does not turn it off; it offers "Off for a while".
- **Cable ports**: carrier, speed, connect / disconnect.
- **Addresses and DNS**, per connection: automatic or manual, address, prefix, gateway, DNS, IPv6, MAC, hostname file (`/etc/hosts`).
  girni's `eth0`: every change is `D` with the warning "mercy, its bot and colleagues reach girni at 192.168.29.133. This app goes out through the
  server, so Keep works also when they no longer reach it."
- **VPN**: WireGuard and OpenVPN profiles up/down, import a file, delete; mercy WARP switch.
- **Hotspot**: only when a cable carries the link. **Proxy**: none / manual / automatic. **Firewall**: state and rules (`net.firewall.status`),
  add, delete, switch on (refused without an SSH rule; the sheet lists the ports of `would_close`, today on girni 3000, 11434, 14286 and others that
  colleagues use, each with [Allow]; note: "Ports that Docker publishes are not blocked by this firewall"). **Ports**: listening ports with program
  (`net.ports`), and below them the published ports of the topic `containers`. **Ping** field.
- **Usage**: rates now per interface with 60 s sparkline; per app (TCP) from `netuse` with "other (UDP, short connections)"; per container on
  girni; by hour, day and month (`net.history`) with "since 24 December", the day on which the record began.
- **Speed test**: big [Run] button with the estimate of data used (girni asks first); live gauge per phase; result: down, up, ping, jitter,
  loss, loaded delay, link (mercy: the Wi-Fi band and rate, because it limits the result); history of 30. [Run] is grey while the other PC's
  topic `speed` shows a running test ("girni is testing the same line").

Every change with `rev` follows contracts 11: the change bar appears, the app reconnects, Keep or Go back.

### PC side (`vpc/agent/areas/network.py`, `vpc/agent/network/`; root verbs in the root package)

Reads as the user with `LC_ALL=C.UTF-8`: `nmcli -t -f IN-USE,SSID,BSSID,FREQ,SIGNAL,RATE,SECURITY device wifi list --rescan no` (`-t` escapes `:` as
`\:`), `nmcli -t -f NAME,UUID,TYPE,AUTOCONNECT,ACTIVE,DEVICE,TIMESTAMP connection show`, `nmcli -t -f GENERAL,IP4,IP6 device show IF`, `ip -j
addr|route`, `resolvectl status`, `iw dev IF link`, `rfkill -J` (`/usr/sbin`), `busctl` for NM `Connectivity`, `warp-cli status`, `gsettings get
org.gnome.system.proxy …`. Pass UUIDs and interface names to commands, never SSIDs or profile names. girni's controls: no Wi-Fi hardware and no
Bluetooth adapter.

- **Speed test**: `https://speed.cloudflare.com`: `GET /__down?bytes=25000000` in 6 parallel streams for 10 s (first 2 s not counted), `POST /__up` 5
  MB bodies in 4 streams for 11 s (first 3 s not counted), latency = time to first byte of `bytes=0` minus the `Server-Timing` server time, loss by
  `ping`; own `User-Agent: vpc-speedtest/1` (the default one gets 403); every request under 100 MB; never more than 1.5 GB per direction.
- **Usage per program**: `ss -tinHOe` every 2 s, deltas per socket, grouped by process name or cgroup. A socket whose other end is this PC itself
  (loopback, one of its own addresses) or a Docker network is left out, because its bytes never cross the line.
- **Usage per container**: `ss` does not see a container with a network of its own. Each of those (`HostConfig.NetworkMode` in `GET /containers/json`
  is not `host`) gets a row of kind `container` from `/proc/<pid>/net/dev` without `lo`; `<pid>` is the first in
  `/sys/fs/cgroup/system.slice/docker-<id>.scope/cgroup.procs` (readable without root for all 19 of girni). These figures also hold what containers
  send each other, so `other` never goes below 0.
- **Record of the traffic**, on every PC and with nothing to install: once a minute, also while nobody looks, the agent reads
  `/sys/class/net/<port>/statistics/{rx,tx}_bytes` of each port that has a `device` folder and adds the difference to the hour, the day and the month
  in `usage.json` (48 hours, 62 days, 25 months; saved every 5 minutes and at the end). The first reading only sets the start. After a new boot
  (`/proc/sys/kernel/random/boot_id`), or when a counter is smaller than before, the difference counts from 0.

## 2. Devices pages (package "network and devices")

- **Bluetooth** (mercy): switch (off asks first, names a connected keyboard or mouse, and then goes back after 60 s), "Visible for 3 minutes",
  [Search] (60 s), paired list with battery, connect, trust, block, forget. A pairing question is sent with `emit({"t": "ask", …})`, and the
  app core draws its sheet (ui-shell.md 8).
- **Sound**: output and input with sliders (100 % marked; above only with over-amplification), balance, mute, default, port, profile, per program
  sliders and move, [Test left] [Test right], over-amplification switch. girni: "girni has no sound output; volume controls its dummy device".
- **Media**: what plays (title, artist, position), previous, play/pause, next, seek, volume.
- **Printers**: queues with state and jobs; pause, resume, cancel, test page, print a file (from Files), make it the default, remove; an info line
  "Add a printer on the live screen".
- **Cameras** (mercy): [Take a picture] (through face-guard `http://127.0.0.1:8765/api/snapshot.jpg?raw=1`, else one `ffmpeg` frame); shown
  once, not stored.
- **Drives**: removable drives: mount, unmount, eject, power off, unlock (passphrase).

PC side: sound with `pulsectl==24.12.0` (both PCs; `XDG_RUNTIME_DIR` set; in a thread; balance = one volume per channel); Bluetooth, MPRIS and udisks
with `dbus-fast==5.0.26` (check `/sys/class/bluetooth/hci0` first; pairing needs an own agent `org.bluez.Agent1` registered on the same connection
that calls `Pair`; its `Cancel()` becomes an `ask` of kind `done`); printers `lpstat -p -d -o -v` (hide `user:password@`),
`/usr/sbin/cupsenable|cupsdisable|lpadmin`, `cancel`, `lp`; drives with
`systemd-run --user --wait --pipe --collect -q udisksctl … --no-user-interaction`.

## 3. Displays and settings pages (package "settings and desktop")

- **Displays**: a drawing of the monitors to drag (arrangement), per monitor: on/off, resolution, refresh, scale (mercy 1…2; girni 1 or 2),
  orientation, primary; mirror; night light block (rows 10.5). [Apply] → change bar 60 s. What he keeps also holds after the next login.
- **All other pages**: `<SettingRows panel="…"/>` of the app core (contracts 17) with the rows of contracts 10.5. The core draws every kind (toggle,
  choice, slider, number, text, list editor with add, remove and reorder, action button, info line); a row's `absent` greys it with the sentence;
  an info line for what only a window on the PC can do has a button **Open the live screen**; `rev` rows show the change bar; `tap` rows ask first;
  "Reset" stands in the row's menu. This package delivers the rows and what stands around them.
- **Apps**: grid of installed programs with icons, running marked; sheet: open, open a file or address with it, start at login, default for,
  permissions (`apps.permissions`: a switch per row; none: "This app has not asked for anything yet").
- **Windows**: list with app icon, title, monitor; activate, minimize, close; force quit. Until the extension is active, mercy shows here and under
  Clipboard: "This comes after the next log-out at mercy", because GNOME loads a new extension only at login.
- **Clipboard**: "Get from PC" (shows the text with Copy), a box "Send to PC"; images not handled.
- **Notifications**: send one to the PC (title, text); mercy switch "Forward mercy's notifications to the chat". Whether they also come to a phone is chosen on that
  phone ("This app", ui-shell.md 10.5); the page says so in one line.
- **Face Guard** (mercy): state, reason, since, paused until, camera and seen faces as the chat shows them, lock, unlock (`D`), through the bot's own client `face_guard.call` (`GET /api/status`, `POST /api/lock`,
  `POST /api/unlock`); `guard.unlock` answers `{changed, until}`: `changed` only when it was locked before, `until` the `override_until` of the answer.

PC side: one gi helper `vpc/agent/helpers/gsettings.py` run by `/usr/bin/python3` (JSON on stdin and stdout): `Gio.SettingsSchemaSource.
get_default().lookup(schema, True)` and `has_key` before `Gio.Settings.new_full`; `range_check` before `set_value`; `Gio.Settings.sync()`.
Displays: `org.gnome.Mutter.DisplayConfig` `GetCurrentState`, `ApplyMonitorsConfig(serial, 1 /*temporary*/, logical, {})` for apply,
`2` (persistent) is **not** used (it shows a dialog on the PC that reverts after 20 s); store monitors by vendor, product and serial, never by
connector name. A layout of method 1 is gone after the next login, so **Keep also writes it into `monitors.xml`** (`keep` of `ctx.guard`), which Mutter
reads at login (both tried in a private GNOME Shell on 23 December). The file lies in the `XDG_CONFIG_HOME` of `ctx.env()`, by default `~/.config`, so
that no test ever writes his. Each `<configuration>` with the same monitors is replaced by one with the kept layout, all others stay, and the new file is
written beside and renamed over the old one, which is kept as `monitors.xml.vpc-old`. mercy's file shows the format; screens that are off go under
`<disabled>`, a mirror is several `<monitor>` in one `<logicalmonitor>`. Leave out `<layoutmode>`: GNOME 50 adds it by itself, and GNOME 42 does not
know it.

Permissions: the portal store on the session bus (`org.freedesktop.impl.portal.PermissionStore`, object `/org/freedesktop/impl/portal/PermissionStore`):
`List(table)`, `Lookup(table, id)`, and `SetPermission(table, false, id, app, values)` to change one. The store writes an app as its desktop id without
`.desktop`, a snap as `snap.<name>`, in table `gnome` with `.desktop`. Allowed and refused are `["yes"]` and `["no"]`, in table `gnome` `["GRANTED"]` and
`["DENIED"]`, in table `location` `["EXACT", "<seconds>"]` and `["NONE", "<seconds>"]`. Snaps: `snap connections <name>` (slot `-` = not connected).

Apps: `Gio.AppInfo.get_all()` filtered by `should_show()` with the session's `XDG_DATA_DIRS` (else snaps are missing); start with
`systemd-run --user --scope --collect --slice=app.slice -- gio launch FILE`, `env=` the session environment (never the agent's), output to
`/dev/null`. Windows: mercy our extension `virtual-pc@docketrun` (D-Bus `in.docketrun.Pc1` at `/in/docketrun/Pc1`: `Windows() → s` (JSON
`[{id, title, app, pid, monitor, focused, minimized}]`), `Activate(t)`, `Minimize(t)`, `Close(t)`, `GetClipboard() → s`, `SetClipboard(s)`;
`metadata.json` `shell-version ["50"]`, `session-modes ["user","unlock-dialog"]`); girni gets no extension, its windows go through `Wnck` in a helper.
Clipboard girni: a long-lived GTK helper keeps owning the selection. Notifications: `notify-send` to send, `busctl --user monitor --json=short` on
`org.freedesktop.Notifications` `Notify` to read (drop calls with hint `x-shell-sender-pid`, which are duplicates). It reads while `notify.forward` is on or a
phone wants them (contracts 19.6), and not otherwise.
Sharing: `grdctl rdp|vnc enable|disable`, `systemctl --user enable --now gnome-remote-desktop`, `rygel` user unit.

## 4. Tests

Network: parse fixtures of the `nmcli`, `ip`, `iw`, `ss` outputs of both PCs (with `\:` and strangers' names `<img…>`); speed math with a fake server
(403 and 429 handled, 100 MB never requested); `rev` actions produce a change and restore; the traffic record adds up over an hour, a restart of the
agent, a new boot and a counter that went back; in `netuse` a loopback socket counts nowhere, a container on a bridge has its row and one on the
host's network none of its own. Devices: pulsectl and dbus answers faked; a pairing question (`ask`) answered by `bt.answer`; girni caps hide
Bluetooth; Run is grey while the other PC tests.

Settings: **every row that can be written is written once and read back**: those of gsettings through the helper with another value of their kind into a
private keyfile (`GSETTINGS_BACKEND=keyfile` and a private `XDG_CONFIG_HOME`; this touches nothing on the desktop), the others (accent, extensions, colour
service, language and formats, Trash, `ubuntu-insights`) against fakes. The helper refuses a bad value and an unknown key without crashing; every row id
of 10.5 exists and has a backend or an `act` that is in the registry. Desktop: `display.apply` calls method 1 and restores on timeout with a fake
DisplayConfig; after Keep a private headless GNOME Shell with two `--virtual-monitor` that starts with the written `monitors.xml` has the kept layout, and
the other configurations of the file are still in it; `apps.permissions` reads a store with entries of an app and of a snap, and changing one writes the
values of its table; closing a window whose process is protected goes through, force quit of it answers `need_danger`; `sys.sharing` calls `grdctl` and
the user units; the monitor of notifications runs with `notify.forward` on, or when a phone wants them (then with `chat=False`), and ends when neither holds.

Every action and topic of a package answers in its shape. Web: the pages of each package render with their fixtures; Bluetooth asks for off and names a
connected keyboard; the firewall sheet lists `would_close`; each package's quick switches have the `order` and `home` of ui-overview.md 1.
