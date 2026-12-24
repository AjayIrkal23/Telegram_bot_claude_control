# A5: Bluetooth, sound, media, printers, cameras, removable drives (23 December 2026)

Read on mercy (local) and girni (ssh). Nothing was switched, mounted, printed or installed. "Proven" means a command showed it; "read" means a doc or source file.
Trials that did something, all ended by themselves: one 6 s Bluetooth discovery, a pairing agent registered and removed, short captures of output monitors with nothing kept, one capture that opened mercy's microphone for one buffer (4.3), transient user units, and temporary folders on girni (removed).

## 1. Recommendation

- One module per PC, inside the long-running PC process. Libraries: `pulsectl` (sound) and `dbus-fast` (Bluetooth, players, drives), pip into the bot's venv. CUPS by command line. Cameras through face-guard or GStreamer.
- Run that process as a **systemd user service** (linger is already on). It then has the session bus, the audio socket and the desktop's polkit rights. The present system service reaches bus and audio only with variables set, and never has those rights.
- Every area reports what this PC can do, with a reason when it cannot. girni has no Bluetooth, camera or real sound device.

## 2. One interface for both PCs

```
caps()     -> per area: available, reason, facts (adapter, audio server, real output, cameras, removable drives)
bt.*       state, set(powered|pairable|discoverable), scan(seconds), pair(mac), answer(id,value), connect, disconnect, trust, block, forget
sound.*    state, volume(name, [per channel]), mute, default, port, profile, stream(id, volume|mute|move), test(sink, side), listen(sink)
media.*    list, do(player, PlayPause|Next|Previous|Stop|Seek|SetPosition|volume)
print.*    list, pause, resume, cancel(job), testpage
camera.*   list, snapshot(id)
drive.*    list, mount, unmount, eject, poweroff, unlock
events     bt.changed, bt.ask (a pairing question), sound.changed, media.changed, drive.changed
```
Name things by what stays: Bluetooth address, sink or source name, printer name, udisks drive id, `/dev/v4l/by-id/` path. Index numbers change.

## 3. Environment (proven on both PCs)

The bot service has neither `XDG_RUNTIME_DIR` nor `DBUS_SESSION_BUS_ADDRESS`. Without them `wpctl` says "Could not connect to PipeWire", `pactl` says "Connection refused", `pulsectl`'s `connect(timeout=5)` times out. If the code stays in a system service, set:
`XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus` (dbus-fast needs the second one; it does not derive it from the first).

## 4. Exact calls

### 4.1 Bluetooth (mercy, BlueZ 5.85; D-Bus policy lets every local user do everything, no sudo)

- Does it exist: `test -e /sys/class/bluetooth/hci0`. Never call `bluetoothctl` without this and a timeout.
- List: `GetManagedObjects` on `org.bluez` `/`: `Adapter1` (Powered, Pairable, Discoverable, Discovering), `Device1` (Address, Alias, Icon, Paired, Trusted, Connected, RSSI), `Battery1.Percentage` (absent when unknown; `BatteryProviderManager1` is present for the audio server to supply headset levels, no headset tried).
- Power: set `Adapter1.Powered`. If rfkill blocks it: `/usr/sbin/rfkill unblock bluetooth` (`/dev/rfkill` has an ACL for the user). `org.gnome.SettingsDaemon.Rfkill BluetoothAirplaneMode` (session bus, writable by introspection, not set) keeps GNOME's switch in step.
- Discoverable: `DiscoverableTimeout=180`, `Discoverable=true`, `Pairable=true`; put both back afterwards. mercy now: discoverable no, pairable no.
- Scan: `Adapter1.StartDiscovery`; new devices arrive as `InterfacesAdded`. Proven with a 6 s trial: `Discovering True`, 5 devices seen (names not kept), `False` again after the connection closed without StopDiscovery, and 0 devices listed 35 s later.
- Pair: register the agent, `Device1.Pair()`, then `Trusted=true`, `Connect()`. Forget: `Adapter1.RemoveDevice(path)`.

Agent, proven as a plain user (`RegisterAgent: ok`, `UnregisterAgent: ok`, dbus-fast 5.0.26 and 5.2.0). Types are `DBusObjectPath, DBusStr, DBusUInt32, DBusUInt16` from `dbus_fast.annotations`; reject with `raise DBusError("org.bluez.Error.Rejected", ...)`:
```
RequestPinCode(o)->s        ask for a PIN (old devices; suggest 0000)
DisplayPinCode(o,s)         show it
RequestPasskey(o)->u        ask for the 6 digits shown on the device
DisplayPasskey(o,u,q)       "type this on the keyboard"; q = digits typed so far
RequestConfirmation(o,u)    "does the device show 123456?" (zero padded); return = yes
RequestAuthorization(o), AuthorizeService(o,s)     yes / no
Cancel(), Release()         close the dialog
bus.call(Message(destination="org.bluez", path="/org/bluez", interface="org.bluez.AgentManager1",
                 member="RegisterAgent", signature="os", body=[PATH, "KeyboardDisplay"]))
```
Who answers (read, BlueZ `doc/org.bluez.Device.rst`, `AgentManager.rst`): `Pair()` uses the agent of the **same connection** that calls it, so the app's questions come to our agent and GNOME is not disturbed. For pairing started from the phone or device, call `RequestDefaultAgent` only during the discoverable window, then `UnregisterAgent`. GNOME's own agent is in `libgnome-bluetooth-ui`, which Settings links; no `gnome-shell` script registers one. The methods must be `async` and wait for the app; `Cancel()` means the request failed first, so close the dialog.
Chat fallback: `timeout 15 bluetoothctl show | devices Paired | info MAC | power on|off | --timeout 10 scan on | connect MAC | trust MAC | remove MAC`.

### 4.2 Sound: one `pulsectl` path for both (proven)

mercy answered `PulseAudio (on PipeWire 1.6.2) 15.0.0`, girni `pulseaudio 15.99.1`, with the same script.
```python
with pulsectl.Pulse("pc-app", connect=False) as p:
    p.connect(timeout=5)
    p.server_info().default_sink_name; p.sink_list(); p.source_list(); p.card_list(); p.sink_input_list()   # programs
    p.volume_set(obj, pulsectl.PulseVolumeInfo([0.6, 0.4]))        # one value per channel = balance
    p.mute(obj, True); p.default_set(sink); p.port_set(sink, "analog-output-headphones")
    p.card_profile_set(card, "off"); p.sink_input_move(stream.index, sink.index)
    p.event_mask_set("sink", "source", "sink_input", "card", "server")   # then event_callback_set + event_listen
```
1.0 = 100 % of the desktop slider; the library stops at 152.5 %. Allow above 100 % only when the user turns over-amplification on (`org.gnome.desktop.sound allow-volume-above-100-percent`, false on both). If running programs should follow a new default output, move them with `sink_input_move`; whether the servers do it alone was not tested.

Now: mercy outputs `Ryzen ... analog-stereo` 100 % (default) and `GA107 ... hdmi-stereo` 40 %; inputs `Ryzen ... analog-stereo` 35 % (default, pinned) and the USB camera mic, muted at 0 %. girni only `auto_null` "Dummy Output" 82 %; its one card (NVIDIA HDMI) is `off` and every HDMI port is "not available".

Test tone (left; `panorama=1` = right). The pipeline ran on both with `fakesink`; no tone was played:
`gst-launch-1.0 audiotestsrc num-buffers=50 samplesperbuffer=960 freq=440 volume=0.2 ! audio/x-raw,rate=48000,channels=1 ! audiopanorama panorama=-1 ! audio/x-raw,channels=2 ! pulsesink device=<sink>`

### 4.3 Hear the PC in the app: possible on both, cheap

```
PULSE_PROP='node.dont-fallback=true node.dont-reconnect=true' gst-launch-1.0 pulsesrc device=<sink>.monitor !
  audioconvert ! audio/x-raw,rate=48000,channels=2 ! opusenc bitrate=96000 bitrate-type=constrained-vbr dtx=true ! appsink
```
- Send one 20 ms Opus packet per message. If the screen part uses WebRTC, add this as its audio track instead (lip sync comes free).
- Browser: WebCodecs `AudioDecoder`, codec `opus` (Chrome and Android WebView 94+, Firefox 130+, Safari and iOS 26+; MDN compat data). Otherwise a WASM Opus decoder into an `AudioWorklet` (Safari 14.1+). A "Listen" tap is needed to start audio.
- Cost, measured: 10 s capture and encode = 0.08 s CPU and 15 MB on mercy, 0.38 s and 42 MB on girni. Encoding 60 s of noise = 0.33 s CPU (mercy), 0.66 s (girni): about 1 % of one core.
- Network: 96 kbit/s while something plays; 618 bytes for 3 s of an idle output with `dtx` and VBR.
- Fallback trap, proven on mercy (pipewire-pulse): asking for a source that does not exist records **the default microphone** and reports success (`device=a5-no-such` gave `current-device = alsa_input...Ryzen`). A wrong `*.monitor` name records the default output's monitor. girni fails properly ("No such entity"). With the `PULSE_PROP` above mercy fails too. Also take the name from a fresh `sink_list`, require the `.monitor` ending, and check the stream's source after connecting. (Finding this opened the real microphone for one buffer into `fakesink`; nothing was kept.)
- One start in about a dozen ended "Disconnected: Entity killed" (cause unknown; four later starts from an idle sink worked). Retry once.

### 4.4 Media players (MPRIS, session bus)

```
busctl --user --no-legend list | awk '{print $1}' | grep '^org.mpris.MediaPlayer2\.'
busctl --user --json=short get-property $N /org/mpris/MediaPlayer2 org.mpris.MediaPlayer2.Player Metadata
busctl --user call $N /org/mpris/MediaPlayer2 org.mpris.MediaPlayer2.Player PlayPause   # Next, Previous, Stop, Seek x, SetPosition ox
```
Metadata keys: `xesam:title`, `xesam:artist`, `mpris:length` (µs), `mpris:artUrl`, `mpris:trackid`. `Position` sends no change signal (read, MPRIS spec): poll it while the page is open. No player ran on either PC, so only the listing was run. With MPRIS no media key has to be injected.

### 4.5 Printers (CUPS 2.4.16 mercy, 2.4.1 girni)

```
LC_ALL=C lpstat -p -d ; lpstat -o ; lpstat -v            # hide user:password@ in addresses
ipptool -tv ipp://localhost/printers/NAME get-printer-attributes.test     # state, reasons, queued jobs
/usr/sbin/cupsdisable NAME ; /usr/sbin/cupsenable NAME   # pause, resume
cancel JOBID ; cancel -a NAME
lp -d NAME /usr/share/cups/data/default-testpage.pdf
```
Both users are in `lpadmin`, which CUPS counts as operator; an operator-only request (`lpinfo -v`) worked without a password. Pause, resume, cancel and print were not run. `pycups` is in `/usr/bin/python3` on both (not in the venv) if JSON is preferred.
Now: mercy has HP Smart Tank 530 (network, idle), IT4R and IT4R-2 (USB labels, idle), TVSE-LP-46 and TVSE-raw (disabled, "Unplugged or turned off"). girni has the HP only. No default printer, no jobs.

### 4.6 Cameras

- List without a picture: `ioctl VIDIOC_QUERYCAP` on each `/dev/video*`. mercy: `video0` capture (MJPG, YUYV) "USB Camera", `video1` metadata only (hide it). girni: no camera.
- mercy's camera is **held by the root service face-guard** (`lsof`: `/opt/face-guard/guard.py` on `/dev/video0`).
- One picture while face-guard runs: `GET http://127.0.0.1:8765/api/snapshot.jpg?raw=1` (read in `/opt/face-guard/web.py`, not called). If it does not run: `ffmpeg -f v4l2 -input_format mjpeg -i /dev/v4l/by-id/usb-XC-TECH_USB_Camera_20250413.1607-video-index0 -ss 1 -frames:v 1 out.jpg` (skips the dark first frames; not run).
- mercy is not in group `video`; its access to `/dev/video0` is an ACL from the desktop seat, so expect none when nobody is logged in (not tested).

### 4.7 Removable drives (udisks2)

- List: `lsblk -J -o NAME,PATH,TYPE,SIZE,RM,HOTPLUG,TRAN,RO,FSTYPE,LABEL,MOUNTPOINTS` plus udisks `Drive.ConnectionBus, Removable, Ejectable, CanPowerOff, MediaAvailable` and `Block.HintSystem, HintIgnore`.
- Offer actions only for (`ConnectionBus=usb` or `Removable`) with media and not HintSystem or HintIgnore. Never for `/`, `/boot`, swap.
- Proven with `pkcheck` on both PCs, actions mount, eject, power off, mount system disk: bot service = **needs password**; a transient user unit = **yes**. From a system service therefore:
```
systemd-run --user --wait --pipe --collect -q udisksctl mount   --no-user-interaction -b /dev/sdX1
systemd-run --user --wait --pipe --collect -q udisksctl unmount --no-user-interaction -b /dev/sdX1
systemd-run --user --wait --pipe --collect -q udisksctl power-off --no-user-interaction -b /dev/sdX
```
- Eject: D-Bus `org.freedesktop.UDisks2.Drive.Eject`. Locked (LUKS) stick: `Encrypted.Unlock(passphrase)`. Busy: show `lsof +f -- <mount point>`, never force. These need a logged-in desktop. Without one use root and say so: udisks mounts into the calling user's own folder (`man udisks`), so a root mount is not in the user's.
- Not tested: neither PC had a removable drive with media. mercy shows only its NVMe; girni its NVMe and the server board's empty "AMI Virtual CDROM0".

## 5. What works where

| | mercy | girni |
|---|---|---|
| Bluetooth: all of it | yes (on, nothing paired) | **no adapter** (no `/sys/class/bluetooth`; `bluetoothd` skipped) |
| Volume, mute, balance, per program | yes | yes, on the dummy output only |
| Outputs, inputs, ports, profiles | 2 outputs, 2 inputs, 4 cards | dummy output, no input, card only `off` |
| Hear the PC in the app | yes | yes: what programs play into the dummy |
| Audible test tone | yes (pipeline proven, not played) | no speaker |
| Players (MPRIS) | yes, none running now | yes, none running now |
| Printers | 5 queues | 1 queue |
| Camera picture | yes, through face-guard (endpoint read, not called) | none |
| Drive actions | yes (no stick present) | yes (only the BMC virtual CD) |

## 6. Traps

1. Capture fallback to the microphone on mercy (4.3).
2. No session variables in the service (section 3).
3. udisks asks for a password from the service (4.7). polkit does not count the service as an active session, so network and power actions may differ there too.
4. `/usr/sbin` is not in the service PATH on either PC: `cupsdisable`, `cupsenable`, `rfkill`, `lpinfo` need full paths.
5. `bluetoothctl` on girni never returns (rc 124 under `timeout`).
6. `opusenc` defaults differ (mercy constrained VBR, girni CBR): set them.
7. `dbus-fast` 5.1 and later need Python 3.11; girni has 3.10. Pin `dbus-fast==5.0.26`.
8. `pw-dump` `channelVolumes` are linear (0.044 = 35 % on the slider). `pulsectl` values already match the slider.
9. Changing the default input on mercy overrides the pinned microphone (WirePlumber remembers the new one). Ask first and offer "back to the pinned mic". The pinned source is default today; its active port is the rear jack (the memory note says front).
10. WirePlumber runs Bluetooth audio only while the seat is active (`monitor.bluez.seat-monitoring`, read): no headset connect at the login screen.
11. Turning Bluetooth off can cut a Bluetooth keyboard or mouse: use the 60 s way back when such a device is connected.

## 7. What cannot be done

- Bluetooth on girni without buying a USB adapter.
- Hearing girni's speakers, or a tone there: it has no sound output. No camera or microphone either.
- Sound that starts by itself in the app: the phone requires a tap.
- MPRIS shows only running players; browsers appear only while a page has media.
- Not verified: Telegram Desktop on Linux (WebKitGTK) may lack WebCodecs, hence the WASM fallback.

## 8. To install

- Both PCs, bot venv (`requirements.txt`; `deploy.sh` installs it): `pulsectl==24.12.0`, `dbus-fast==5.0.26`. `libpulse0` is already there; no apt package is needed for this part.
- Only if the screen part chooses WebRTC: mercy `gstreamer1.0-plugins-bad` and `gstreamer1.0-nice` (no `webrtcbin`, `nicesrc` now), girni `gstreamer1.0-nice` (no `nicesrc`).

## 9. What other parts must know

- **Architecture:** pairing, listening and live events need one long-lived process per PC. The one-shot ssh call in `agent.py` cannot pair. Recommend a user service for it.
- **Screen and input:** face-guard reported state `locked` tonight; while locked it grabs every physical keyboard and mouse (`EVIOCGRAB`, `/opt/face-guard/inputlock.py`). How that meets injected input must be tested.
- **Network, power, services:** a system service is not a desktop session for polkit; check `pkcheck` from where the action will run.
- **Security:** listening, the camera picture and pairing belong behind the PIN, with a line in the audit log and a notice in the chat. Listening stops when the page closes.
- **Transport:** a binary stream of about 12 kB/s from PC to phone.

## 10. Open points (not tested)

Every switching action (power, pairing with a real device, connect, volume, profile, mount, pause, print); battery level of a real device; whether muting an output silences its monitor (PipeWire ships `monitor.channel-volumes = false`); what happens to a running capture when its output disappears; MPRIS against a live player; delay of the sound end to end.
Trial scripts (temporary): `/tmp/claude-1000/s/913393529009/scratchpad/a5/scripts/`.
