# a7: the machine itself (study, 23 December 2026)

Nothing was changed on either PC. Unmarked statements come from a command run tonight; **(read)** means source or manual only, **(not tried)** means no run.

## 1. Recommendation

- One long-lived **collector inside the PC agent**, running as the bot's user, stdlib only. It runs only while a viewer subscribes: the Mini App sends `watch {topics}` every 3 s, the PC stops 6 s after the last one.
  The one-shot `agent.py` over ssh cannot do this (deltas need state, NVML is initialised once, ssh per second is too slow). Each PC serves its own.
- A small **root helper** with a fixed list of verbs and validated arguments (never a command string) for what needs root: units, apt/snap/firmware, other users' processes and `/proc/<pid>/io`, NVMe health and BMC on girni, users, reboot on girni.
- Every action carries a **risk level decided on the PC** (`free`, `confirm`, `pin`, `refuse`) and a reason text (section 9). The bot user is in `sudo` and `docker` on both PCs (running bot: `NoNewPrivs 0`), and docker means root: the PIN covers containers too.

## 2. Live figures

| Tier | What | Exact source |
|---|---|---|
| 1 s | CPU per core, frequency, load | `/proc/stat` deltas, `/sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq`, `/proc/loadavg` |
| 1 s | memory, swap, zswap, zram, PSI | `/proc/meminfo`, `/proc/swaps`, `/sys/block/zram*/mm_stat`, `/proc/pressure/{cpu,memory,io}` (`some avg10=`) |
| 1 s | disk activity, network, uptime, battery | `/proc/diskstats` (fields 6 and 10 are 512-byte sectors, 13 is busy ms), `/proc/net/dev` without `veth*`/`br-*`, `/proc/uptime`, `/sys/class/power_supply` with `type=Battery` and `scope!=Device` (none on either) |
| 1 s | NVIDIA | NVML through `ctypes.CDLL("libnvidia-ml.so.1")`, no package: `nvmlInit_v2`, `...GetCount_v2`, `...GetHandleByIndex_v2`, `...GetName`, `...GetUtilizationRates{uint gpu,mem}`, `...GetMemoryInfo{u64 total,free,used}`, `...GetTemperature(h,0)`, `...GetPowerUsage` (mW), `...GetFanSpeed`, `...GetEncoderUtilization` |
| 1 s | AMD (mercy) | find `/sys/class/drm/card*/device/vendor == 0x1002` (numbers move): `gpu_busy_percent`, `mem_info_vram_used/_total`, hwmon `temp1_input` |
| 1 s | CPU temperature | hwmon `k10temp` `Tctl`/`Tccd*` (by `name` and `temp*_label`, never by `hwmonN`) |
| 10 s | slow sensors, disk space, GPU processes | hwmon `nvme`, `mt7921_phy0`, `spd5118`; `os.statvfs` on ext4/vfat/... only; `nvmlDeviceGetComputeRunningProcesses_v3{uint pid; u64 used; uint gi, ci}` |
| 30 s, own thread | fans, BMC temperatures, server power (girni) | root: `ipmitool sensor reading FRNT_FAN1 ... "CPU1 Temperature"` (2.05 s for 4), `ipmitool dcmi power reading` (510 W now, 301 W mean) |
| 10 min | SMART | mercy: udisks, no root (below). girni: root NVMe ioctl |

**Cost** (trial collector with the whole sample, 20 samples at 1 Hz, `python3 - 20 < collect_trial.py`):

| | wall per sample | CPU per sample | RSS | JSON | one process list |
|---|---|---|---|---|---|
| mercy | 21 ms | 2.9 ms (0.3 % of a core) | 35 MB | 2.8 KB | 539 processes, 17 ms CPU, 57 KB |
| girni | 29 ms | 28 ms (2.8 % of a core of 64) | 29 MB | 6.1 KB | 1189 processes, 57 ms CPU, 127 KB |

mercy's wall time is mostly waiting on slow sensors (nvme 3.2 ms each, wifi 1.7, DIMM 1.1), hence their 10 s tier. girni's CPU is NVML (13 ms) and `net/dev` (6.5 ms). `docker stats --no-stream` takes 2.1 s; reading all 19 containers' cgroup files 0.01 s. `ipmitool sel list last 3` took **53 s**.

**SMART.** mercy, no root: `busctl --system call org.freedesktop.UDisks2 /org/freedesktop/UDisks2/drives/<id> org.freedesktop.UDisks2.NVMe.Controller SmartGetAttributes 'a{sv}' 0`
gave `percent_used 17, avail_spare 100, media_errors 0, unsafe_shutdowns 16`. girni's udisks 2.9.4 has no NVMe interface and no `nvme`/`smartctl`. Zero-install, proven on both as root: `ioctl(/dev/nvme0, 0xC0484E41, nvme_passthru_cmd)` (72 bytes), `opcode=2, nsid=0xFFFFFFFF, data_len=512, cdw10=0x02|(127<<16)`;
log bytes: 0 warning, 1-2 kelvin, 3 spare, 5 used %, 48 written (x512000 B), 112 power cycles, 128 hours, 144 unsafe, 160 media errors. girni: 0 % used, 34 037 h, 95 TB written.

## 3. Processes

- List: walk `/proc/<pid>/{stat,cmdline,cgroup}` (name = between first `(` and last `)`; after it `[1]` ppid, `[11]+[12]` ticks (CLK_TCK 100), `[16]` nice, `[19]` start, `[21]`x4096 RSS). CPU % = tick delta / interval. Tree from ppid, kernel threads are children of pid 2.
- Sort and search on the PC, send the top 60 plus matches and the children of opened nodes; only while the screen is open, every 2 s.
- Session or service from the cgroup path: `system.slice/X.service`, `system.slice/docker-<id>.scope` (container), `user.slice/.../session-N.scope` (ssh or tty), `.../user@1000.service/app.slice/<user unit or app scope>`.
- End and force: identity = (pid, start). `fd=os.pidfd_open(pid)`, compare field 22 again, `signal.pidfd_send_signal(fd, SIGTERM)`, offer `SIGKILL` if alive after 5 s. Tried on both: wrong start refused, a TERM-ignoring child survived and died on KILL, pid 1 gave PermissionError.
- Priority: `os.setpriority`; without root nice only goes **up** (0 to 10 worked, back to 0: PermissionError; `ulimit -e` = 0). `ionice -c3 -p PID` worked. `os.sched_setaffinity` (not tried).
- A process of a unit with `Restart=`, of pm2 or of a container comes back: offer "stop the service / pm2 app / container" instead of End.
- Redact `user:pass@`, `--password x`, `TOKEN=x` in command lines before sending (0 matches tonight, but nothing prevents one).

## 4. Services, timers, cron

```
systemctl list-units --type=service --all --output=json           mercy 245 + 84 user, girni 163 + 70 user
systemctl list-unit-files --type=service --output=json            0.6 s; state enabled|disabled|static|masked|generated|alias|indirect
systemctl show U1 U2 -p Id,ActiveState,SubState,UnitFileState,MainPID,MemoryCurrent,CPUUsageNSec,NRestarts
systemctl --failed ; systemctl list-timers --all --output=json    failed on both: apport-autoreport.service
XDG_RUNTIME_DIR=/run/user/1000 systemctl --user ...              required from the bot service; without it "Failed to connect"
helper: systemctl --no-ask-password start|stop|restart|enable|disable|mask|unmask U   (not tried)
```
- Without root system units need `auth_admin_keep` (`pkcheck --action-id org.freedesktop.systemd1.manage-units`); always pass `--no-ask-password` so nothing hangs on a prompt.
- Show Stop and Start by `ActiveState`, enable and disable by `UnitFileState`; `static` units cannot be enabled. `mask` links to `/dev/null` (read), so a unit whose file is in `/etc/systemd/system` should fail to mask (inferred, not tried). girni's own units live there.
- Never send `Environment=` or `systemctl cat` unfiltered (secrets).
- Cron: `/etc/crontab`, `/etc/cron.d`, `/etc/cron.{hourly,daily,weekly,monthly}`, `crontab -l`, root `crontab -l -u NAME`; both have anacron, neither `at`. Edit: `crontab -` on stdin, keep the old text for undo (not tried). "Run now" of a timer = start its service.

## 5. Journal

- Page: `journalctl -o json --all --reverse -n 100` plus `-u U | --user-unit U | -t ID | -p err | -b [-1] | -k | -g REGEX | --since/--until`. Older page: `--reverse --after-cursor=<oldest __CURSOR shown>` (checked on both). 0.01 to 0.12 s. The bot user is in `adm`: no root.
- Live: `journalctl -f -n 0 -o json ...` as a child, killed on unsubscribe; batch every 500 ms, cap 200 lines, report "N lines skipped". **girni's ollama writes 18 700 of 19 100 lines a minute** (journal 3.9 GB, back to 20 December only).
- Without `--all` fields over 4 KB are `null`; non-printable text is a **byte array** (mercy: 2 108 of 4 000 lines, all `warp-svc`, which writes ANSI colour codes). Decode `bytes(x)` and strip ANSI.
- Unit list: `journalctl -F _SYSTEMD_UNIT` (cannot be combined with `-b`). Boots: `journalctl --list-boots -o json` works on mercy, **systemd 249 on girni ignores `-o json`** (parse the table).

## 6. Containers

- Engine API on `/var/run/docker.sock` (no root): `GET /containers/json?all=1` (44 KB, instant), `GET /containers/{id}/logs?stdout=1&stderr=1&tail=200&follow=1&timestamps=1`, `POST /containers/{id}/{start|stop|restart}?t=30` (not tried).
- Logs of a container without TTY are framed: 8-byte header `01 00 00 00 <len big-endian u32>` (seen), strip it.
- Figures: `/sys/fs/cgroup/system.slice/docker-<fullid>.scope/{cpu.stat (usage_usec), memory.current, io.stat, pids.current}`, CPU % from two reads. The API's `one-shot` stats have `precpu` = 0.
- Group by label `com.docker.compose.project`. Never send `inspect` output: `Config.Env` holds 11 entries on `cvat_db`, 36 on `cvat_server`.

## 7. Packages, firmware, restart due

- apt list: `apt-get -s -o Debug::NoLocking=1 dist-upgrade`, `Inst` lines (1.4 s, 140 MB, cache 10 min); security = origin with `-security`. mercy 150 (147 upgrades, 3 new, 0 security), girni 196 lines, `apt-check` says `125;3`. **`apt-check` crashes on mercy** (`KeyError libllvm22:i386`). List age: `/var/lib/apt/periodic/update-success-stamp`.
- apt run (not tried): in a transient unit (`systemd-run --unit=pc-apt --collect`), so that a bot restart cannot break dpkg: `DEBIAN_FRONTEND=noninteractive apt-get -y -o DPkg::Lock::Timeout=600 -o Dpkg::Options::=--force-confold -o APT::Status-Fd=3 ...`. Lines `dlstatus:n:pct:text` (seen with `apt-get download`), `pmstatus:pkg:totalpct:text`, `pmerror`, `pmconffile` (read).
- Before install or remove, simulate and show the whole list. `-s remove gnome-shell` on mercy also removes `ubuntu-desktop`, `gdm3`, `ubuntu-session`. apt 3.2 (mercy) refuses `remove python3` with exit code 100 and **no `Remv` line**: an empty list is not "nothing to remove".
- snap: mercy `snap refresh --list` showed 4 pending; `curl --unix-socket /run/snapd.socket http://localhost/v2/snaps` and `/v2/changes?select=all` (task `progress {done,total}`) need no root. girni's pending list was not read (a hook refused the command over ssh).
- flatpak: not installed on either. Firmware: `fwupdmgr get-updates --json` (no root): mercy `UEFI dbx 20230501 -> 20260707` (7 updatable devices), girni none. Progress: D-Bus `org.freedesktop.fwupd` `Percentage`, `Status`.
- Restart due: `/var/run/reboot-required` and `.pkgs`. **girni: due now** (dbus, libc6, network-manager). mercy: no.
- **girni "update all" would be harmful**: it includes the NVIDIA 550 driver stack (CUDA and NVML of running programs would fail until a reboot (read)), mariadb, postgresql 16 and 19, docker plugins, kernel 6.8.0-163, teamviewer. mercy's includes docker-ce, containerd, cloudflare-warp.

## 8. Users, sessions, lock, power, hardware

- Users: `getent passwd` (mercy: `mercy`; girni: `docketrun`, `snipeitapp`), `getent group sudo docker`; add, delete, groups, `chpasswd` on stdin are root verbs (not tried). Refuse removing the only sudo user. `last` exists on girni only.
- Sessions: `loginctl list-sessions --output=json`, `show-session N -p Type,State,Remote,Service,LockedHint` (mercy wayland, girni x11, both `gdm-autologin`).
- Locked and idle, from the service: `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus gdbus call --session -d org.gnome.ScreenSaver -o /org/gnome/ScreenSaver -m org.gnome.ScreenSaver.GetActive`; `...Mutter.IdleMonitor /org/gnome/Mutter/IdleMonitor/Core GetIdletime` (ms since last input: warn when girni's is under 5 minutes).
- Lock / unlock / log out: `loginctl lock-session|unlock-session|terminate-session <id>`. The session's owner needs no root (read: systemd v259 `logind-session-dbus.c`), and GNOME Shell handles `Unlock` (read: `screenShield.js` of mercy's `libshell-18.so`). Not run. Unlock needs the PIN.
- What is allowed: `busctl call org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager CanReboot` (and `CanPowerOff`, `CanSuspend`): mercy `yes, yes, no`, girni `challenge` (helper needed).
- Now: `systemctl reboot|poweroff|suspend` (not tried). At a time: `shutdown -r|-h HH:MM|+MIN "text"` (also warns terminals), undo `shutdown -c`, read property `ScheduledShutdown` of login1 (empty type = none). A reboot forgets it. Wake at a time: `rtcwake -m off -t EPOCH` (not tried).
- Before reboot: check `apt-daily-upgrade.service` and the dpkg lock, list `systemd-inhibit --list`, on girni `notify-send` to the desktop. girni needed 1 min 56 s for its last boot (45 s of it firmware).
- Kernel and hardware: `uname -r`, installed `linux-image-*`, `/proc/cmdline`, `hostnamectl --json=short`, `lscpu -J`, `lsblk -J`, `lspci -mm`, `lsusb`, `lshw -json` (0.16 s, partial without root), `dmidecode` (root). Boot: `systemd-analyze`, `systemd-analyze blame`.

**Wake on LAN and power-on**
- A magic-packet broadcast (UDP, `ff x6 + MAC x16` to 192.168.29.255) arrived in both directions, girni to mercy over Wi-Fi too.
- girni `eth0` `04:42:1a:1b:a6:0c`: `Wake-on: g`, so mercy can wake it if the BIOS allows (off-state wake not tried).
- girni also has a **BMC** (`/dev/ipmi0`, IPMI 2.0, ASPEED): channel 8 at `192.168.29.159` (DHCP), answering ping and HTTPS from mercy. With its login, `ipmitool -I lanplus` can power on, off and reset (read; no login tried). Its policy is `always-off` and the last event `ac-failed`: after a power cut girni stays off.
- mercy: **cannot be brought back remotely.** Its disk is LUKS2 with one passphrase slot and no TPM token, so every boot waits at the keyboard. Also: cable unplugged, `enp12s0` `Wake-on: d`, WoWLAN disabled, suspend/sleep/hibernate targets masked.

## 9. girni: what colleagues depend on (refuse or PIN with this text)

| Thing | How to recognise | If touched |
|---|---|---|
| PPL COUNT (`ppl-backend`, `-frontend`, `-uploader`), `nvr-dl`, `cpvconverter` | pm2 under `pm2-docketrun.service` | counting and uploads stop |
| **`DOCKET-Flask_App` (licence app), `DOCKET-datauploader`** | **GNOME Terminal tabs** (`vte-spawn-*.scope`) | log out, restarting gdm, closing the terminal kills them; nothing restarts them |
| CVAT (18 containers, project `cvat`, with traefik) | `cvat.service` | its Stop runs `docker compose down`; restart = down + up |
| `dva_onair_psql`, `mariadb`, `mongod`, `postgresql@16-main`, `redis-server`, `apache2` | units and container | data and sites |
| `ollama.service` (on the A5000; serves the code indexes of every machine) | unit, GPU process | colleagues' and the owner's AI jobs fail |
| `docker`, `containerd` | units | all of the above that is containerised |
| `docketeye`, `docketrun-license-management`, `playit` (tunnel) | units | their services and outside access |
| `teamviewerd`, `rustdesk`, `x2goserver`, AnyDesk, `gdm`, VS Code | units and desktop apps | colleagues lose their remote or local desktop |
| `ssh`, `NetworkManager` | units | mercy loses the way to girni |

Protected on both (`refuse`): pid 1, the agent itself, `claude-rc-bot`. PIN plus auto-revert or clear warning: NetworkManager, wpa_supplicant and `warp-svc` (mercy's only link is Wi-Fi), resolved, gdm, gnome-shell, dbus. Keep these lists in one data file per PC, matched by unit, container, pm2 name or process name.
`pm2 jlist` returns **every environment variable of every app** (63 to 73 keys each): pick `name, pm_id, status, restarts, cpu, memory, cwd` on the PC. Call pm2 only while `pm2-docketrun` is active, else the command starts its own daemon (read).

## 10. What works where

| Area | mercy | girni |
|---|---|---|
| Live CPU, memory, PSI, disks, NVML | yes (NVIDIA + AMD) | yes (3 NVIDIA) |
| Fans | GPU only (30 %); board fans after loading `nct6683` | 7 fans through BMC (root); A2 are passive |
| SMART without root / with root | yes / yes | no / yes (ioctl) |
| Suspend | no (masked) | allowed, never offer it (office server) |
| Reboot, power off | works, **does not come back** | works with root, comes back (auto-login) |
| Power on from afar | no | WoL from mercy (BIOS unknown), or BMC with login |
| systemd JSON, `--list-boots` JSON | yes, yes | yes, no |
| Lock, unlock, idle time | yes (read states; actions not run) | same |

## 11. Traps

1. Reboot or power off on mercy strands it at the disk password; say so on the button.
2. Stop of `cvat.service` removes the containers; log out on girni kills the licence app and the data uploader.
3. `pm2 jlist`, `docker inspect`, unit `Environment=` and command lines can carry secrets.
4. An apt upgrade of NVIDIA breaks NVML until reboot (read): catch `nvmlInit` errors and keep the rest of the sample.
5. `statvfs` on a dead network mount hangs: skip network file systems or use a thread with a timeout.
6. Never read the BMC log or all sensors inside a request.
7. A PID is reused; use pidfd plus start time. Buttons carry unit/container names that the PC re-checks against its own list; pass them as argv, never through a shell.
8. girni's cron runs `~/bin/empty-trash.sh` every 10 minutes over every Trash folder: "move to trash" there is not a safety net.
9. GDM logs in automatically only once per run of its daemon: after a remote log out the PC stays at the login screen and there is no desktop to control until gdm restarts or the PC boots (read: `gdm-manager.c` of today's GDM; neither PC tried).
10. mercy's LAN address is `192.168.29.12` now, not the noted `.215`: never hard-code it.

## 12. Impossible

- Bringing mercy back after reboot, power off or power cut without a person at the keyboard, unless the owner changes the disk unlock.
- Raising a priority, reading others' I/O, BMC or girni SMART without root. Surviving a transient schedule across a reboot.
- Stopping a process in uninterruptible sleep or a zombie (kill the parent). Exact fan speeds of mercy's board today.

## 13. To install or change (none done)

- Nothing for the collector. Optional: `ipmitool` on **mercy** (power girni on through the BMC).
- mercy, for board fans: `modprobe nct6683` plus `/etc/modules-load.d` (kernel 7.0's source names MSI board IDs; whether it binds on this PRO B650M-A WIFI is unknown).
- girni: nothing needed for SMART (ioctl); `nvme-cli` only if the builder prefers a tool.
- Both: the root helper (its unit or sudoers line) comes with the bot; it must not depend on the askpass script that reads `~/.claude/.env`.

## 14. For the other parts

- **Protocol**: topics `live` (1 s, ~3-6 KB), `procs` (2 s, top 60), `journal`/`logs` (stream with batch and skip count), on demand the rest; long jobs (apt, snap, firmware) return a job id and survive a lost connection.
- **Screen**: auto-login is on for both; lock state and idle time as above; girni's A2 cards already use NVENC (7 %) and its A5000 was 98 % busy at 02:00.
- **Network**: `warp-svc` runs on mercy; girni has static `eth0`, a USB network device and the BMC on the same LAN.
- **Files**: girni's trash (trap 8). **Security**: docker group = root; mercy lets any process of the user power off without a password; girni holds all the deployment keys (owner's machine notes), so shell, files or screen there reach them.
- **Found, not fixed**: girni's `hooter_relay_server.service` has restarted 440 128 times (exit 209): its log folder `/usr/docketrun/log` does not exist.

## 15. Open points (owner)

1. mercy's disk password: keep (no remote reboot), or TPM unlock (`systemd-cryptenroll --tpm2-device=auto`; with auto-login a stolen PC then opens into the desktop), or a remote-unlock setup over a cable.
2. girni's BMC login, a fixed address for it in the router, and whether its power policy should become `previous` or `always-on`.
3. Whether the app may update packages on girni at all, or only list them.

Trial scripts (session scratch, may be cleaned): `/tmp/claude-1000/s/913393529009/scratchpad/a7/`.
