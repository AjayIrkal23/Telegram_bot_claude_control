# Summaries of the study and the research (written by the helpers, 23 December 2026)

The full reports lie in `study/` and `research/` under the same names. What the lead decided from them stands in `03-DECISIONS.md` and wins.


## a1-screen-mercy

Run a small screen agent under /usr/bin/python3 (gi, GStreamer, libsoup) as a child of the bot, with XDG_RUNTIME_DIR set. Use Mutter's linked RemoteDesktop and ScreenCast sessions: one stream per watched monitor, pointer drawn in, pipewiresrc (no fallback, BGRx) into vapostproc and vah264enc on the AMD chip, 30 fps, CBR 4000 kbit/s at 1080p or 1500 at 720p, H.264 constrained baseline. Inject absolute positions, button codes and evdev keycodes; send typed text by clipboard and Ctrl+V. Check Face Guard first, unlock only behind the PIN, and never inject while it is locked. Nothing needs installing.

**Proved or read**

- All three mercy monitors gave 1920x1080 pictures, with no prompt, to a process with only XDG_RUNTIME_DIR added, 108 to 145 ms after session creation.
- In a private headless GNOME Shell, AMD H.264 held 30 fps at 1080p with 11.6 ms encode delay, using about 6% of a core (compositor 8%).
- At QP 28 it sent 211 KiB/s for scrolling text and 510 KiB/s in the worst case; a still screen on mercy costs about 0.05 KiB/s.
- Pointer motions of 0 or 1 pixel reset mercy's compositor idle timer to 50 ms; no clicks or keys were sent to the real desktop.
- Privately, absolute positions were pixel exact and buttons, wheel, keycodes and Unicode clipboard paste worked; keysyms outside the us layout vanished without error.
- From source: a locked GNOME screen closes every session and refuses new ones; the session's own user may unlock it without a password.
- Face Guard is locked now; its code shows an overlay on every monitor that hides the pointer, and a kernel grab that cannot hold Mutter's virtual input.
- One of my test readers, pointed at a removed stream, was linked to the webcam at 01:45:47; no frame arrived because the camera was busy.
- With no-fallback, no-reconnect and BGRx set, a removed or wrong stream only gives an error.
- Privately, a layout change killed the moved monitor's stream but not the session, and a killed compositor errored the readers within 0.05 s.

**Traps**

- Face Guard: while it is locked the viewer sees its curtain, and injected input goes under its lock, so the agent must not inject then.
- pipewiresrc without node.dont-fallback, node.dont-reconnect and format=BGRx can capture the webcam when a stream disappears.
- pipewiresrc path= is a node id and target-object= an object.serial; without video caps behind it, linking fails with 'target not found'.
- Mutter's monitor names are HDMI-2 and HDMI-3, not the kernel's HDMI-A-2 and HDMI-A-3.
- Cursor mode 2 (metadata) made gnome-shell use a full core while the stream was open (measured with the pointer hidden).
- Cap at max-framerate=31/1: 30/1 gave 23 fps, and uncapped 60 Hz content arrives at only about 40 fps.
- Deskflow: while the pointer is on the Windows laptop, Mutter's input capture takes injected input too, so typing lands there.
- In the private compositor a new session's first input was lost; prime it with a zero motion and a tap of keycode 240, then wait 100 ms.
- Releasing a key that is not down is an error; track held keys and buttons and release them when the viewer drops.
- The bot venv has no gi, and the unit's KillMode=process would leave a child agent running after a restart; it must exit when its pipe closes.

**Not possible**

- Mutter gives no picture and takes no input on the GNOME lock screen or the login screen; after a logout this agent sees nothing until someone logs in or the PC reboots.
- No call returns the pointer position, so the Mini App should draw its own pointer mark at the position it sends.
- Characters missing from the keyboard layout (é, €, Devanagari, emoji) cannot be typed as key symbols; they have to be pasted.
- A steady 60 fps from his 60 Hz monitors is not to be expected with normal memory; plan 30 fps.

**To install**

- gstreamer1.0-plugins-bad, mercy: only if NVENC inside GStreamer or WebRTC is chosen; the recommended way needs nothing.

**For the owner**

- May a phone session unlock Face Guard (and the GNOME lock) after the PIN, and lock it again when he leaves?
- Should Face Guard be changed to block software input too? Today any program in his session can act underneath its lock.


## a2-screen-girni

One sender process per watched monitor on girni, under /usr/bin/python3 as docketrun: ximagesrc of that monitor, NVENC H.264 on an idle A2 (BGRA, keyframes on request; VP8 and JPEG fallbacks), input through ctypes XTest, cursor through XFixes drawn by the app, colleague presence through XI2 raw events, clipboard through GTK. Nothing needs installing. Both PCs use one message set, taken from research r1. Block our input while someone is using the desk, and hold it behind the same unlock as a terminal. Smoothness depends on the transport part: a relayed click is estimated at 0.4 s.

**Proved or read**

- A clean `env -i` shell on girni reaches :0 and captured the 1920x1080 monitor; the root window is 2944x1080.
- NVENC on an A2, 1080p30: 29.3 fps, 0.07 cores, 40 KB/s on a still screen, 4.7 ms from frame to packet.
- x264 veryfast: 0.78 to 1.6 cores. VP8 1080p: 1.0 to 1.5 cores.
- On a private Xvfb, XTest events carry the XTEST device as source, reset idle time, and held keys stay down and auto-repeat.
- On Xvfb, reusing one spare keycode garbled typed Unicode (10 of 24 characters); a pool of spare keycodes typed it correctly.
- On Xvfb, shrinking the screen during ximagesrc killed the process; with an X error handler it survived.
- girni has XTEST 2.2, XFixes cursor reading, XI2 2.2, 19 spare keycodes and GTK; xdotool, xclip and python3-xlib are absent.
- GNOME Shell 42.9 source on girni deactivates the lock screen on logind's Unlock signal.
- TCP connect to pc.docketrun.in takes about 180 ms from both PCs.

**Traps**

- A screen size change during ximagesrc kills the whole process: set XSetErrorHandler and run the sender as its own process.
- Keys pressed by XTest stay down and repeat if the sender dies or a keyup is late: tap ordinary keys, release all on silence, disconnect and start.
- Idle time counts our own input: detect a colleague by XI2 raw events whose source is not XTEST.
- Mark only access units with NAL type 5 as keyframes (x264 also needs scenecut=0); never drop frames after the encoder.
- Never remap a spare keycode within 100 ms of its last use.
- The bot's .venv has no gi: run the sender with /usr/bin/python3 or a venv with system site packages.
- Capture per monitor, not the root window; X names (DP-3) differ from kernel names (DP-2 in the facts).
- nvh264enc takes BGRA, not BGRx; nvjpegenc accepts only NVMM memory; use-damage=true costs 0.5 cores.
- RustDesk, TeamViewer and AnyDesk already run on girni and also act on this screen.
- Block Ctrl+Alt+F1..F12, which may switch the office screen to a console (not tried).

**Not possible**

- A private remote session beside a colleague: there is one pointer, one focus and one picture.
- Smooth control through the current relay: a click would show after an estimated 0.4 s; it needs a direct path or a nearer relay.
- Seeing the screen while nobody is logged in, without root (the login screen belongs to gdm).
- Fine pixel scrolling: XTest only has wheel notches.
- Alt+Tab, Super and Ctrl+W from the viewing computer do not reach a Telegram web view; the app needs buttons (from research r1).
- Telling our injected input apart from another remote tool's XTest input while both are active.

**To install**

- girni: nothing for capture, encoding, input, cursor, clipboard or presence.
- girni, only for a later WebRTC stage: gstreamer1.0-nice and gir1.2-gst-plugins-bad-1.0 (direct low-latency connection).
- mercy, only if Telegram Desktop there should decode H.264: gstreamer1.0-plugins-bad (from research r1; VP8 works without it).

**For the owner**

- Should girni show a notice on its screen while you view or control it? I would say yes.
- Should your input be held while a colleague is using the keyboard or mouse, with a 'take over' button? I would say yes.
- Should the app offer unlocking girni's locked screen without its password, behind your PIN? I would say yes.


## a3-terminal

One tmux server per PC on its own socket, in its own systemd user scope; one session and one scope per terminal. Each viewer is a `tmux attach` in a pty, streamed to xterm.js with acknowledgements, so tmux handles repaint, resize and slow phones. Scrollback is a separate capture-pane history view. Root terminals use a root-owned tmux server if a root daemon is built, otherwise `sudo -A` in a pane; stop their scope to end them. Tested reference code and trial scripts are in `/home/mercy/.claude/runs/20261223-virtual-pc/study/a3-trials/`.

**Proved or read**

- tmux 3.6 and girni's own 3.2a package (run on mercy) repaint on attach, keep true colour, and need -u for UTF-8 with LANG=en_IN.
- A 50 MB flood never slowed the program; a stalled viewer got 31 KB and the correct last screen, and Ctrl-C still worked.
- A late or doubled reply to tmux's attach queries is typed into the shell.
- xterm.js 6.0.0 source has no XTVERSION reply, without which tmux 3.6 delayed Esc by 500 ms just after attach.
- sudo -A works on mercy (sudo-rs) from a process with no terminal and a clean environment.
- Closing a root pane left nohup and setsid processes running as root; stopping its systemd scope left none.
- A root-owned tmux server used with the same bridge code shows the root terminal's live folder and command.
- The real zsh with in_login_shell's environment was ready in 0.8 s and held no bot variable names.
- Killing the bridge with SIGKILL kept the session, and list-panes with a stored @meta option rediscovered it.
- An own pty with a 64 KB buffer lost vi's alternate-screen switch, and its shell died with its owner.

**Traps**

- Use tmux -u, its own config, `prefix None` and `unbind -a`; otherwise girni loses box characters and Ctrl-B is eaten.
- The bridge must answer tmux's terminal queries once and strip them; late or doubled replies become typed input.
- Gather output for 10 ms and use an acknowledgement window end to end; otherwise tiny messages and relay buffers stall the phone.
- xterm.js turns the mouse wheel into arrow keys in the alternate screen, which tmux always uses.
- The bot's service has no XDG_RUNTIME_DIR, so `systemd-run --user` fails unless it is set.
- girni has systemd 249: `-p OOMPolicy=continue` on a scope exists only from 253, so omit it there.
- Root shell: cd inside the root process and call /bin/bash; `sudo -i` jumps to /root and `sudo -s` starts zsh.
- `tmux -c` into a folder the user cannot enter gives no error and starts in the home folder.
- Put `exec` before the pane command, else tmux reports `sh`; a sudo pane also has no current folder.
- girni is X11 and in_login_shell sets DISPLAY only for Wayland, so GUI commands from its terminals would fail.

**Not possible**

- A terminal cannot survive a reboot or power off, only a closed app or a restart of the bot.
- Typing through the Coolify relay cannot feel local: one round trip mercy to server is about 178 ms, a key echo about 0.36 s (a9).
- A user terminal cannot be kept from becoming root while the askpass helper and docker group membership stay.
- tmux cannot show the current folder of a root terminal run through sudo in a pane; a root-owned server can.
- Two devices of different size cannot each get their own layout of the same terminal.

**To install**

- Nothing on mercy or girni for terminals: tmux, setsid, systemd-run and the Python standard library are present.
- npm @xterm/xterm 6, @xterm/addon-fit and @xterm/addon-unicode11, on mercy, for the terminal in the Mini App.

**For the owner**

- May the terminal trials run on girni (private tmux server, one sudo -A shell, transient scopes)? A permission check refused a tmux read there, so no tmux server or sudo was tried on girni; his own words are needed, e.g. "run the terminal trials on girni".
- A user terminal is as powerful as root (askpass helper, docker group): keep that and put every terminal behind the PIN (recommended), or remove the helper, which also takes sudo away from Claude.


## a4-network

Read with nmcli, ip, /sys and ss as the bot user. Make every change except the proxy as root: the bot's service has no NetworkManager rights. Guard uplink changes: a 60 s NetworkManager checkpoint for address, DNS, MAC and Wi-Fi switching; a root systemd timer (AccuracySec=1s) for radio, flight mode, VPN, ufw and hosts. Keep edits unsaved until confirmed. Tell the app the deadline, apply, reconnect to the relay, and accept Keep only on the new connection. Offer mercy's Wi-Fi off only as a timed choice. Show girni's address and eth0 read-only. Speed test: Cloudflare __down/__up with httpx, 56 MB.

**Proved or read**

- pkcheck on the bot's own process, both PCs: network-control and settings changes need a password; the Wi-Fi and networking switches are refused.
- From a transient system unit on mercy, 'wifi rescan' says not authorized, while 'list --rescan yes' exits 0 with only cached results.
- busctl introspect shows the checkpoint methods and AddAndActivateConnection2 on NM 1.54.3 and 1.36.6. WireGuard import on 1.36.6 was read in source (a hook refused the help command on girni).
- Source of both versions: a checkpoint ignores the radio switch, touches only changed connections and outlives the calling process.
- Throwaway user timers on mercy fired, ran early on demand and cancelled cleanly; stopping one after it fired fails 'not loaded'.
- One speed test per PC, 56 MB each: mercy 72 down / 50 up Mbit/s, girni 293 / 66.
- girni eth0 is static 192.168.29.133 and LAN clients use ports 22, 3000, 11434 and 14286. mercy is on DHCP: .12 today, the notes say .215.
- ufw is inactive on both; girni's stored rules allow only 5900-5903. girni has no Wi-Fi hardware and shows no Bluetooth adapter.
- Per-program traffic needs no install: ss sampled twice (TCP only), and bpftrace on mercy (TCP and UDP, by pid).
- Session-bus calls from a clean environment fail without DBUS_SESSION_BUS_ADDRESS and XDG_RUNTIME_DIR, and work with them on both PCs.

**Traps**

- A test from a terminal misleads: mercy's desktop shell has NetworkManager rights that the bot service lacks, and a refused rescan looks like an empty neighbourhood.
- A checkpoint does not restore radio, rfkill, networking-off, VPN, ufw or hosts; use a root timer. Pass it only the touched device; flag 0x20 is invalid on girni.
- systemd timers default to AccuracySec=1min. Starting the undo service early leaves the timer armed, so stop the timer too.
- After a DNS change the old relay socket survives: open a new connection before offering Keep.
- A reboot inside the window keeps saved changes, and radio state persists: apply unsaved, save on Keep, and undo pending changes at service start.
- Enabling ufw on girni would block SSH, ollama and every app, and the reconnect check cannot see it. Docker-published ports bypass ufw.
- An imported WireGuard profile will probably activate at once (autoconnect default): arm the undo before importing (not tried).
- SSIDs are strangers' text: escape them in the app and chat, and pass only UUIDs to commands.
- girni takes over the Telegram chat about 25-40 s after mercy goes silent, so a Keep tap can land on girni; it must answer 'tap again'.
- No change command, checkpoint call, hotspot, profile import or reconnect time was tried. Test on mercy with the owner at the PC first.

**Not possible**

- Keeping mercy's Wi-Fi off (or flight mode) from the phone with a confirm: nothing reaches mercy while it is off, so only timed, unless the cable is plugged in.
- Confirming or undoing from the chat while mercy is offline: girni cannot reach mercy.
- A hotspot on mercy while it stays on the same Wi-Fi card: NetworkManager does not do this by itself (an extra virtual interface on one channel would be needed; not tried).
- Wi-Fi features on girni (no hardware) and, as things stand, Bluetooth or flight mode there (no adapter, no rfkill device).
- ufw cannot block ports that Docker publishes.

**To install**

- Nothing is required on either PC.
- Optional: nethogs on girni, for per-program traffic including UDP.
- Optional: wireguard-tools on mercy and girni, only for 'wg show' handshake status; NetworkManager connects without it.

**For the owner**

- May the app change girni's IP or MAC, switch off eth0 or enable its firewall at all? Recommended: no, show them read-only.
- Besides the timed choices, does he want 'Wi-Fi off until I am at the PC' on mercy? Recommended: no.


## a5-sound-bluetooth

Put one module on each PC inside a long-running process, run as a systemd user service (session bus, audio socket, desktop permissions). Use pulsectl for sound on both PCs; dbus-fast for Bluetooth (own pairing agent), media players and drives; CUPS by command line; the camera picture through face-guard's local snapshot URL. To hear a PC, capture an output monitor, encode Opus with GStreamer, send one packet per message, and set node.dont-fallback so the microphone is never picked up. Each area reports what the PC has: girni has no Bluetooth adapter, camera or real sound device.

**Proved or read**

- One pulsectl script worked on mercy (PipeWire) and girni (PulseAudio 15.99.1); without XDG_RUNTIME_DIR it cannot connect.
- On mercy, capturing a missing source silently records the default microphone; node.dont-fallback makes it fail, and girni fails anyway.
- A plain user process registered and removed a BlueZ pairing agent on mercy with dbus-fast 5.0.26 and 5.2.0.
- A 6 s Bluetooth discovery as a plain user worked and ended when the connection closed.
- girni has no Bluetooth adapter, no camera and only a Dummy Output sound device.
- udisks mount, eject and power-off need a password from the bot service but not from a systemd user unit, on both PCs.
- Encoding 60 s of noise to Opus took 0.33 s CPU on mercy and 0.66 s on girni.
- mercy's only camera is held by the root face-guard service, whose code (read, not called) serves /api/snapshot.jpg.
- Both bot users are in lpadmin and lpinfo ran without a password; mercy has 5 printer queues, girni 1.
- dbus-fast 5.1 and later need Python 3.11 (PyPI metadata), and girni runs 3.10.

**Traps**

- On mercy a wrong or vanished capture source records the microphone: set PULSE_PROP node.dont-fallback, require a listed .monitor name, check the stream's source.
- The bot service has no XDG_RUNTIME_DIR or DBUS_SESSION_BUS_ADDRESS, so wpctl, pactl, pulsectl and MPRIS fail.
- udisks asks the system service for a password; run udisksctl through systemd-run --user with --no-user-interaction.
- Pairing needs a live process: Pair() uses the agent of the same connection, so the one-shot ssh call in agent.py cannot pair.
- bluetoothctl never returns on girni; check /sys/class/bluetooth/hci0 first and always use a timeout.
- cupsdisable, cupsenable and rfkill are in /usr/sbin, which the service PATH lacks on both PCs.
- Pin dbus-fast==5.0.26, or girni's Python 3.10 cannot use the same version.
- opusenc defaults differ (CBR on girni, constrained VBR on mercy); pw-dump volumes are linear, not slider percent.
- Choosing another default input on mercy overrides the pinned microphone; ask first and offer the way back.
- face-guard holds the camera and, while locked, grabs every physical keyboard and mouse: the remote-input part must test this.

**Not possible**

- No Bluetooth on girni without buying a USB adapter.
- girni cannot be heard from its own speakers or play an audible test tone, because it has no sound output; it also has no camera or microphone.
- Sound cannot start by itself in the Mini App; the user has to tap a Listen button.
- Media controls only reach players that are running and support MPRIS; a browser appears only while a page has media.
- Not verified: Telegram Desktop on Linux may lack WebCodecs, so audio there needs a WebAssembly Opus decoder or the WebRTC route.

**To install**

- pulsectl==24.12.0 (Python, bot venv) on mercy and girni, for sound.
- dbus-fast==5.0.26 (Python, bot venv) on mercy and girni, for Bluetooth, players and drives.
- Only if the screen part chooses WebRTC: gstreamer1.0-plugins-bad and gstreamer1.0-nice on mercy, gstreamer1.0-nice on girni.

**For the owner**

- May the app play girni's sound to you? Colleagues work there with the same login, so you would hear whatever they play. Proposed default: off on girni until you say yes.
- Should the app also let you listen to mercy's microphone (the room)? You did not ask for it, so the proposed default is not to build it.


## a6-settings-inventory

Run the PC agent as a systemd user service, not the current system bot and not over ssh. Keep a settings registry on each PC (id, label, backend, risk, root); the Mini App sends only an id and a value. One /usr/bin/python3 gi helper reads and writes gsettings and hides keys a PC lacks. Displays use Mutter DisplayConfig on both: verify, apply temporarily, revert after 60 s unless confirmed. Require the PIN for unlock, users, sharing, updates and power. Never offer SSH off, time-zone change or suspend on girni.

**Proved or read**

- gnome-control-center --list shows 24 panels on mercy (50.3) and 33 on girni, whose Settings is 41.7, not 42.
- pkcheck refuses or challenges the bot's system service, and an ssh shell on girni, for reboot, NTP and network; a user-service process is authorised.
- PyGObject read 832 keys on mercy and 675 on girni in 3 ms; in-memory writes and range checks worked on both.
- Verify-only DisplayConfig calls changed nothing on either PC; mercy accepted scale 1.25 and girni refused it.
- An unknown gsettings schema or key aborts the Python process with exit 134 (tried on mercy).
- girni's monitor is now DP-3, not DP-2 as the facts file says, and its X screen is 2944x1080.
- GNOME Shell 50.1 and 42.9 source inhibits Mutter remote desktop while locked, and the logind Unlock signal opens the lock without a password.
- Mutter source: a persistent display change opens an on-screen dialog that reverts after 20 s; Keep Changes is the default button.
- girni has no Bluetooth adapter, and mercy's suspend.target is masked.
- Neither PC has a battery or touchpad, and the gnome-user-share schema is absent on both.

**Traps**

- Gio.Settings.new on an unknown schema, or reading a missing key, kills the helper: look both up first.
- A process outside the session needs XDG_RUNTIME_DIR and DBUS_SESSION_BUS_ADDRESS, and a system service or ssh shell lacks polkit rights (use a user service or sudo -A).
- A locked screen blocks Mutter screen capture and input; unlocking needs no password, so it must ask for the PIN.
- Display calls need the current serial; a persistent apply reverts after 20 s without Keep on screen; girni allows only scale 1 and 2.
- Monitor connector names change: store monitors by vendor, product and serial.
- girni's X screen is wider than its monitor (2944x1080): capture the monitor rectangle, not the root window.
- Accent colour, SSH (mercy also has ssh.socket), app switching and autostart each write more than one place.
- SSH off on girni cuts mercy's way to it, and a new desktop password breaks sudo -A.
- Camera and microphone privacy switches only bind portal applications.
- The time zone must never change on girni (owner rule for servers).

**Not possible**

- Adding an online account, colour calibration, enterprise login, parental controls and GNOME Software pages work only through the live screen.
- mercy cannot be woken after power off (Wi-Fi only) and cannot suspend (suspend.target is masked).
- HDR, variable refresh rate and Adjust for TV are not offered by the monitors or drivers as they are now.
- Monitor brightness cannot be set without ddcutil (no backlight device; HasBrightnessControl is false on mercy).
- Battery, charge limit, ambient light, touchpad, tablet, WWAN, Thunderbolt devices, fingerprint and privacy screen have nothing to act on.
- File sharing (gnome-user-share not installed) and USB protection (usbguard inactive) have no effect on either PC.
- Camera or microphone cannot be blocked for programs that bypass the portal, and BIOS settings are out of reach.

**To install**

- ddcutil on mercy and girni, optional: monitor brightness, contrast and input source over DDC/CI; needs group i2c or root.
- gnome-user-share on either PC, optional: only if the File Sharing switch is wanted.
- usbguard on either PC, optional: only if Forbid new USB devices should work.
- Nothing is needed for the rest of the settings table.

**For the owner**

- Whether to install ddcutil on both PCs so the phone can set monitor brightness.
- Whether the Mini App may change the desktop login password; recommended no, because it breaks the agent's stored sudo password.
- A hook refused two read-only commands on girni (hostnamectl chassis, snap refresh --time); they run only on your word, and nothing depends on them.


## a7-system

Run one long-lived, unprivileged, stdlib-only collector in each PC's agent, only while someone watches (renewed every 3 s): /proc, /sys and NVML (ctypes) each second, slow sensors every 10 s, girni's BMC every 30 s. List processes only while that screen is open, sorted and searched on the PC. Put root actions behind a small helper with fixed verbs. Decide each action's risk (free, confirm, PIN, refuse) on the PC, from a per-PC list of what colleagues depend on. Use systemctl, journalctl, the Docker socket, cgroup files, apt-get -s, snapd's socket, fwupdmgr and logind. Nothing must be installed for the figures. Actions that change something were not run.

**Proved or read**

- A trial collector sample costs 2.9 ms CPU on mercy and 28 ms on girni, and a full process list 17 ms and 57 ms.
- NVML through ctypes works on both PCs without any package, and the AMD figures come from sysfs.
- One root ioctl reads NVMe health on both PCs, and mercy also gives it without root through udisks.
- mercy's disk is LUKS2 with one passphrase slot and no TPM token, while girni's disk is not encrypted.
- Magic-packet broadcasts arrived in both directions, and girni's eth0 has Wake-on g.
- girni has a management controller (BMC) at 192.168.29.159 that answers ping and HTTPS from mercy.
- girni's licence app and data uploader run inside GNOME Terminal tabs of the desktop session.
- Stopping cvat.service runs docker compose down, and pm2 jlist carries 63 to 73 environment variables per app.
- On both PCs a pidfd with a start-time check, raise-only nice and KILL after an ignored TERM worked on my own test processes.
- Found and not fixed: girni's hooter_relay_server has restarted 440128 times because /usr/docketrun/log does not exist.

**Traps**

- Restarting or switching off mercy leaves it waiting at the disk password, unreachable.
- Stopping cvat.service removes the CVAT containers, and logging out on girni kills the licence app and data uploader for good.
- pm2 jlist, docker inspect, unit Environment= and command lines can carry secrets, so filter them on the PC.
- Updating everything on girni would replace the NVIDIA 550 stack, MariaDB, PostgreSQL and the kernel under running work.
- girni's ollama writes about 18700 journal lines a minute, so the live log must batch and drop lines.
- journalctl JSON returns byte arrays for coloured messages and null for large fields without --all; girni ignores -o json for --list-boots.
- apt on mercy refuses some removals with exit code 100 and lists nothing, and apt-check crashes there.
- BMC sensors take 2 s and its event log 53 s, so never read them inside a request.
- girni's cron empties every trash folder every 10 minutes, so move-to-trash there is no safety net.
- After a remote log out, GDM does not log in again until gdm restarts or the PC boots (read in GDM's source, not tried).

**Not possible**

- Bringing mercy back from afar after a restart, switch-off or power cut: the disk passphrase is asked at every boot, and its network cable is unplugged.
- Suspending mercy: the suspend, sleep and hibernate targets are masked.
- girni coming back by itself after a power cut: its BMC policy is always-off, so it needs the BMC login, wake-on-LAN or a person.
- Showing mercy's case and processor fan speeds today: no driver for that chip is loaded, only the graphics card fan is visible.
- Without root: raising a process priority, reading other users' disk I/O, girni's SMART health or its BMC fans.
- Ending a zombie or a process in uninterruptible sleep, and keeping a timed shutdown across a reboot.

**To install**

- Nothing is needed for the live figures, processes, services, journal, containers or package lists.
- ipmitool on mercy (optional): power girni on, off or reset through its BMC over the office network.
- The nct6683 kernel module on mercy (ships with the kernel; modprobe plus /etc/modules-load.d): board fan speeds; whether it fits this board is untested.
- nvme-cli on girni (optional): only if the builder prefers a tool to the zero-install ioctl for disk health.

**For the owner**

- mercy's disk password: keep it (no remote restart), use TPM auto-unlock (with auto-login a stolen PC then opens into the desktop), or set up remote unlock over a cable.
- girni's BMC: give the login, fix its IP address in the router, and say whether power restore should change from always-off.
- Whether the app may update packages on girni at all, or only list them.
- A hook blocked the read-only 'snap refresh --list' on girni over ssh, so it was not run; only your word can allow it.


## a8-files-apps

Files: plain Python in the bot's venv; desktop helpers under /usr/bin/python3, because the venv lacks gi; root via the same file helper under sudo -A python3 -I. Windows and clipboard: our own small GNOME extension on mercy, libwnck plus a long-lived clipboard holder on girni. Start programs with systemd-run --user --scope using the desktop session's environment, never the bot's, with output to /dev/null. Notifications: notify-send and a D-Bus monitor, off by default. Lock and unlock with loginctl, unlock behind the PIN. Chat carries 20 MB in and 50 MB out; larger files go in chunks through the Mini App.

**Proved or read**

- In a headless GNOME 50.1 session on mercy, a test extension listed, activated, minimized and closed windows, and set and read the clipboard, also while locked.
- Introspect.GetWindows answers Access denied on the real desktop sessions of both PCs.
- wl-copy and wl-paste timed out with the overview open or the screen locked, and took about 40 ms otherwise (headless mercy).
- A program started by plain systemd-run --user was killed with the unit; with --scope and the session environment it survived on mercy.
- libwnck listed 8 windows with pid and icon on girni; activate, minimize and close worked only on mercy's Xwayland.
- girni has no clipboard manager: a test selection vanished when its owner process exited.
- Apps and their icons were found without a display (75 on mercy, 82 on girni); without XDG_DATA_DIRS the snaps are missing.
- Source read, not executed: logind lets the session's own user unlock without sudo, and GNOME 42 and 50 unlock without a password.
- core.telegram.org: the bot downloads at most 20 MB and uploads at most 50 MB; 2000 MB needs a local Bot API server.
- No trial process or unit is left on mercy; a stray /tmp/null that one of my probes wrote on girni was removed.

**Traps**

- Plain systemd-run --user kills the launched program when gio exits; use --scope.
- --scope passes the caller's environment on, so every started app gets the bot token unless env= is the session's environment.
- Piping the launcher's output blocks until the app closes; use DEVNULL.
- wl-copy and wl-paste hang in the overview, which GNOME opens at login, and on the lock screen.
- GNOME 42 and 50 empty the clipboard when the screen locks.
- The notification monitor sees every Notify twice; drop the calls that carry the x-shell-sender-pid hint.
- File names that are not UTF-8 are lost in JavaScript; send them as base64 or refer to entries by index.
- GNOME thumbnail names need GLib's URI escaping, not Python's as_uri().
- gio trash refuses files on system mounts such as mercy's tmpfs /tmp; offer a confirmed permanent delete.
- python-telegram-bot's media write timeout is 20 s; bot.py has no file handler and pcs.shell carries text only.

**Not possible**

- Without our GNOME extension the phone cannot list or switch windows on mercy (Wayland), and a new extension loads only after a reboot or logout.
- Apps, windows, clipboard and notifications do not work while nobody is logged in to the desktop.
- Through the Telegram chat no file over 20 MB reaches the PC and none over 50 MB reaches the phone.
- A native large download from the Mini App cannot be end-to-end encrypted, so the relay would see the file's bytes.
- Notifications that arrived before the monitor started cannot be read back by it.

**To install**

- GNOME Shell extension (our own files, no package), mercy, for the window list, window switching and clipboard; needs one reboot or logout.
- Nothing is required on girni; fd-find and ripgrep are optional for faster file search.

**For the owner**

- May the relay on the Docketrun server see file contents during downloads over 50 MB? Without that, such downloads are not offered.
- Should desktop notifications be forwarded to Telegram at all, above all girni's, where colleagues' messages would arrive?
- May a throwaway test run on girni as a system service to confirm that snap apps start from the bot's service? A hook refused preparing it because he had not asked.


## a9-relay-coolify

Put a small Go relay (one dependency) in `relay/` of the bot repository and run it at pc.docketrun.in as a Dockerfile app in a new Coolify project, through the existing GitHub App, watch path `relay/**`. Each PC dials out with its own secret; each channel gets its own socket pair. The relay checks Telegram's initData signature without the bot token; the PC checks again, asks for a second proof and paces video by acknowledgements. Ship over the relay first, then add WebRTC (relay as fallback), because via Stockholm a click takes about 0.4 s to show.

**Proved or read**

- TCP round trip to the Docketrun server is about 180 ms from both PCs, and both keep their port through NAT.
- A Go trial relay refused wrong PC secrets, foreign origins and bad or old initData, and peaked at 14 MB.
- A slow phone left 7 to 8 MiB underway in socket buffers on loopback although relay memory stayed flat.
- Traefik offers no HTTP/2 WebSockets, and UDP 443 on the server does not answer although HTTP/3 is advertised.
- Coolify 4.7.13's create call checks that the GitHub App can read the repository (read in its controller, not executed).
- Coolify's health check needs curl or wget in the image, and it starts a docker-loaded image when the pull fails.
- pc.docketrun.in resolves to the server, no app claims it, and it answers 503 with Traefik's default certificate.
- Telegram Web frames mini apps with pointer lock and fullscreen, without local-network permission (read in its source).
- mercy lacks webrtcbin and libnice, girni lacks the libnice plugin, and WebKitGTK on mercy has WebRTC off.
- Only the report and the trial code beside it were kept; the server and girni were read, not changed.

**Traps**

- An app opened from a reply-keyboard button gets no initData, and the bot's present menu is a reply keyboard.
- Without acknowledgement pacing, video queues for tens of seconds and keepalive pings stuck behind it drop healthy sockets.
- One frame per acknowledgement gives about 3 frames a second on this path; allow about 0.5 s of frames in flight.
- initData is a 24-hour bearer value that the relay sees, so the PC needs a second proof bound to a fresh challenge.
- Python websockets stops reconnecting after HTTP 401 or 404, so the PC service needs an outer retry loop.
- A scratch, distroless or python:slim image fails Coolify's health check; use Alpine.
- Traefik's access log stores path and query, so no ticket, key or initData may go into a URL.
- A rolling redeploy runs two relays for some seconds, so the app must retry a 'PC offline' answer.
- A host port mapping would be open to the internet (6000-7000, 8000-9000) and ends rolling updates.
- GStreamer's gi exists only in /usr/bin/python3 on both PCs, not in the bot's venv.

**Not possible**

- A direct WebSocket from the app to a PC's LAN address: mixed content and local-network rules block it.
- A direct WebRTC path in Telegram Desktop on Linux: WebKitGTK has WebRTC switched off there.
- Click-to-picture under about 0.36 s through Stockholm from India; only a locally drawn pointer feels instant.
- Protecting the PCs from someone with root on the Docketrun server, or the Coolify login or token, while that server serves the app.
- Catching Ctrl+W, Ctrl+T or Alt+Tab inside Telegram Web: keyboard lock does not work in a frame.

**To install**

- python3-websockets on mercy, for the PC service's socket to the relay.
- mercy, WebRTC stage only: gstreamer1.0-plugins-bad, gstreamer1.0-nice and gir1.2-gst-plugins-bad-1.0.
- girni, WebRTC stage only: gstreamer1.0-nice and gir1.2-gst-plugins-bad-1.0.

**For the owner**

- Commit and push the bot repository so Coolify can build it (already asked); without it the image is loaded on the server by hand.
- Delay: accept about 0.4 s and add WebRTC later, or host the relay in India (RMS, another system's production host, or a new Mumbai instance).
- Cost: screen traffic beyond the AWS free allowance is about 0.08 USD an hour; accept it or set a cap.
- Accept that the Coolify login and token and push access to the repository become as powerful as sudo on both PCs.
- Only if the create call says the GitHub App cannot read the bot repository: add it at github.com/settings/installations/171392417.


## a10-security

Do not ship the app on today's code: the chat account switch and girni's plain-file GitHub token each get around any PIN. Require a device paired by a code shown on the PC. Check initData on the PC with Telegram's Ed25519 signature. Use a WebCrypto channel ending on the PC, so the relay holds no secret. A different PIN per PC (fingerprint on phones) unlocks; identity changes ask again. A root-owned service keeps the PIN, audit log, notices and root actions; the user agent never calls sudo. Take account and GitHub login out of the chat, deploy from mercy, and host the page apart from the relay.

**Proved or read**

- A Telegram-signed initData test vector verifies with the production Ed25519 key on mercy and girni; altered, stale or duplicate fields are refused.
- A holder of the bot token can forge HMAC initData that passes, and the Ed25519 check refuses that forgery.
- A WebCrypto-to-Python channel trial refused replay, a flipped bit, a reused pairing secret and a relay's own key, against both PCs' Python.
- scrypt with n=2^17 takes 256 ms on mercy and 373 ms on girni, and fails without maxmem.
- On both PCs the sudo askpass helper gives root with nothing typed, and docker works without sudo.
- With only the owner's user id, the real chat handlers reach claude account login (stubbed) with no further factor.
- girni's GitHub token is in a plain file with repo and delete_repo scopes, on the same account that has ADMIN on the bot repository.
- girni's SSH server offers password login.
- Client source shows Telegram Desktop and Web report no biometrics, and Android destroys the biometric key when a fingerprint is added.
- Semgrep (187 rules, 19 files) found one hit, a SHA-1 used only for a tmux name; no token-shaped string is in git history.

**Traps**

- HMAC initData can be forged with the bot key that girni holds: verify the signature field, excluding hash and signature, with the '<bot_id>:WebAppData' prefix.
- A reply-keyboard web_app button gives empty initData: use the menu button or an inline button.
- Anything in the button URL, fragment included, is known to Telegram and every session of the account: put no key there.
- WebCrypto ECDSA signatures are raw r||s, while Python cryptography expects DER.
- hashlib.scrypt with n=2^17 needs maxmem, and PIN checks must run one at a time (128 MiB each).
- Make new keys for every connection: an AES-GCM counter restarting under an old key breaks the encryption.
- Wi-Fi, Bluetooth and file names are hostile input: one innerHTML in the page gives away both PCs.
- Release held keys when the connection drops, and forward no keys while a PIN dialog is open.
- Ending a lost phone's Telegram session does not stop an open app or remove its device key: revoke it on the PC.
- The root service must run root-owned code in /opt/vpc, never from the repository or the bot venv.

**Not possible**

- Protecting girni from a person with its login while that login can become root (askpass helper, docker group, sudo).
- Protecting the web page from the server that delivers it: whoever controls what pc.docketrun.in serves can capture the PIN and use the device key at the next opening.
- A terminal or mouse and keyboard without root power on these PCs as they are, because either can call the askpass helper.
- Fingerprint unlock on Telegram Desktop or Telegram Web: both report biometrics unavailable, so the PIN is typed there.
- An end-to-end secret chat fallback: bot chats are not end-to-end encrypted, so the PIN can never be typed into the chat.
- Guarding the shells that the Claude app on an unlocked phone already has through Remote Control sessions running with bypassPermissions.

**To install**

- cryptography and websockets (pip) in the bot venv on mercy and girni, for the PC agent.
- qrencode (apt) on mercy and girni, to show the pairing code as a QR picture; optional.
- Two systemd units and a root-owned /opt/vpc on mercy and girni (needs sudo), for the root service and the user agent; the root service uses the apt python3-cryptography already present.
- Own copies of telegram-web-app.js and xterm.js served with the page, so the page can forbid third-party scripts.
- An authenticator app on the owner's phone, only if one-time codes are chosen for the chat fallback.

**For the owner**

- Delete the sudo askpass helper and leave the docker group (this also stops Claude sessions from running sudo by themselves), or accept that the PIN does not stop code running on the PC.
- On girni: separate logins for colleagues and SSH keys only or not, check what the playit tunnel exposes, and whether colleagues are told their screen can be watched.
- Give girni its own GitHub account or a fine-grained token without delete_repo.
- Host the Mini App page apart from the Docketrun server, or accept that whoever takes that server takes the PCs at the next opening.
- Ask for PIN or fingerprint at every opening of the app (recommended), or keep a device unlocked for 4 hours.
- Move the Claude account switch, GitHub login and Face Guard unlock out of the chat.
- Allow restart and network commands from the chat with one-time codes, or not at all.
- Keep or switch off AnyDesk, RustDesk, Deskflow and KDE Connect, which are other ways into these PCs.


## r1-mini-apps

Build one Mini App at pc.docketrun.in, opened from the menu button and inline web_app buttons, never a reply-keyboard button. Capture raw pointer and keyboard events on a full-size screen view, request full screen from a click, add an on-screen bar for Alt+Tab, Super, Ctrl+Alt+Del and Esc, and release all keys on blur. For full keyboard capture on a computer, offer "Open in browser" (top-level page or PWA with Keyboard Lock, Chrome or Edge only). Stream the screen over WebSocket with WebCodecs or JPEG, not WebRTC, which Linux Telegram Desktop lacks. The relay must allow framing by web.telegram.org. python-telegram-bot 21.11.1 needs no upgrade.

**Proved or read**

- Bot API 10.5 (22 November 2026) is the newest; the latest Mini App changes are a 10.1 initData field and the 10.2 same-origin rule (official changelog).
- Copies of the Web A and Web K iframes in headless Chrome 159 on mercy refused keyboard lock and did not allow clipboard-read, while fullscreen was allowed and pointer lock only asked for a click.
- mercy's WebKitGTK 2.52.6 with default settings has no RTCPeerConnection and no Keyboard Lock, but has WebCodecs.
- That engine decodes VP8 and AV1 through WebCodecs, not H.264 or VP9 (h264parse is missing on mercy).
- Telegram Desktop 7.5.4 on Wayland opens a Mini App in its own window, in an iframe under web.telegram.org without allow-pointer-lock (source).
- initData is empty when the app is opened from a reply-keyboard button or from inline mode (official docs).
- SecureStorage and biometrics work only on Android and iOS (event handlers of all five clients).
- For an ordinary bot, readTextFromClipboard returns text only in Web A, after a dialog (client sources).
- The initData check passed five self-test cases with a fake token, and the installed python-telegram-bot 21.11.1 has the menu button and web_app calls.
- Neither PC has Telegram Desktop; mercy has Chrome 159 and Firefox 161, girni has Firefox 161 and no Chrome.

**Traps**

- If the relay sends X-Frame-Options, or a frame-ancestors list without https://web.telegram.org, Telegram Web and Linux Wayland Desktop show a blank window.
- A reply-keyboard web_app button gives an empty initData, so the PC cannot authorise anything.
- A redirect or page on another origin loses every Mini App method (Bot API 10.2).
- With focus outside the app, typing goes into the Telegram chat box and Enter sends it, passwords included (my inference, not tested).
- Ctrl and Alt stick when focus is lost mid-press: release all on blur and visibilitychange, because Desktop never fires 'deactivated'.
- preventDefault on the Ctrl+V keydown stops the paste event, and phone keyboards send keyCode 229, so their text must come from input events.
- Before full screen the app is phone sized (384x694 to 480x688), and web clients need a user click to go full screen.
- Web client iframes block a plain <a download>: use downloadFile with Content-Disposition and Access-Control-Allow-Origin headers.
- Reported versions differ by client (web clients are handed 8.0 or 9.0) and unsupported features answer UNSUPPORTED, so check both.
- lockOrientation only keeps the current orientation; it cannot turn a phone to landscape.

**Not possible**

- Alt+Tab, Super and Ctrl+Alt+Del cannot be captured in Telegram Web or Linux or Mac Desktop (Windows Desktop unverified); on-screen buttons must send them.
- Full system-key capture in Firefox or Safari, which have no Keyboard Lock.
- Reading the controlling computer's clipboard without the user pasting (Web A's confirm dialog is the one exception).
- Pointer lock in Linux Wayland Telegram Desktop (absolute mouse positions work without it) and WebRTC in Linux Telegram Desktop.
- Fingerprint unlock on a computer: biometrics and secure storage are phone only, so a PIN is needed there.
- An attachment-menu entry for this bot: in production it is only for major advertisers.

**To install**

- Nothing for the Mini App itself.
- Only if a Linux PC is to view through Telegram Desktop: Telegram Desktop (on neither mercy nor girni), and gstreamer1.0-plugins-bad on that viewing PC for H.264 decoding (VP8 works without it).

**For the owner**

- Whether to add an 'Open in browser' or installed-app mode for full keyboard capture: it is a second way in, outside Telegram, through a one-time link.
- Which computer and client he will control from (Windows or Linux, Web or Desktop), so the keyboard and mouse can be tested there.
- Optional: whether he sets up a Main Mini App in BotFather (only he can) for t.me startapp links; the menu and inline buttons need nothing from him.


## r2-bot-features

Keep long polling and the two-card flow. Open the Mini App from a menu button set for his chat and an inline web_app button on each card, never a reply-keyboard one (no initData). Use the chat for status cards edited every 3 seconds for up to 2 minutes, command output as sendMessageDraft then sendMessage, coloured confirm buttons, an inline PIN keypad, and files (20 MB in, 50 MB out). Mouse, keyboard and live screen stay in the Mini App. Move to python-telegram-bot==22.8 (low risk) and call Bot API 10.1+ methods with do_api_request. Do not use widgets, checklists, inline mode, webhooks or a local Bot API server.

**Proved or read**

- PyPI and GitHub: newest python-telegram-bot is 22.8 (12 June 2026, Bot API 10.0, Python 3.10 or newer); Bot API 10.5 support is unreleased.
- Offline on 21.11.1: do_api_request sends sendRichMessage, createForumTopic, sendMessageDraft and setMySettings as correct JSON.
- Offline on 21.11.1: button style and disabled pass through api_kwargs.
- Offline on 21.11.1: an unknown update lands in update.api_kwargs, with effective_user and effective_chat both None.
- Installed PTB source: Application.initialize() does not call post_init, and lead.py starts the bot with initialize().
- tdlib/telegram-bot-api issue 947: the maintainer says ordinary bots cannot use HTML widgets in production (13 November, again 10 December).
- Official docs: getFile 20 MB, sendDocument 50 MB, local server uploads 2000 MB, about 1 message per second per chat.
- Telegram Web A and K source: the Mini App iframe has allow-pointer-lock and clipboard-write, but no clipboard-read.
- Official Mini Apps page: initData is empty when the app is opened from a keyboard button or inline mode.
- Grep of the bot: it uses nothing that PTB removed between 21.11.1 and 22.8 (tests were not run against 22.8).

**Traps**

- HTML widgets: the official docs say they work in private chats, but the server answers INPUT_MEDIA_WIDGET_NOT_ALLOWED.
- A Mini App opened from a reply-keyboard button has no initData, so the PC cannot tell who is calling.
- lead.py never runs PTB's post_init: put the menu button and command setup in lead.run after initialize().
- lead.py: girni starts polling 25 to 35 s after mercy's heartbeat stops, so a tap on a 60 s network 'Confirm' can land on girni and be lost; raise SILENT or confirm in the Mini App.
- Do not pass Update.ALL_TYPES to polling: it leaves out new update types such as stopped_message_generation.
- New update types have no effective_user, so allowed() cannot be used on them; read update.api_kwargs and check the chat id.
- An edit loop must pass reply_markup every time, ignore 'message is not modified' and sleep retry_after (int or timedelta).
- PTB v23 (milestone due 25 December) has breaking dataclass changes: pin python-telegram-bot==22.8.
- A local Bot API server requires logOut from the cloud server, which would break girni's standby bot and the Face Guard alerts.
- Private-chat topics broke in production on 9-10 November; if topics are used, fall back to the main chat on errors.

**Not possible**

- Mouse, keyboard or a continuous screen inside the chat itself: a chat has only buttons, text and media, so this must be the Mini App.
- A dashboard that draws itself inside a message (HTML widgets): Telegram has switched them off for ordinary bots in production.
- Interactive checklists from a normal bot: sendChecklist needs a connected business account.
- Files over 20 MB to the PC or over 50 MB from it through the chat: these are cloud Bot API limits, so larger files must go through the Mini App.
- End-to-end private screenshots or passwords in the chat: chats with a bot are stored on Telegram's servers.

**To install**

- python-telegram-bot==22.8 in the bot venv on mercy and girni, for native button colours and drafts (optional: the raw calls work on 21.11.1).

**For the owner**

- Whether screenshots, Wi-Fi passwords and command output with secrets may appear in the Telegram chat (kept on Telegram's servers and every logged-in device) or only in the Mini App.
- Whether the chat should also use threaded topics, one per PC, which changes how it looks (recommended: not now).


## r3-web-terminal

Use xterm.js 6.1.0-beta.340, not stable 6.0.0, with matching fit, unicode11, web-links and (computers only) WebGL addons as static files. Add a phone layer: tap shim, command-line field by default, our own diffed textarea for full-screen programs, key row, pinch, copy sheet. On each PC, tmux holds the shell on its own socket and each device attaches through a PTY. The client acknowledges every 16 KB; the PC pauses above 128 KB and resumes below 32 KB. For computers, advise installing pc.docketrun.in as an app in Chrome or Edge, where all browser shortcuts arrive.

**Proved or read**

- Headless Chrome 159 touch emulation: xterm 6.0.0 does not scroll by swipe, 6.1.0-beta.340 does.
- In that beta a tap gives no mousedown or click; a short tap shim restores links, mouse clicks and focus.
- A diffed hidden textarea produced correct input for composition, autocorrect, emoji, Backspace and Enter in headless Chrome.
- On mercy and girni, a shell started through setsid --ctty gets resize signals and obeys Ctrl+C while its output is unread.
- On both PCs an unread PTY stops its producer with about 4 KB queued.
- tmux 3.6 on mercy kept history across detach and stayed at 88 MB while the client read nothing for 13 s.
- Chromium source: tab windows keep Ctrl+W, T, N and Tab; installed app windows reserve no keys.
- Source: Telegram Desktop 7.5.4 denies clipboard reading and treats Ctrl+W as close.
- Source: Telegram Web A and K frames delegate clipboard-write but not clipboard-read.
- PyPI: websockets 17 needs Python 3.11; girni's venv is 3.10.

**Traps**

- Stable xterm 6.0.0 has no touch scrolling; pin the 6.1 beta, with core and addons from one generation.
- The beta swallows taps: without the shim the phone shows no keyboard and links do not open.
- xterm's own textarea on Android can drop text before Enter (issue 6259), so a different command runs.
- The xterm clipboard addon answers OSC 52 read requests, so printed output can pull the user's clipboard into the shell.
- Key-row buttons close the keyboard unless they call preventDefault on pointerdown and mousedown.
- Without disableVerticalSwipes() a downward swipe minimises the Mini App.
- The tmux server dies with the agent's service unless KillMode=process, and it keeps its starter's environment, so use an allow list without the bot token.
- tmux -c expands #(...): double every # and append /, or a folder name can run a command.
- girni's login is shared: keep root shells on a root-owned tmux server that reads no user-writable config.
- websockets 17 does not install on girni's Python 3.10; pin 16.1.1 on both PCs.

**Not possible**

- A paste button or automatic clipboard sync in Telegram Desktop or Telegram Web: scripts may not read the clipboard there, so the user pastes with Ctrl+Shift+V or a paste gesture.
- Ctrl+W, Ctrl+T, Ctrl+N and Ctrl+Tab in Telegram Web outside full screen: the browser keeps them; the installed web app receives them.
- Alt+Tab, Super and similar system keys from inside Telegram Web: Chrome's Keyboard Lock works only in a top-level page.
- Ctrl+Alt+Del and other keys that the client computer's operating system keeps (my conclusion).
- Selecting with a finger directly on the drawn terminal: a sheet with plain text replaces it.
- Dependable autocorrect, swipe typing and dictation while keys go straight into a program (my conclusion): the command-line mode is for that.
- A promise that it is smooth on a real phone or Telegram client: none was tried, only headless Chrome emulation and source reading.

**To install**

- websockets==16.1.1 (Python package): mercy and girni, in the venv that runs the terminal agent, for the outbound connection to the relay.
- Files of @xterm/xterm 6.1.0-beta.340 and its addons (copied from the npm packages, no build step): the web app, for the terminal.
- One monospace webfont with box-drawing characters: the web app, so that cells look the same on every device.

**For the owner**

- May the tmux trial run on girni (tmux 3.2a)? The permission hook refused it, and his standing note says tests of work on mercy do not run there. One short PTY trial did run on girni before that note reached this helper, and it left nothing running.


## r4-remote-screen-web

Write a small streamer per PC and one plain-JavaScript client. Send picture and input over a WebRTC DataChannel, direct when possible, otherwise through Cloudflare TURN. The Coolify relay (Stockholm) does signalling and slow fallback only. Encode H.264 without B-frames and decode with WebCodecs; fall back to VP8, then JPEG, chosen by a real test decode. Draw the pointer on the client and send a lossless still when the screen rests. Phone: trackpad mode by default, direct touch optional, own key bar. Computer: absolute mouse, pointer lock as a switch, buttons for reserved shortcuts. Full keyboard capture is sure only at pc.docketrun.in in Chrome or Edge.

**Proved or read**

- pc.docketrun.in is in AWS eu-north-1 and takes 167-187 ms to connect from mercy; Cloudflare's Chennai edge takes 18 ms.
- mercy's NAT keeps one mapped port for two STUN servers, and mercy has global IPv6.
- Chrome 159 and Firefox 161 decode all three PC encoders with no frames held when optimizeForLatency is set.
- Without that flag, or without x264 zerolatency, 1 to 5 frames are held.
- WebKitGTK 2.52.6 on mercy has no WebRTC and cannot decode H.264, but decodes VP8 with none held and 1080p JPEG in 4 ms.
- navigator.keyboard.lock() is refused inside an iframe in Chrome 159.
- girni's nvh264enc forced key frames lack SPS/PPS; h264parse config-interval=-1 adds them.
- girni's webrtcbin fails to start without libnice; mercy has no webrtcbin; both lack the GstWebRTC typelib.
- girni's H.264 header lacks bitstream_restriction, while mercy's vah264enc already declares no reordering.
- Read in source: Telegram Web A and K allow pointer lock and clipboard-write but not clipboard-read; Telegram Desktop refuses script clipboard reads.

**Traps**

- isConfigSupported is unreliable; test-decode one real frame per codec.
- B-frames or a missing optimizeForLatency add frames of delay.
- girni needs h264parse config-interval=-1, or a new or reset decoder stays black after a forced key frame.
- girni's SPS needs a bitstream_restriction rewrite so that phone decoders do not buffer.
- A still desktop sends no frames, so the browser may reclaim the decoder; rebuild it and ask for a key frame.
- Never drop an encoded delta frame; skip frames before the encoder when the client is slow.
- preventDefault on Ctrl+V kills the paste event, and modifiers stick after lost focus unless a release is sent.
- webrtcbin needs gstreamer1.0-nice and the GstWebRTC typelib, and TURN credentials must be percent-encoded in the turn:// URI.
- keyboard.lock(['Escape']) does not capture Alt+Tab on Wayland; call lock() with no argument.
- Without Telegram's disableVerticalSwipes() a downward drag closes the Mini App.

**Not possible**

- Alt+Tab, Super or Ctrl+W from the real keyboard in Telegram Web or in Telegram Desktop on Linux or macOS (Windows unverified): use on-screen buttons or pc.docketrun.in in Chrome or Edge.
- Smooth control through the Coolify relay alone: it is in Stockholm and adds about 0.35 s for a client in India (my estimate).
- A direct or TURN path in Telegram Desktop on Linux: its web engine has no WebRTC, so it gets VP8 through the relay.
- Reading the computer's clipboard by script inside Telegram: the clients block it or cannot be counted on; Ctrl+V or a paste box works.
- Pointer lock on an iPhone or in Telegram Desktop on macOS: the web view does not grant it (read in compatibility data and source, not tried).

**To install**

- mercy: gstreamer1.0-plugins-bad, gstreamer1.0-nice, gir1.2-gst-plugins-bad-1.0, for WebRTC and h264parse.
- mercy: python3-websockets (or a venv with system packages), because the screen agent runs on system python.
- girni: gstreamer1.0-nice and gir1.2-gst-plugins-bad-1.0, for WebRTC.
- Cloudflare account with one TURN key (a service, not a package): first 1,000 GB a month free, then $0.05/GB, seen 23 December 2026.
- Optional, a Linux computer that uses Telegram Desktop: gstreamer1.0-plugins-bad, for H.264 instead of VP8.

**For the owner**

- Use Cloudflare TURN as the fallback relay (needs his Cloudflare account; it sees addresses and encrypted packets, not the screen), or accept about 0.4 s lag when no direct path exists, or pay for a relay in India.
- Approve installing the GStreamer and Python packages on both PCs, including girni, which colleagues use.


## r5-gnome-remote

Talk to Mutter directly over D-Bus (RemoteDesktop plus ScreenCast) from a small /usr/bin/python3 helper running as the desktop user, with XDG_RUNTIME_DIR and DBUS_SESSION_BUS_ADDRESS set. Capture one stream per monitor through pipewiresrc, with keepalive-time and a frame-rate cap, into vah264enc (mercy) or nvh264enc (girni). Send input through the Notify calls, using stream pixels and evdev keycodes, and draw the pointer in the client. On a locked screen, ask the PIN, unlock through logind, then create the sessions. Skip the portal and gnome-remote-desktop. On girni the X11 route in study a2 is an equal alternative.

**Proved or read**

- On mercy, a temporary system service with only XDG_RUNTIME_DIR and DBUS_SESSION_BUS_ADDRESS got screen frames with no prompt.
- On girni (GNOME 42, X11) the same script got frames over ssh and encoded them to H.264 with nvh264enc.
- mercy encodes the frames with vah264enc from system memory, but DMABuf did not negotiate through pipewiresrc.
- An idle mercy monitor sent one frame in 3 s, and 91 with keepalive-time=33.
- A frame-rate cap of 10 on girni cut 195 frames in 5 s to 44.
- Installed gnome-shell on both PCs ends and blocks remote sessions on the lock and login screens (code read, screen not locked).
- logind Unlock and ScreenSaver.SetActive(false) need no password from the session's own user (source only, not run).
- Portal RemoteDesktop is version 2 on mercy and 1 on girni, whose GNOME backend has no restore-token code.
- Mutter names the monitors DP-4, HDMI-2 and HDMI-3 on mercy and DP-3 on girni.
- An idle and suspend inhibitor was taken and released from a service-like environment on mercy.

**Traps**

- Mutter's connector names differ from the kernel names, so read them from DisplayConfig.GetCurrentState.
- An idle screen sends a single frame; set keepalive-time or force a key frame when a viewer joins.
- Start and Notify calls work only from the D-Bus connection that made the session; ScreenCast.Start is refused on a linked session.
- On mercy (Wayland) a keysym outside the current layout is dropped silently while the call succeeds; use keycodes, and the clipboard for other text.
- On girni (X11) held keys stay down after a session ends and auto-repeat, so the helper must release them.
- For scrolling, 10.0 is one wheel notch, so raw browser pixel deltas scroll far too much.
- A failed format negotiation on girni hung GStreamer teardown; run each capture in a killable process.
- Lock, idle curtain, a monitor change, a gnome-shell restart or the local 'Turn off' button ends the session with Closed.
- On girni the pointer drawn into the picture updates only every 100 ms (source), so the client should draw its own.
- The bot venv on mercy cannot import gi, and girni's nvh264enc refuses BGRx without videoconvert.

**Not possible**

- Seeing or controlling the lock screen or login screen through GNOME's interfaces on either PC: GNOME closes remote access there, and before a graphical login there is nothing to connect to.
- Typing any Unicode character as a key event on mercy: Wayland Mutter only knows the current keyboard layout, so other text needs clipboard paste.
- Touch events on girni: its X11 session offers only keyboard and pointer.
- Remote cursor shapes through GStreamer's pipewiresrc: it passes only the position on mercy and nothing on girni.
- Unattended use of the portal on girni: it shows a dialog at the PC every time.
- Zero-copy DMABuf from mercy's NVIDIA compositor into the AMD encoder: it failed in the trial and the cause was not studied.
- A promise that this keeps working across GNOME releases: the interfaces are private with no compatibility guarantee.

**To install**

- Nothing for capture and input on either PC.
- gstreamer1.0-plugins-bad on mercy, only if the video part wants h264parse, webrtcbin or NVENC.
- gstreamer1.0-nice on mercy, only for WebRTC.
- gstreamer1.0-nice on girni, only for WebRTC.

**For the owner**

- On girni, should colleagues see GNOME's 'Screen is Being Shared' mark with its 'Turn off' button while you watch (Mutter route), or should watching show no GNOME mark (X11 route in study a2)?
- May the app unlock girni's screen when a colleague has locked the shared login?


## r6-similar-projects

Build a thin app and agent. No existing product fits the relay design on both Wayland mercy and X11 girni; MeshCentral is closest, but its server would control both PCs. Reuse xterm.js with tmux for terminals, Guacamole 1.6.0 keyboard, touchpad and on-screen keyboard modules (Apache-2.0), GNOME's Mutter D-Bus for input, clipboard and monitors, and NetworkManager checkpoints for network changes. On computers: absolute mouse, special-key buttons, and "Open in browser" (Chrome or Edge, fullscreen, Keyboard Lock) for full capture. On phones: touchpad mode by default. Copy resubscribe-on-reconnect, confirmations, delayed restart with message, view-only and alerts.

**Proved or read**

- Both PCs expose Mutter RemoteDesktop and ScreenCast (version 4) on the session bus (busctl introspect).
- Mutter 42.9 and 50.2 sources both define keysym, pointer and clipboard methods on the remote desktop session (read, not run).
- Guacamole 1.6.0's Event, Position, Mouse and Keyboard files load alone, and simulated touches and keys gave clicks, wheel and X11 keysyms (Node on mercy, not a browser).
- Guacamole's touchpad sends nothing for a sideways two-finger swipe (same simulation).
- Selkies documents that an already-running Wayland session cannot be captured (docs).
- Keyboard Lock needs a top-level page and script fullscreen, and Firefox and Safari lack it (MDN, spec, compatibility data).
- Telegram Web A grants Mini App frames passkey permissions and Web K does not (source of 19 and 14 December 2026).
- Cockpit changes the network under a NetworkManager checkpoint with a 7 second rollback (interfaces.js).
- girni has AnyDesk, RustDesk and TeamViewer installed, and mercy runs AnyDesk (dpkg, pgrep).
- MeshAgent gained Wayland screen capture through DRM in PR 351, merged 4 September 2026 (source).

**Traps**

- Guacamole.Keyboard bound to document swallows typing in the app's own fields; bind it to the screen view and reset() it on leaving.
- Returning false for Ctrl+V blocks the paste event, which is how the computer's clipboard reaches the app inside Telegram.
- Guacamole coordinates are CSS pixels of the element: lay it exactly over the picture and start the touchpad in the middle.
- The touchpad scrolls only vertically and has no zoom; add both and call Telegram's disableVerticalSwipes().
- Never queue restart, kill or network commands across a reconnect.
- Without terminal flow control (about 500 KB pending at most) a command such as yes freezes the phone.
- xterm.js 6 handles touch scrolling poorly (issue 5377, open); test early on a real phone.
- tmux expands #(...) in -c, so every # in a folder name must be doubled.
- Process command lines and environments carry tokens; show them only at the higher permission level.
- girni is shared: a restart dialog must list logged-in users and running programs.

**Not possible**

- Taking every key inside Telegram Web or Desktop (Alt+Tab, Super, Ctrl+W/T/N): browser and system keep some. Use buttons, or the browser door in Chrome or Edge fullscreen; a Windows computer never gives up Ctrl+Alt+Del.
- Reading the computer's clipboard inside Telegram without the user pasting.
- Showing Cockpit, Portainer, MeshCentral, Netdata or a file manager inside the Mini App as they are, because a relay that sees only ciphertext cannot serve their own web servers and logins.
- One ready remote-desktop product for both PCs' live screens: Selkies cannot capture mercy's running Wayland session.
- Powering mercy on from afar (study a7: the disk passphrase is needed at every boot).

**To install**

- @xterm/xterm 6.0.0, @xterm/addon-fit 0.11.0 and @xterm/addon-webgl 0.19.0 from npm, in the web app build only (nothing on mercy or girni), for the terminal view.
- Guacamole 1.6.0 input files (Event, Position, Mouse, Keyboard, OnScreenKeyboard) copied into the repository with their Apache headers, for mouse, touchpad and keyboard capture.

**For the owner**

- Should girni's screen show a notice while he watches or controls it, since colleagues use the same login? Recommended: yes.


## r7-linux-interfaces

Run the PC side as a systemd system service as the owner, like the bot, with XDG_RUNTIME_DIR and DBUS_SESSION_BUS_ADDRESS set. Read over D-Bus with dbus-fast==5.0.26, control sound with pulsectl, reach snapd with httpx, read apt through /usr/bin/python3 helpers. Send every privileged change to one root dispatcher started with sudo -A (JSON on stdin, fixed operations); no polkit rules. Guard network changes with a NetworkManager checkpoint plus a separate 60-second root timer that turns radios back on and rolls back.

**Proved or read**

- pkcheck on both PCs: the running bot is refused Wi-Fi on/off and needs a password for reboot; user-unit processes are allowed.
- NetworkManager 1.36.6 and 1.54.3 checkpoint source never touches the Wi-Fi radio or networking switch.
- logind source lets a session's own user unlock it; GNOME Shell 42.9 and 50.1 source unlocks on that signal.
- mercy's disk is LUKS2 with one key slot, no TPM token and no keyfile; a TPM 2.0 is present.
- girni has no Wi-Fi and no Bluetooth adapter; mercy's sleep and suspend targets are masked.
- Without XDG_RUNTIME_DIR, wpctl (mercy) and pactl (girni) fail; with it both work.
- GNOME session services, including Mutter RemoteDesktop and ScreenCast, are listed from a clean environment on both PCs.
- httpx from the bot's venv reads snapd's socket; an unprivileged write gets 401.
- python3-apt reads pending updates in under 1 s: 147 on mercy, 171 on girni, which wants a restart.
- sudo-rs on mercy logs the full command line, and sudo -A works from a non-terminal shell.

**Traps**

- Restarting mercy leaves it waiting at the disk passphrase until someone types it at the keyboard.
- A NetworkManager checkpoint does not turn Wi-Fi back on; arm a root systemd timer with AccuracySec=1s (default accuracy is one minute).
- For a system service polkit refuses Wi-Fi on/off and power profile even with a password; only root works.
- sudo logs command lines, so Wi-Fi passwords must go over stdin and D-Bus, never as arguments.
- On mercy (systemd 259) a block inhibitor stops even root's reboot without systemctl -i.
- mercy's venv (3.12) cannot import system apt, gi or cups (3.14); dbus-fast above 5.0.26 does not install on girni's Python 3.10.
- Only one pending network change at a time: a second destroy-old checkpoint removes the first one's way back.
- Changing girni's address breaks PCS in .env: mercy loses girni, and girni retries Telegram takeover every 5 minutes.
- The PC agent must reconnect its WebSocket on every network change, or a dead TCP connection uses up the 60 seconds.
- Unit hardening such as NoNewPrivileges=yes stops sudo from the agent.

**Not possible**

- Restarting mercy from the phone and having it come back: the encrypted disk asks for its passphrase at every boot, as set up now.
- Switching mercy on after a power off: its only link is Wi-Fi (girni's wake-on-LAN and management board were not checked).
- Turning mercy's Wi-Fi off and keeping it off from the phone: it is the only link, so only 'off for N seconds' works.
- Wi-Fi or Bluetooth controls on girni: it has no such hardware.
- Suspending mercy: the sleep and suspend targets are masked.
- Rebooting into firmware setup and carrying on remotely: the setup screen waits for a person (conclusion, not tried).

**To install**

- dbus-fast==5.0.26 (pip, the agent's venv) on mercy and girni: D-Bus events, Bluetooth agent, inhibitors.
- pulsectl==24.12.0 (pip, the agent's venv) on mercy and girni: sound control; pulsectl-asyncio==1.3.2 optional.
- Optional: smartmontools or nvme-cli (apt) on girni, only if disk health is wanted.

**For the owner**

- mercy restart: keep the disk passphrase (the PC stays off until you type it), or enrol TPM auto-unlock (with automatic login, anyone who powers it on gets your desktop).
- girni: may the app restart it or change its network address at all, given colleagues work on it and office programs run there?


## r8-speed-and-usage

Put the speed test in the long-lived PC agent: httpx (already in both venvs) against speed.cloudflare.com, parallel streams, 10 s per direction, every request under 100 MB, own User-Agent, delay minus Server-Timing, ping for loss. No Ookla or fast.com. Read live figures from /proc and /sys, and NVML through ctypes. Show use by program with `ss -tinHOe` grouped by cgroup (TCP, no root), containers via /proc/PID/net/dev, and bpftrace behind the PIN for TCP plus UDP. Use vnstat for day and month history, an nftables cgroup rule for per-program limits, and uPlot charts that redraw only on new data.

**Proved or read**

- Cloudflare's __down returned 200 up to 99,999,999 bytes and 403 from 100,000,000 on mercy.
- Python-urllib's default User-Agent got 403 and a custom one got 200.
- HTTP delay to Cloudflare was 46.6 ms with 27.5 ms of server time; subtracted it was 21.2 ms, against 18.0 ms ping.
- Without root, ss showed a cgroup for every TCP socket on girni, a process name for only 190 of 549, and no UDP byte counters.
- /proc/PID/net/dev of all 19 girni containers was readable as docketrun.
- bpftrace on mercy gave per-process TCP and UDP bytes, but reported 111 GB in 3 s until the int arguments were cast to int32.
- On girni, reading all processes took 13.5 ms raw against 83 ms with psutil, and NVML about 15 ms against 52 ms for nvidia-smi.
- systemd IP accounting is off on both PCs, and its man page limits it to system services.
- Ookla CLI 1.3.0's own notice allows only personal, non-commercial command line use (read in the official download).
- Both PCs use the same gateway and public IPv4, so they share one line.

**Traps**

- The official Cloudflare engine's default sizes include 100 MB and 250 MB requests, which got 403 here; keep each request under 100 MB.
- Send an own User-Agent, because Python's urllib default is refused.
- Subtract the Server-Timing milliseconds, or HTTP delay reads about 27 ms too high.
- A speed test on mercy measures its 2.4 GHz Wi-Fi link, not the internet line, so show the link beside the result.
- Never run the speed test on both PCs at once: they share one line.
- In bpftrace, cast the tcp_cleanup_rbuf length and the udp return values to int32.
- ss misses UDP/QUIC and short connections and includes loopback; show the rest of the interface total as not attributed.
- vnstat adds every veth on girni at its first start; remove them after installing.
- girni's iperf3 3.9 has no --idle-timeout, so run the one-off server under timeout.
- An nft cgroup limit silently stops matching when the program restarts, and must never target the bot, the agent or ssh.

**Not possible**

- Per-program UDP or QUIC traffic without root.
- Exact per-app totals by day without an always-on root recorder; systemd accounting covers system services only, not single desktop apps.
- History from before a recorder exists, apart from the 7 days of sysstat on mercy (girni keeps nothing).
- Measuring a line faster than mercy's 2.4 GHz Wi-Fi can carry (about 72 Mbit/s down tonight).
- Packet loss the way Cloudflare's engine measures it, without an own TURN server.
- A per-program limit on a bridge-network Docker container through a cgroup rule.
- CPU power alone on mercy without root (the AMD sensor gives the whole chip).

**To install**

- vnstat on mercy and girni: traffic history by day and month (candidates 2.13 and 2.9).
- iperf3 on mercy and girni, optional: a LAN speed test between the two PCs.
- bpftrace on girni, optional: per-process TCP and UDP traffic with root (mercy already has 0.25).
- uPlot 1.6.32 in the Mini App web build: live charts (nothing on the PCs).

**For the owner**

- Accept using Cloudflare's speed test endpoints from his PCs: no page I read grants or forbids it, and Cloudflare may close them to programs. Ookla is not a substitute (personal, non-commercial, command line only).
- Allow installing vnstat (and, if wanted, bpftrace and iperf3) on girni, the office server.


## r9-design

Build one responsive app with its own direction, "Signal Box". mercy is an iris circle M and girni a saffron square G, shown by shape, letter, name, colour and a tinted Telegram header on every screen. A start screen holds both PC cards with quick switches. Each PC has Overview, Screen, Terminal, Files and Settings tabs plus search. Keep Telegram-shaped controls, compute text colours from the theme, use Atkinson Hyperlegible type and segmented meters. Put the 60 second Keep or Go back on Telegram's bottom buttons, and hold-to-confirm with the PC named for destructive actions. Switch layouts by box width (600 and 960 px).

**Proved or read**

- Telegram Desktop 7.5.4 opens a Mini App at 384x694, resizable and with full screen; Web A and Web K also open narrow (client source).
- Telegram Desktop ignores haptics, and Web A has neither haptics nor DeviceStorage (client event handlers).
- Telegram Android turns the system back gesture into a BackButton press when the button is shown (BotWebViewContainer source).
- Desktop's default light theme gives 2.85:1 hint text and 2.67:1 white-on-button (palette source, ratios computed).
- The text uses of the two identity colours reach at least 5:1 on Telegram's default light and dark backgrounds (computed).
- The report's JavaScript passes node --check and, against a stubbed WebApp, lifts hint, link and danger colours to 4.5:1 or better.
- Atkinson Hyperlegible Next has tabular figures and no box drawing or arrows; Cascadia Mono has box drawing and braille (font files and Google Fonts metadata).
- telegram-web-app.js adds one more handler on every onClick call that gets a new function (script source).
- Keyboard Lock works only in a top-level page, so not inside Telegram Web (MDN).

**Traps**

- a10's Content-Security-Policy has default-src 'none' and no font-src, so self-hosted fonts would be blocked; add font-src 'self' (and media-src blob: if video uses media elements).
- a10 serves telegram-web-app.js from the page while r1 loads it from telegram.org; the specification must pick one and write script-src to match.
- Telegram's default text and button colours fail 4.5:1, so theme colours must not be used unchecked.
- The phone layout is what Desktop and Web show by default; the multi-pane layout appears only after resizing or a full-screen click.
- DeviceStorage fails on Web A: keep pins and order on the PC and only cache them in localStorage.
- Desktop closes the app on an Escape that reaches its panel unless the Back button is shown, so show Back on every non-root screen.
- Register MainButton, SecondaryButton and BackButton handlers once, or each re-render adds another action.
- Restart mercy never returns unattended (disk password at the keyboard) and Restart girni stops colleagues' programs; both confirm texts must say so.
- Do not route with location.hash, because Telegram passes its launch data there.
- Nothing was tried in a real Telegram client or on the owner's phone: header tint, iPhone back swipe, Desktop Escape and view transitions are unverified.

**Not possible**

- Changing Telegram's header title (there is no API) or the shape of its native buttons and popups.
- Haptics on Telegram Desktop and Web A.
- Capturing Alt+Tab or Super inside Telegram; the app needs buttons that send them.
- Forcing the phone into landscape: lockOrientation only keeps the current orientation.
- Bringing mercy back from the app after a restart or power-off, because its disk password is typed at its own keyboard.

**To install**

- @fontsource-variable/atkinson-hyperlegible-next, @fontsource-variable/atkinson-hyperlegible-mono and @fontsource/cascadia-mono 5.3.1: app build on mercy, self-hosted UI and terminal fonts.
- @tabler/icons or @tabler/icons-react 3.61.0: app build on mercy, icons.
- react 19.3.1, motion 15.0.3 and vite 8.4.5: app build on mercy, only if the specification chooses React.
- Nothing on either PC for the design.

**For the owner**

- Identity look: iris circle M for mercy and saffron square G for girni (applies if he says nothing).
- Whether girni's live screen opens view-only until he taps 'Take control' (recommended, because colleagues share the pointer).
- Whether the app offers 'Restart mercy' at all, since mercy cannot come back without him typing the disk password at it.
- Whether to give the app the login of girni's management controller (BMC) so it can power girni on.


## r10-attacks

Keep the a10/a11 design: paired device, a channel ending on the PC, PIN checked on the PC, page served from mercy. Before going live: update the server's Traefik to 3.7.23 or newer (needs the owner's word). Open the Mini App from a second launch bot whose token is on no machine. Keep approvals and dangerous actions off chat buttons. Strip control characters from pasted text. Accept at most 8 KiB before login. Move the PIN hash to a root-only file and set new, different PINs. Turn Coolify auto-deploy off. For mouse and keyboard from Telegram Web or Desktop, follow rules R4 to R6 (release stuck keys, show capture state).

**Proved or read**

- GitHub advisories show Traefik 3.7.17 (a9's reading of the server) is open to compress-middleware memory exhaustion, last fixed in 3.7.23; Coolify's source adds that middleware.
- Telegram's current telegram-web-app.js posts events to '*' and accepts parent messages without checking origin, except style messages.
- xterm.js 6.0.0 source does not remove ESC from bracketed paste; 6.1.0-beta.340 replaces it.
- The PIN hash file is owned by the user, mode 600, on both mercy and girni.
- a9's trial relay allows 1 MiB per message before authentication (main.go:243).
- Coolify 4.7.13 source and API docs default auto-deploy to on.
- Both PCs' logins are in the docker and lxd groups.
- docketrun.in is not on the public suffix list, so sibling apps count as same-site.
- No token-shaped string appears in the bot's journal on mercy or girni.
- The py_webauthn library leaves user verification off by default.

**Traps**

- frame-ancestors works only as an HTTP header; default-src and a meta tag do not cover it.
- showConfirm and showPopup answers come from whoever frames the page, so they cannot guard dangerous actions.
- HMAC initData can be forged with the bot key that girni holds; verify the Ed25519 signature.
- A holder of the bot token can relabel chat buttons, delete notices and open a look-alike Mini App that receives valid initData.
- websockets 17 needs Python 3.11, girni has 3.10; the client also compresses by default.
- Coolify deploys on every push unless auto-deploy is off, and girni's GitHub token can push.
- Coolify's proxy upgrade list offers only Traefik 3.7.20 or 3.8.0, both missing the last fix.
- Pasted newlines run at once when bracketed paste is off, and stable xterm.js lets ESC break out when it is on.
- When the frame loses focus, typing (even a password) goes into the Telegram chat box.
- The device key stored inside Telegram Web is separate from the one in the same browser opened directly, so there are two pairings.

**Not possible**

- A web page cannot be protected from the host that serves it, or from a break-in into web.telegram.org itself.
- girni cannot be protected from someone who shares its login and can become root.
- A holder of the bot token cannot be stopped from reading unprotected chat messages, rewriting the bot's messages or showing a look-alike page; only a new token ends it.
- initData already handed to a look-alike page cannot be recalled; it only expires with age.
- No test in the report has been run, because the app does not exist yet.

**To install**

- Traefik 3.7.23 or 3.8.3 image, Docketrun production server, fixes the compress memory exhaustion (only with the owner's word).
- Go 1.26.12 or newer, build machine (mercy), for net/http security fixes in the relay or front.
- python3-websockets (apt 15.0.1), mercy, so the PC service under /usr/bin/python3 can connect; girni already has 16.0.
- Pinned xterm.js without the clipboard and attach addons, bundled with the page, for the web terminal.

**For the owner**

- Create a second 'launch bot' in BotFather, used only to open the Mini App (recommended).
- Allow the Traefik proxy update on the production Docketrun server.
- Choose new PINs, longer than six digits and different for mercy and girni.
- Update or switch off Deskflow on mercy (listens on all interfaces, unpatched CVE) and RustDesk 1.4.0 on girni, which colleagues may use.
