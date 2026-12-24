# a4: Network on mercy and girni (study, 23 December 2026, about 01:35 to 01:55)

"Run" means a command that was executed, "source" means code or a manual that was read, "not tried" means it would have changed a PC.

## 1. Recommended way

- Read with `nmcli`, `ip`, `iw`, `/sys` and `ss` as the bot user, with `LC_ALL=C.UTF-8`. Do every change as root in one module
  (`sudo -A` with the askpass script, or the root helper that the security part chooses).
- Pass UUIDs and device names into commands, never SSIDs or profile names, and never build a shell string from them.
- Guard every change to the uplink: a NetworkManager checkpoint for NetworkManager changes, a root systemd timer for the rest. One
  pending change per PC. Keep profile edits unsaved until he confirms.
- The PC tells the app the deadline before it applies, then opens a new relay connection; only a confirm that arrives there counts.
- Speed test: Cloudflare `__down`/`__up` with httpx, no account, 56 MB a run.

## 2. Rights (run)

The bot is a system service with `User=` on both PCs, so polkit sees no login session. `pkcheck` on the bot's own process (0 = allowed,
1 = refused, 2 = needs a password), the same on both PCs:

```
network-control 2   checkpoint-rollback 2   settings.modify.system 2   wifi.scan 2
enable-disable-wifi 1   enable-disable-network 1   wifi.share.protected 1
```

- Listing and showing work without rights. Changing anything does not.
- From a transient system unit as mercy, `nmcli device wifi rescan` says `not authorized`, but `device wifi list --rescan yes` returns
  rc 0 without an error and whatever is cached (26 lines once, 1 line another time). Rescan as root.
- mercy's desktop shell may do most of this, so a test from a terminal proves nothing about the bot.
- Root from a cleared environment works on mercy: `env -i HOME=... SUDO_ASKPASS=... sudo -A id -u` printed `0`.
- A polkit rule instead of root is possible, but girni (polkit 0.105) needs a `.pkla` file; mercy (127) a `.rules` file (source).

## 3. The safety net

### Checkpoint (methods and signatures run with `busctl introspect` on NM 1.54.3 and 1.36.6; the calls themselves not tried)

```
N=org.freedesktop.NetworkManager; P=/org/freedesktop/NetworkManager
busctl call $N $P $N GetDeviceByIpIface s wlp13s0                     # run: o ".../Devices/3"
sudo busctl call $N $P $N CheckpointCreate aouu 1 <devpath> 60 0      # -> o ".../Checkpoint/1"; flags 2 = delete new profiles
sudo busctl call $N $P $N CheckpointDestroy o <cp>                    # keep
sudo busctl call $N $P $N CheckpointRollback o <cp>                   # undo now -> a{su}, per device 0 ok, 3 failed
sudo busctl call $N $P $N CheckpointAdjustRollbackTimeout ou <cp> 60  # seconds counted from now, 0 = never
```

From `nm-checkpoint.c` and `nm-checkpoint-manager.c` of both versions (source):

- It stores each device's state and active profile. It stores nothing about the Wi-Fi switch, rfkill or the networking switch.
- Rollback touches a connection only if its profile changed, it is no longer active or it was reapplied; the rest is not interrupted.
- It is not tied to the caller, so `busctl` may exit. A second checkpoint on a device that already has one is refused.
- Pass only the touched device, not an empty list (girni has Docker bridges). Flag 2 only when the change creates a profile.
- Flag 0x20 does not exist in 1.36.6 and gives "Invalid flags". A restart of NetworkManager or a reboot forgets the checkpoint.

### Root timer (tried on mercy with `--user` units that only wrote a file; nothing is left)

```
sudo systemd-run --unit=vpc-undo-<id> --on-active=60 --timer-property=AccuracySec=1s --collect /bin/sh -c '<fixed undo script>'
sudo systemctl stop vpc-undo-<id>.timer                                                  # keep
sudo systemctl start vpc-undo-<id>.service && sudo systemctl stop vpc-undo-<id>.timer    # undo now
```

- The default `AccuracySec` is 1 minute (manual). Trial timers still fired on time, but that is not promised.
- `start ...service` ran the action at once and left the timer armed, so stop the timer too.
- `stop` on a timer that already fired fails with "not loaded" (rc 5): report "it already went back".

### Which guard

| Change | Guard, and what undoes it |
|---|---|
| address, gateway, DNS, IPv6, MAC, switch Wi-Fi, disconnect, cable port | checkpoint on that device |
| new Wi-Fi, hotspot | checkpoint with flag 2 (also deletes the new profile) |
| Wi-Fi off, flight mode, networking off | timer: switch back to the saved state, then `nmcli connection up uuid <previous>` |
| VPN or WARP up or down | timer: the opposite command (a device checkpoint does not undo a VPN) |
| ufw, hosts file | timer: `ufw --force disable` or delete the added rule; copy the saved hosts file back |
| proxy, hostname, metered, autoconnect | none needed, a normal confirm dialog |

Against a reboot or power cut inside the window: edit with `nmcli connection modify --temporary` (both versions) or create with
`persist: memory` (both), and call `Settings.Connection.Save` on keep. NetworkManager stores the Wi-Fi and networking switches in
`NetworkManager.state` and systemd stores rfkill, so those survive a reboot: write a pending file before the change and let the service
undo unconfirmed entries when it starts. mercy's profiles are netplan files (`/etc/netplan/90-NM-<uuid>.yaml`); unsaved edits on top
of them are not tried.

## 4. What happens to the app, and how he confirms

The phone talks to the relay, so only the PC's connection breaks. For every guarded change:

1. The app sends `apply`. The PC answers `{id, seconds: 60, cuts, can_confirm}` first (remaining seconds, not a clock time).
2. After 1 s the PC arms the guard and applies, as a task (or root unit) that does not die when the socket or an ssh session closes.
3. The PC drops its relay socket and opens a new one (name lookup and TLS), retrying every 1 to 3 s while a change is pending.
4. On the new socket the app shows Keep and Undo with the seconds left. Keep destroys the guard and saves. Undo rolls back.
5. Without Keep it goes back by itself; the PC reconnects and reports "went back". Optional: if the PC returns late, extend the
   checkpoint so that he still has 30 s.

**Wi-Fi off or flight mode on mercy (no cable).** No confirm can reach the PC, so do not offer Keep. Offer "off for 1, 5 or 15
minutes", with the timer as that length. The relay notices by ping timeout, the app counts down on its own. girni takes over the chat
about 25 to 40 s after mercy goes silent (`lead.py`). When the time is up, the radio returns, NetworkManager joins the saved network
and the agent reconnects; the bot's polling may need up to 30 s more (PTB 21.11.1 backoff, source). With a cable plugged in, Keep works.

**Another Wi-Fi.** Wrong password or out of range: `nmcli` exits non-zero (4 = activation failed), so roll back at once instead of
waiting. Connected but captive portal or no internet: the relay stays out of reach, it goes back at 60 s. It works: Keep on the new
socket. On another network mercy cannot ssh to girni, so the chat's girni card is offline; the Mini App still reaches girni through the
relay.

**Address, gateway, DNS.** `reapply` keeps the link up. The old TCP connection dies when the source address changes, but survives a bad
DNS server, so the reconnect in step 3 is what proves the change.

**The chat as second way.** When mercy is back, its bot sends "Keep this change?" with buttons that carry the PC and the change id.
While mercy is cut off, no chat command reaches it, because girni cannot reach mercy.

## 5. Calls by feature (changes were not tried; all need root except the proxy)

| Feature | Read | Change |
|---|---|---|
| Wi-Fi list | `nmcli -t -f IN-USE,SSID,BSSID,FREQ,SIGNAL,RATE,SECURITY device wifi list --rescan no`; `iw dev wlp13s0 link` | `nmcli device wifi rescan`; D-Bus `RequestScan`, `GetAllAccessPoints` |
| Saved networks | `nmcli -t -f NAME,UUID,TYPE,AUTOCONNECT,ACTIVE,DEVICE,TIMESTAMP connection show` | `nmcli -w 30 connection up uuid U`; password on stdin with `passwd-file /dev/stdin`, line `802-11-wireless-security.psk:...` |
| New network | SECURITY column | `/usr/bin/python3` with `gi`: `AddAndActivateConnection2(settings, dev, "/", {"persist": "memory"})`, so the password is never in argv |
| Forget | | `nmcli connection delete uuid U` |
| Share (password, QR) | | `nmcli -s -g 802-11-wireless-security.psk connection show uuid U`, then `WIFI:T:WPA;S:..;P:..;;` (escape `\ ; , : "`), QR drawn by the app |
| Wi-Fi switch, flight mode | `nmcli -t -f WIFI-HW,WIFI general status`; `rfkill -J` | `nmcli radio wifi on\|off`; `rfkill block all`, later unblock only what was unblocked |
| Address, gateway, DNS | `nmcli -t -f GENERAL,IP4,IP6 device show IF`; `ip -j addr`, `ip -j route`; `resolvectl status` | `modify --temporary uuid U ipv4.method manual ipv4.addresses A/24 ipv4.gateway G ipv4.dns "D1 D2" ipv4.ignore-auto-dns yes ipv4.dad-timeout 3000`, then `nmcli device reapply IF` |
| Back to DHCP | | `ipv4.method auto ipv4.addresses "" ipv4.gateway "" ipv4.dns "" ipv4.ignore-auto-dns no`, reapply |
| IPv6 | same as address | `ipv6.method disabled\|auto`, reapply |
| MAC | `GENERAL.HWADDR`; `ethtool -P IF` | `802-11-wireless.cloned-mac-address permanent\|random\|stable\|XX:..` (cable `802-3-ethernet.`), `connection up` |
| Metered, autoconnect | `GENERAL.METERED` | `connection.metered yes\|no`; `connection.autoconnect yes\|no`, `connection.autoconnect-priority N` |
| Cable ports | `nmcli device status`; `/sys/class/net/IF/{carrier,speed}`; `ethtool IF` | `nmcli device connect\|disconnect IF` |
| Hotspot | `iw list` | `nmcli device wifi hotspot ifname IF con-name vpc-hotspot ssid S password P` (or D-Bus); `connection down vpc-hotspot` |
| VPN, WireGuard | `connection show`, types `vpn`, `wireguard` | `nmcli connection import type wireguard\|openvpn file F`; `connection up\|down uuid U`; mercy also `warp-cli connect\|disconnect` |
| Proxy | `gsettings get org.gnome.system.proxy mode` (then `.http`, `.https`, `.socks` host and port) | `gsettings set ...` as the user, with the two session bus variables |
| Hostname, hosts | `hostnamectl --static`; `/etc/hosts` | `hostnamectl set-hostname N` and fix the `127.0.1.1` line; write a checked copy in `/etc`, then `mv` it over |
| Firewall | `ufw status verbose`, `ufw show added` (root) | `ufw --force enable\|disable`; `ufw allow from 192.168.29.0/24 to any port 22 proto tcp`; `ufw delete allow 8080/tcp` |
| Open ports, connections | `sudo ss -H -tulpn`; `sudo ss -H -tunp state established`; `docker ps --format '{{.Names}} {{.Ports}}'` | |
| Internet state | NM property `Connectivity` (4 full, 2 portal); `ping -c 3 -q 1.1.1.1`; `curl -s https://1.1.1.1/cdn-cgi/trace` (public IP) | |

Session calls from the bot need `XDG_RUNTIME_DIR=/run/user/1000` and `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus` (run:
without them `busctl --user` fails on a clean environment, with them it answers on both PCs).

## 6. What works on which PC

| | mercy | girni |
|---|---|---|
| Wi-Fi | yes, 7 saved networks | no Wi-Fi hardware: hide the screen |
| Flight mode | rfkill has wlan and bluetooth | rfkill has no device, no Bluetooth adapter: hide |
| Address | DHCP, today 192.168.29.12 (the notes say .215) | manual 192.168.29.133/24, gateway .1, DNS 8.8.8.8, saved keyfile |
| Cable ports | `enp12s0`, nothing plugged | `eth0` 1000 Mb/s, `eno1` empty, `enx...` (`cdc_ether`, probably the board's management link) |
| Hotspot | card supports AP, but it is the only uplink | no |
| VPN | OpenVPN and PPTP plugins, WireGuard module, WARP installed and disconnected | OpenVPN and PPTP plugins, WireGuard module |
| Proxy, ufw | none; inactive, no rules | none; inactive, added rules only for 5900 to 5903 |
| Versions | NM 1.54.3, systemd 259 | NM 1.36.6, systemd 249 |
| Per program traffic | `ss` (TCP), `bpftrace` (TCP and UDP) | `ss` (TCP), `docker stats` per container |

girni's address is used by others: LAN clients were connected to ports 22, 3000, 11434 (ollama) and 14286, and 22 TCP ports listen on
the network (ssh, apache, node, Python apps, two Docker ports, AnyDesk, ollama). Show girni's address, MAC and `eth0` read-only.

## 7. Live traffic (run on both)

- Per interface: `/sys/class/net/IF/statistics/{rx,tx}_bytes` sampled every second. Real ports are those with `IF/device`; this drops
  `lo`, `docker0`, `br-*` and 19 `veth*` on girni. Add `wg*`, `tun*` and WARP when a VPN is up. `speed` is -1 without a link and
  unreadable on Wi-Fi (use `iw dev IF link`: bitrate, signal).
- Per program without an install: `sudo ss -tinpOH state established` twice, difference of `bytes_sent` and `bytes_received` per socket,
  summed by process. TCP only, so browser traffic over QUIC is missing. mercy printed `claude up 6.9 kB/s down 8.6 kB/s sockets 30`.
- mercy, TCP and UDP (run, live JSON every second): `sudo bpftrace -f json -e 'kprobe:tcp_sendmsg,kprobe:udp_sendmsg,kprobe:udpv6_sendmsg
  {@tx[pid]=sum(arg2)} kprobe:tcp_cleanup_rbuf /(int32)arg1>0/ {@rx[pid]=sum((int32)arg1)} kretprobe:udp_recvmsg,kretprobe:udpv6_recvmsg
  /(int32)retval>0/ {@rx[pid]=sum((int32)retval)} interval:s:1 {print(@tx);print(@rx);clear(@tx);clear(@rx)}'`. Group by `pid`,
  not `comm` (that is the thread name).
- girni containers: `docker stats --no-stream --format '{{.Name}} {{.NetIO}}'` (19 containers, totals since start, take differences).

## 8. Speed test (one run on each PC, 56 MB each)

Method (the one of `rms-telegram-control/rmsctl/collectors/speedtest.py`): 4 parallel `GET https://speed.cloudflare.com/__down?bytes=10000000`,
then 4 parallel `POST https://speed.cloudflare.com/__up` of 4 MB, with httpx from the bot's venv.

```
mercy: ping median 48.5 ms | down 40 MB in 4.42 s = 72.4 Mbit/s  | up 16 MB in 2.56 s = 50.0 Mbit/s   (2.4 GHz, -44 dBm)
girni: ping median 50.6 ms | down 40 MB in 1.09 s = 293.4 Mbit/s | up 16 MB in 1.94 s = 65.9 Mbit/s
```

- Cloudflare answers Python's default urllib User-Agent with 403; set one. `/meta` answers 403. `cf-ray` ends with the edge (MAA).
- For latency use `ping -q 1.1.1.1` (19.4 ms on mercy, no root). The HTTP figure above includes server time, and its first sample
  includes the TLS setup, which inflates the jitter.
- One second is short for girni: for a fairer figure stream for a fixed time with a byte cap, and show the bytes used.
- Other ways: OVH test files work without an account but the server is far (175 ms connect); the two Hetzner addresses tried failed;
  Ookla and librespeed clients need an install. Cloudflare is the choice.

## 9. Traps

1. The bot has no NetworkManager rights, and a refused rescan looks like a quiet neighbourhood (section 2).
2. A checkpoint does not bring back the radio, rfkill, networking, VPN, ufw or hosts.
3. `systemd-run` without `AccuracySec=1s` may be up to a minute late.
4. A Keep over the old socket proves nothing after a DNS change. Reconnect first.
5. `nmcli device disconnect` also stops automatic reconnecting until a manual connect (manual).
6. Forgetting or editing a network that is not active is not covered by any checkpoint: ask twice.
7. With DHCP, `ipv4.dns` is only added to the DHCP servers unless `ipv4.ignore-auto-dns yes`.
8. `ufw enable` on girni would block SSH, ollama and every app (only VNC rules exist), and the reconnect check cannot see it, because
   the relay connection is outgoing. Refuse to enable without an SSH rule. Docker's published ports bypass ufw (Docker docs).
9. An imported WireGuard file has autoconnect on by default (`nm-vpn-helpers.c` sets none), so it will probably come up at once and take
   the default route: arm the undo before the import (not tried).
10. A hotspot on mercy may give clients no internet: Docker set `iptables` FORWARD to DROP (run; hotspot not tried).
11. SSIDs are written by strangers: escape them in the web app and in Telegram messages. `nmcli -t` escapes `:` as `\:` (run).
12. A change started over ssh on girni that cuts `eth0` ends the ssh session, and a child process may die with it halfway: run it as a
    root unit.

## 10. Impossible, and installs

- Turning mercy's Wi-Fi off from the phone and leaving it off cannot be confirmed or taken back remotely: only timed, or cable.
- A hotspot while mercy stays on the same Wi-Fi is not something NetworkManager does by itself; it needs a second virtual interface on
  the same channel (`iw list`: managed plus AP, 1 channel). Not tried; leave it out.
- Nothing must be installed. Optional: `nethogs` on girni (per program including UDP), `wireguard-tools` on both (only for `wg show`
  handshake figures; NetworkManager connects without it).

## 11. What the other parts must know

- **Agent and relay:** section 4 steps 1 to 5; ping the socket every 5 s; mark a PC offline within about 15 s; one pending change per PC.
- **Bot:** girni takes the chat during any mercy outage over 35 s. If girni receives a Keep for mercy it must say "tap again in a few
  seconds". After a network change restart polling to reset the backoff, without dropping pending updates.
- **Security:** network changes are root. Wi-Fi passwords sit in `/etc/netplan` (mercy) and `/etc/NetworkManager/system-connections`;
  the file browser must treat both as secrets. The share screen needs the PIN and must not be logged.
- **Screen stream:** every change here can cut the stream; do not run a speed test while streaming.
- **Bluetooth part:** girni shows no Bluetooth adapter.
- **Code layout:** reads in `net.py`, guarded changes in `netchange.py`, `speedtest.py`, each under 250 lines, actions listed in `agent.OPS`.

## 12. Open points

- Not tried because it changes a PC: every command in the Change column, the checkpoint calls, hotspot, import, time to reconnect after
  a Wi-Fi switch, unsaved edits on netplan profiles. Test them on mercy with him at the PC, first a DNS change with no Keep.
- The hooks refused a help command for `nmcli connection import` on girni; its support for WireGuard was read in the 1.36.6 source
  instead. Nothing needs to be run there for this study.
- For the owner: may the app change girni's address or MAC, disable `eth0` or enable its firewall at all (recommended: no)? Does he
  also want "Wi-Fi off until I am at the PC" on mercy, besides the timed choices (recommended: no)?
