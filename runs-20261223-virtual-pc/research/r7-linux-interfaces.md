# R7. Ubuntu's interfaces for the virtual PC (read and tried 23 December 2026)

"Proven" is a command on that PC, "source" is upstream code or documentation, "conclusion" is mine. No setting, service, package or
file on either PC was changed. On mercy three read-only `sudo -A` commands listed the polkit rule folder and read the disk setup. One
`POST` to snapd as the normal user was sent as a test; snapd refused it (401). girni got read-only commands over ssh, none with root.

## Recommended way

The PC side runs as a systemd **system** service with `User=<owner>` (like the bot), with `XDG_RUNTIME_DIR=/run/user/1000` and
`DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus`. It reads over D-Bus as the user. Every privileged change goes to one root
dispatcher started with `sudo -A`: one JSON request on stdin, a fixed list of operations (the pattern of `agent.py`). No polkit rules.
Libraries: `dbus-fast==5.0.26` for D-Bus, `pulsectl` for sound, `httpx` (already installed) for snapd, `/usr/bin/python3` helpers for
apt and for root's D-Bus calls (`gi`). Network changes are guarded by a NetworkManager checkpoint **and** a separate root timer.
Not a user service: polkit then gives it the desktop session's rights only while somebody is logged in (conclusion).

## The two PCs (proven with dpkg and busctl)

| Part | mercy, 26.04 | girni, 22.04 | What the builder must handle |
|---|---|---|---|
| NetworkManager | 1.54.3, netplan backend | 1.36.6 | `ipv4.dns-data` exists only on mercy; `nmcli` covers both |
| polkit | 127, JavaScript rules | 0.105, `.pkla` files | rules are not portable |
| systemd | 259.9 | 249.11 | mercy's block inhibitors stop root too |
| sudo | sudo-rs 0.2.13 | sudo 1.9.9 | `sudo -A` works with sudo-rs (from a non-terminal shell) |
| Sound | PipeWire 1.6.2 + pipewire-pulse | PulseAudio 15.99.1 | `pulsectl` covers both |
| BlueZ | 5.85 | 5.64 | girni has no adapter |
| Power profiles | ppd 0.30 (both bus names) | ppd 0.10.1 | use `net.hadess.PowerProfiles` |
| UPower / udisks2 | 1.91.1 / 2.10.91 | 0.99.17 / 2.9.4 | girni: no NVMe health, no `as-user` mount |
| apt / python3-apt | 3.2.1 / 3.1.0 | 2.4.15 / 2.4.0 | read with `python-apt`, do not parse `apt` text |
| snapd / fwupd / CUPS | 2.78 / 2.1.6 / 2.4.16 | 2.78 / 1.7.9 / 2.4.1 | `fwupdmgr --json` on both |
| Time sync | chrony | systemd-timesyncd | `timedatectl timesync-status` fails on mercy |
| Python: system / bot venv | 3.14.4 / 3.12.13 | 3.10.12 / 3.10.12 | venv cannot import system `apt`, `gi`, `cups` on mercy |

tuned has not replaced power-profiles-daemon on either. Where it does, `tuned-ppd` registers both bus names (tuned `consts.py`).

## Authorisation (proven with `pkcheck` against the running bot and against user units)

polkit finds no session for a system service, so it applies "any". A process under `user@1000.service` is judged as the user's desktop
session (polkit 127 source; seen on 0.105 too). mercy's ssh calls to girni get the same answers as the bot.

| Action | Bot (system service) | User unit, desktop logged in |
|---|---|---|
| NM Wi-Fi on/off, networking on/off | **refused, no password helps** | yes |
| NM connect, scan, own profiles; system profiles | password | yes |
| NM checkpoint, hostname, global DNS | password | password |
| logind reboot, power off, suspend, reboot to firmware | password | yes |
| Inhibitor `block` on shutdown/sleep | password (mercy), refused (girni) | yes |
| Inhibitor `delay` on sleep, `block` on idle | yes | yes |
| Power profile | **refused** | yes |
| udisks mount; time, locale, host name | password | yes |
| fwupd update | password | yes |
| systemd units, other accounts, snap changes, PackageKit install | password | password |
| Own AccountsService data | yes | yes |

Not decided by polkit:
- BlueZ: the bus policy lets every local user call `org.bluez` (`bluetooth.conf`, both PCs).
- logind lock and unlock of your own session: allowed to its user without polkit (logind source, 249 and 259).
- Sound and rfkill devices: an ACL for whoever is logged in at the screen (`getfacl` shows the owner on both).
- snapd: reading is open; writing needs root, a snap login or polkit (`daemon/access.go`).
- CUPS: administration for root and group `lpadmin` (`cupsd.conf`, read on mercy); both users are in the group.

If rules are ever wanted (not recommended): mercy `/etc/polkit-1/rules.d/49-vpc.rules` can match `subject.system_unit` and
`subject.user`; girni `/etc/polkit-1/localauthority/50-local.d/49-vpc.pkla` takes `Identity=unix-user:docketrun`, `Action=...`,
`ResultAny=yes`, which opens the action to every process of that shared login.

## NetworkManager (`org.freedesktop.NetworkManager`)

- Read as user: `Devices`, `ActiveConnections`, `WirelessEnabled`, `Connectivity`; `Device.Wireless.GetAllAccessPoints`, `LastScan`;
  `Settings.ListConnections`, `Connection.GetSettings` (no secrets).
- As root: `RequestScan({"ssids": aay})` (needed for hidden names), `AddAndActivateConnection2(settings, device, ap, {"persist":"disk"})`,
  `ActivateConnection`, `DeactivateConnection`, `Connection.Update2`, `Delete`, `GetSecrets`, `Device.Reapply`.
- Wi-Fi from the scan list: pass only `802-11-wireless-security` (`key-mgmt` `wpa-psk` or `sae`, `psk`) plus device and AP path. In D-Bus
  settings `ssid` is a byte array (`ay`). Hidden network: `802-11-wireless.hidden=true`.
- IP and DNS, same on both: `nmcli connection modify uuid U ipv4.method manual ipv4.addresses A/24 ipv4.gateway G ipv4.dns "D1 D2"`, then
  `nmcli device reapply IFACE`. Back to DHCP: `ipv4.method auto`, the other three set to `""`.
- 802.1X: `key-mgmt=wpa-eap`, `802-1x.eap`, `.identity`, `.password`, `.phase2-auth`, plus `.domain-suffix-match` and `.ca-cert` or
  `.system-ca-certs`; without these the server is not checked.
- WireGuard: `nmcli connection import type wireguard file wg0.conf`. Peers are no `nmcli` property; on D-Bus `wireguard.peers` is `aa{sv}`
  (`public-key`, `endpoint`, `allowed-ips`, `preshared-key`, `persistent-keepalive`). A new profile may connect at once (autoconnect).
- Secrets: keep them in the profile. **No secrets agent is needed** if the root dispatcher activates: NM then ignores the agents of other
  users, GNOME's included, so a wrong password fails instead of opening a box on the desktop (source; conclusion, not tried). Delete the
  new profile and report it. An agent, if one is wanted, must run under the user that activates: export
  `...NetworkManager.SecretAgent` at `/org/freedesktop/NetworkManager/SecretAgent`, call `AgentManager.Register("vpc-agent")`; it is
  preferred for activations from its own process, and the error `...SecretAgent.UserCanceled` ends the request.

## The way back after a change that can cut the link

The NM checkpoint restores connections that were active (also a changed or deleted profile) and removes new ones. It does **not**
restore `WirelessEnabled` or networking off: `nm-checkpoint.c` (1.36.6 and 1.54.3) never touches the radio or the networking switch. So,
as root, in **one** dispatcher call, in this order, and only one pending change at a time:

1. `busctl call NM /org/freedesktop/NetworkManager NM CheckpointCreate aouu 0 90 3` (NM = `org.freedesktop.NetworkManager`; all
   devices, 90 s backstop, flags destroy-old + delete-new) returns path `P`.
2. `systemd-run --unit=vpc-wayback --collect --on-active=60 --timer-property=AccuracySec=1s /bin/sh -c "<restore>"`, where restore is
   `nmcli radio wifi on; nmcli networking on; sleep 3; busctl call NM /org/freedesktop/NetworkManager NM CheckpointRollback o P;`
   `nmcli -g GENERAL.STATE device show IFACE | grep -q '(connected)' || nmcli connection up uuid PREVIOUS`
3. Apply the change.
4. On "keep" from the phone: `systemctl stop vpc-wayback.timer`, then `CheckpointDestroy o P`.

Timer accuracy defaults to one minute, so without `AccuracySec` "60 s" can be 120 s. Put no `$` in the command: systemd expands it.

## Bluetooth (`org.bluez`, mercy only)

- `/org/bluez/hci0` `Adapter1`: `Powered`, `Discoverable`, `Pairable`, `StartDiscovery`, `StopDiscovery`, `RemoveDevice`. Devices come from
  `ObjectManager.GetManagedObjects`; `Device1`: `Pair`, `Connect`, `Disconnect`, `Trusted`; `Battery1.Percentage`.
- Pairing: export `org.bluez.Agent1`, call `AgentManager1.RegisterAgent(path, "KeyboardDisplay")` on the same long-lived connection that
  calls `Pair()` (the application's own agent is then used); relay `RequestConfirmation`, `RequestPinCode`, `DisplayPasskey` to the phone.
- Stop discovery after about 60 s. Before `Powered=false`, refuse if a connected device has an `input-*` icon.

## Sound

`pulsectl.Pulse("vpc")`: `sink_list`, `source_list`, `sink_input_list`, `server_info().default_sink_name`, `default_set`,
`volume_set_all_chans`, `mute`, `card_list`, `card_profile_set`, `event_mask_set` + `event_listen`. It blocks: use a thread or
`pulsectl-asyncio` 1.3.2. pipewire-pulse is "a drop-in replacement for the PulseAudio daemon". Without `XDG_RUNTIME_DIR`, `wpctl`
(mercy) and `pactl` (girni) fail; with it both work (proven). `pactl` JSON needs 16.0 and mercy has no `pactl`. mercy's session manager is
WirePlumber 0.5.13; its `wpctl` has no JSON output (`pw-dump` has), which is one more reason to use `pulsectl` on both.

## Session, lock, power (logind and GNOME)

- Read: `ListSessions`, `ListInhibitors`, `ScheduledShutdown`; the desktop session id is property `Display` of
  `/org/freedesktop/login1/user/_1000`; session `LockedHint`, `Type`.
- As user: `UnlockSession(id)`, `LockSession(id)`. GNOME Shell 42.9 and 50.1 drop the lock screen on that signal (source): no password.
- As user: `Inhibit(what, who, why, mode)` returns a file descriptor; closing it releases.
- As root: `systemctl reboot` / `poweroff`; `SetWallMessage`, `ScheduleShutdown("reboot", microseconds_since_epoch)`,
  `CancelScheduledShutdown`; `SetRebootToFirmwareSetup(true)`. Show the inhibitors first; on mercy "anyway" is `systemctl reboot -i`.
- Screen stays awake during remote control: session bus `org.gnome.SessionManager.Inhibit("vpc", 0, "remote control", 8)` (8 = idle),
  released when the connection closes. Somebody at the desk: `org.gnome.Mutter.IdleMonitor` `GetIdletime` at
  `/org/gnome/Mutter/IdleMonitor/Core`. Readable from a clean environment on both.

## Power profiles, batteries, disks

- `net.hadess.PowerProfiles` at `/net/hadess/PowerProfiles`: `ActiveProfile` (set as root), `Profiles`, `PerformanceDegraded`.
- UPower `EnumerateDevices`: neither PC has a battery; only wireless peripherals would appear.
- `org.freedesktop.UDisks2` `ObjectManager` as user. As root: `Filesystem.Mount` / `Unmount`, `Drive.Eject` / `PowerOff`,
  `Encrypted.Unlock`. A mount by root belongs to root: on mercy pass option `as-user`; on girni run
  `systemd-run --user --pipe --wait udisksctl mount -b /dev/X`, which polkit treats as the logged-in user (conclusion, not tried).
- Health: `Drive.Ata` or `NVMe.Controller` `Smart*` properties. girni shows neither and has no `smartctl` or `nvme`.

## Updates, snaps, firmware, printing

- apt read: `/usr/bin/python3 -I` with `apt.Cache()` (0.4 s mercy, 0.7 s girni) and `/var/run/reboot-required`.
- apt change, as root, after `apt-get update`, surviving a bot restart: `systemd-run --unit=vpc-upgrade --collect`
  `--setenv=DEBIAN_FRONTEND=noninteractive apt-get -y -o DPkg::Lock::Timeout=300 -o Dpkg::Options::=--force-confold upgrade`; follow
  with `journalctl -u vpc-upgrade`.
- PackageKit is not needed: a second route to the same packages that asks a password for installs.
- snapd: `httpx.HTTPTransport(uds="/run/snapd.socket")`; `GET /v2/snaps`, `/v2/find?q=`, `/v2/changes/{id}` as user (proven for
  `system-info`); `POST /v2/snaps/{name}` `{"action":"refresh"}` as root.
- fwupd: `fwupdmgr get-devices --json`, `get-updates --json` as user; `update` as root.
- CUPS: `lpstat -t`, `lp -d`, `cancel`; `cupsenable`, `cupsdisable`, `lpadmin -d` should work for `lpadmin` members (not tried).

## Time, language, host name, accounts

- `timedate1`: `ListTimezones`, `SetTimezone`, `SetNTP` (root). girni is a server: the standing rule forbids changing its time zone.
- `locale1.SetX11Keyboard` sets the system default; the desktop uses `gsettings org.gnome.desktop.input-sources`. Both system layouts: `us`.
- `hostname1.Describe()` works on both; offer `SetPrettyHostname` only, a new static name breaks things that know the old one.
- `Accounts.ListCachedUsers`, user properties (`RealName`, `IconFile`, `AutomaticLogin`, `Locked`, `AccountType`). No password changes.

## Python

| Library (PyPI) | Latest | Verdict |
|---|---|---|
| dbus-fast | 5.2.0 (2026-10-02) needs 3.11; **5.0.26** allows 3.10 | use: asyncio, exports objects, passes fds; released and closing issues in Oct 2026 |
| pulsectl / pulsectl-asyncio | 24.12.0 (2024-12) / 1.3.2 (2026-06) | use; pulsectl is quiet since December 2024, but a thin binding |
| jeepney / sdbus | 0.9.0 (2025-02) / 0.14.3 (2026-08) | possible, no advantage |
| dbus-next / gi | 0.2.3 (2021-07) / system only | dormant / only in `/usr/bin/python3` helpers |

```python
from dbus_fast import BusType, Message, MessageType        # from the docs, not run here
from dbus_fast.aio import MessageBus
bus = await MessageBus(bus_type=BusType.SYSTEM, negotiate_unix_fd=True).connect()
r = await bus.call(Message(destination="org.freedesktop.login1", path="/org/freedesktop/login1",
    interface="org.freedesktop.login1.Manager", member="Inhibit", signature="ssss",
    body=["idle", "Virtual PC", "screen open", "block"]))
if r.message_type == MessageType.ERROR: raise RuntimeError(r.error_name)
lock = r.unix_fds[r.body[0]]   # os.close(lock) releases it
```

## What works on which PC

| Card | mercy | girni |
|---|---|---|
| Wired network | port unplugged | `eth0`, managed by NM |
| Wi-Fi | yes, **its only link** | no hardware |
| Bluetooth | adapter on, nothing paired | **no adapter** |
| Sound | yes | yes (one card) |
| Power profiles | performance, balanced, saver | balanced, saver |
| Suspend | **masked**: hide | possible; the PC is then gone |
| Restart | **stops at the disk passphrase** | should come back (no encryption, automatic login) |
| Reboot to firmware | stays in the setup screen: hide | the same |
| Updates waiting | 147 | 171, restart already required |
| Snap / printers / firmware devices | 25 / 5 / 19 | yes / 1 / not listed |
| Time zone | offer | hide |

## Traps

1. mercy's disk is LUKS2 with one key slot, no TPM token, `crypttab` keyfile `none`: every restart waits at the keyboard.
2. A checkpoint does not turn Wi-Fi back on; only the separate timer does.
3. `sudo` logs the whole command line (seen in the journal). Passwords go over stdin and D-Bus, never as arguments, also not to `busctl`
   (other users can read process arguments); the root helper calls D-Bus with `gi`.
4. Unit hardening such as `NoNewPrivileges=yes` stops `sudo` from the agent.
5. On mercy any `block` inhibitor makes even root's reboot fail without `-i`; girni ignores them for root.
6. A second checkpoint with "destroy-old" removes the first one's way back, and the timer unit name is taken: refuse, do not stack.
7. Sound tools (proven) and `gsettings` writes (known behaviour, not tried) need the two environment variables of the recommended way.
8. Changing girni's address breaks `PCS` in `.env`: mercy loses girni, and girni tries to take over again every 5 minutes (`lead.py`).
9. A link that drops for more than 35 s makes girni take over the chat until mercy is back (`lead.py`).
10. Unlocking girni's screen or restarting it affects colleagues and the running office programs.

## Impossible

- mercy cannot come back from a restart by itself as it is set up now. TPM unlock would change that (see Owner).
- A powered-off mercy cannot be switched on from the phone (Wi-Fi only). For girni, wake-on-LAN and a management board are unchecked.
- "Wi-Fi off and stay off" on mercy: it cuts the way back. Offer "off for N seconds".
- Wi-Fi and Bluetooth on girni; suspend on mercy while the targets are masked.
- A polkit grant limited to one service on girni (`.pkla` knows only users and groups).

## Must be installed (nothing was)

- Both PCs, in the agent's venv: `dbus-fast==5.0.26`, `pulsectl==24.12.0`. Optional: `pulsectl-asyncio==1.3.2`.
- Optional on girni, root: `smartmontools` or `nvme-cli`, only if disk health is wanted.
- No apt package is needed otherwise, and no polkit rule. A new service needs its unit file installed as root.

## Other parts must know

- Screen and input: unlock first (behind the PIN) and hold the GNOME inhibitor. The session bus and Mutter `RemoteDesktop` /
  `ScreenCast` names are reachable from a clean environment on both; mercy is Wayland, girni X11.
- Relay and agent: reconnect the WebSocket on every NM state change, or a dead TCP connection uses up the 60 s.
- App: show cards from what each PC reports (adapter present, masked target, `nmcli`), not from a fixed list.
- Terminal: mercy's `sudo` is sudo-rs.

## Owner

- mercy restart: keep the passphrase (warn "stays off until you type it"), or enrol the TPM (`systemd-cryptenroll`, `tpm2-device=auto`,
  dracut rebuild; TPM 2.0 present). With automatic login, whoever powers the PC on then gets the desktop.
- girni: may the app restart it or change its address at all?

## Not confirmed

- Nothing that changes state was run: checkpoint, rollback, timer, unlock, inhibitors, pairing, mounting, updates, printing admin.
- The Python snippet and `pulsectl` calls come from documentation; neither library is installed.
- Behaviour with nobody logged in at the screen (both log in automatically): expected, user units lose the rights and sound has no card.
- girni's polkit 0.105 treating user units as the desktop session is shown by `pkcheck` only; its source was not read.

## Sources (all read 23 December 2026)

- NM API https://networkmanager.dev/docs/api/latest/ (pages NetworkManager, SecretAgent, nm-dbus-types); source at tags 1.54.3 and 1.36.6:
  https://gitlab.freedesktop.org/NetworkManager/NetworkManager/-/tree/1.54.3/src/core (`nm-checkpoint*.c`, `nm-act-request.c`, `settings/nm-agent-manager.c`)
- polkit 127 https://github.com/polkit-org/polkit/blob/127/src/polkitbackend/polkitbackendsessionmonitor-systemd.c and `man polkit`;
  https://manpages.ubuntu.com/manpages/jammy/man8/pklocalauthority.8.html
- systemd https://github.com/systemd/systemd/blob/v259/man/org.freedesktop.login1.xml , `man/systemctl.xml`, `man/sd_uid_get_state.xml`,
  `src/login/logind-session-dbus.c` (v249, v259); installed `man systemd-run`, `man systemd.timer`
- https://gitlab.gnome.org/GNOME/gnome-shell/-/blob/50.1/js/ui/screenShield.js (and 42.9);
  https://gitlab.gnome.org/GNOME/gnome-session/-/blob/gnome-49/gnome-session/org.gnome.SessionManager.xml
- https://github.com/bluez/bluez/tree/5.85/doc ; https://github.com/storaged-project/udisks/blob/2.10.x-branch/data/org.freedesktop.UDisks2.xml
- https://github.com/canonical/snapd/blob/2.78/daemon/access.go ; https://github.com/redhat-performance/tuned/blob/master/tuned/consts.py
- https://docs.pipewire.org/page_man_pipewire-pulse_1.html ; https://www.freedesktop.org/wiki/Software/PulseAudio/Notes/16.0/
- https://pypi.org/project/dbus-fast/ , https://github.com/Bluetooth-Devices/dbus-fast/issues , https://github.com/mk-fg/python-pulse-control
- https://documentation.ubuntu.com/release-notes/26.04/summary-for-lts-users/
