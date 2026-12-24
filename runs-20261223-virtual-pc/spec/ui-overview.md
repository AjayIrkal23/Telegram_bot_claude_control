# Overview and System

Part of [SPEC.md](SPEC.md). Package "system". Contracts: [contracts.md](contracts.md) 10.3 (System), 10.4, 11, 12, 17, 18.
More detail and trial figures: `/home/mercy/.claude/runs/20261223-virtual-pc/study/a7-system.md`.

Files: `vpc/agent/areas/system.py` (+ `vpc/agent/system/` for the collectors), `vpc/web/src/areas/overview/`,
`vpc/web/src/areas/system/`, `vpc/tests/test_system_*.py`. The root side (`by: R`) is in the root-verbs package.

## 1. Overview tab

```
┃(M) mercy · online · unlocked 27 min                        [G]
 1 thing needs you: 147 updates ›
 [Wi-Fi  Home ›]      [Bluetooth  1 ›]          <QuickGrid where="overview"/>, two per row
 [Sound ──●── 62 % ›] [Night light]
 [Do not disturb]     [Power: balanced ›]
 [Screens off]        [Lock]
 CPU ▮▮▯▯▯▯ 12 % 41°C   │ Memory 14 of 30 GB    tiles ≤ 88 px, tap = detail page
 GPU 3 %  VRAM 0.8 GB    │ Network ↓2.1 ↑0.3 MB/s
 Disk /  61 %            │ Top: chrome 8 %, claude 3 %
 Claude · 2 running ›                                   the page Claude (ui-claude.md)
```
The quick switches come from four packages (contracts 17, `quick`), with this `order` and `home`:

| Switch | order | On Home (`home`) | Package |
|---|---|---|---|
| Wi-Fi, Bluetooth | 10, 20 | mercy (`own`) | network and devices |
| Sound (on Home only Mute) | 30 | both (`all`) | network and devices |
| Claude (value "2 running") | 5 | — | Claude |
| Night light, Do not disturb | 40, 50 | — | settings and desktop |
| Power mode | 60 | — | system |
| Screens off, Lock (on girni both ask first) | 70, 80 | girni (`shared`), both (`all`) | system |

The verdict line lists, in this order: restart due, failed units, disk above 90 %, temperature above 90 °C, updates waiting, Face Guard locked
(mercy), a job running; none: "Nothing needs you." Before the unlock (Telegram door) units and jobs are not read, so then a line without a finding
says "Unlock to see everything" instead.

Detail pages (from tiles):
- **CPU**: per-core bars, load 1/5/15, frequency, temperature, 60 s chart (uPlot, `setData` once a second, no animation), top 10 processes.
- **Memory**: used, available, swap, pressure, chart, top 10 by memory.
- **GPU**: one card per GPU (NVIDIA and, on mercy, AMD): use, VRAM, temperature, power, fan; NVIDIA also the processes on it with their memory.
- **Disks**: mounts with meters, health (SMART used %, spare, media errors), temperatures, fans; girni also board fans and server power
  (`slow.power_w`).

## 2. System pages (Settings tab, group "system")

**Processes**: search, sort CPU / memory / name, "tree" switch. Row: name, user, CPU %, memory, unit or container chip. Sheet: full command (only
unlocked, secrets masked), pid, parent, started, unit; **End** (SIGTERM), **Force end** (offered when it is still alive after 5 s), **Lower
priority**, and, when a unit restarts it, **Stop its service instead**. Own processes (`own`) use `proc.signal`, others `proc.signal_any`, those
with `protect` `danger` `proc.protected` with the held button and the reason; `refuse` shows the reason and no End.

**Services**: System / User switch, search, filter by state, failed ones first. Row: name, description, state in words plus a filled or hollow dot,
enabled. Sheet: Start, Stop, Restart, Enable, Disable, Mask (by `active` and `enabled`; `static` cannot be enabled), **Logs** (journal of that unit).
`protect` decides per operation: `danger` shows why and uses the held button (`svc.protected`), `refuse` greys the button and shows why, so
NetworkManager offers Restart, but no Stop. It covers what stops along with a unit (`protect.stop_map`, contracts 10.2). Tab **Timers**: next and last
run; Start, Stop, Enable, Disable on the timer itself (`svc.system`), and "Run now", which starts its service. Tab **pm2** (cap `pm2`, today girni):
its programs with state, restarts, CPU and memory; Start, Stop, Restart (`pm2.op`, on girni with the held button and the PIN), and "After a restart of
the PC pm2 starts what it had saved."

**Containers** (grouped by compose project): name, image, state, CPU, memory, published ports; Start, Stop, Restart, **Logs** (`container_logs`,
follow). girni's CVAT shows "its containers are removed on stop" before anything.

**Logs**: chips for priority (errors, warnings, all), unit picker, boot (this, previous), text filter, **Follow** switch. Rows: time, unit,
message; "N lines skipped" when the PC drops them; "Load earlier" pages back.

**Updates**: apt (security marked), snaps, firmware, "Restart due: dbus, libc6 …". [Check now] (`pkg.apt.refresh`), [Upgrade] (all or chosen: first
`pkg.simulate`, the same command as the change (contracts 10.3), and the sheet lists what is installed, upgraded and **removed**; with `refused` it
shows the reason and no button; an apt answer without a removal line but exit code 100 shows the message, not "nothing to remove"), **Install a
program** and **Remove a program**, both apt or snap and by name (apt: simulate, then the held button), snap refresh, firmware update, switch
**Automatic updates** (`updates.auto`, `sys.auto_updates`; on girni with the PIN). girni's upgrade sheet says: "This replaces the NVIDIA driver stack,
MariaDB, PostgreSQL and the kernel under running work." With `updates: list_only` the buttons are gone, the switch only turns off, and the page says
so. A running job shows apt's lines and survives a closed app.

**Power**: Restart (in 10 s, 1, 5, 15 or 60 minutes, with a message to logged-in users), Power off, Log out, Lock, Unlock, Screens off and
on, and the rows of the panel `power` (`<SettingRows panel="power"/>`: power mode, dim, screen blank, sleep, power button). Sleep: mercy "switched
off on this PC", girni "never offered on a server". A planned restart or power off stands here and in the change bar with **Cancel**, on every device and
also after the app was closed (a `change` of kind `count`, contracts 11). Before Log out, Restart and Power off the sheet lists what `power.impact`
answers: the logged-in users and, on girni, every running thing that colleagues depend on.

**Users**: list; add; delete (with or without files); make administrator; new password (not for the desktop user); automatic login
(`<SettingRows panel="users"/>`).

**Sessions** (in Power): who is logged in, locked or not, idle time; on girni "a colleague used the desk 3 min ago".

## 3. The PC side

Collectors run only while somebody subscribes, and `live` and `slow` are also read once for the chat (contracts 18: two samples 1 s apart). Never call a
tool for something `/proc` gives.

| Data | Source |
|---|---|
| CPU | `/proc/stat` deltas per core (used = 1 − (idle+iowait)/total), `scaling_cur_freq`, `/proc/loadavg`, hwmon `k10temp` `Tctl` (by name and label, never `hwmonN`) |
| Memory | `/proc/meminfo`, `/proc/swaps`, `/proc/pressure/memory` |
| Disk and net | `/proc/diskstats` (fields 6, 10 = 512-byte sectors), `/sys/class/net/*/statistics` for ports that have `IF/device` |
| NVIDIA | NVML by `ctypes.CDLL("libnvidia-ml.so.1")` (init once; on error keep the rest; `procs` from `nvmlDeviceGetComputeRunningProcesses_v3` and `nvmlDeviceGetGraphicsRunningProcesses_v3`, one row per pid); AMD: card with `device/vendor` 0x1002: `gpu_busy_percent`, `mem_info_vram_used/total`, hwmon |
| Slow (10 s) | `os.statvfs` on the mounts of type ext2 to ext4, xfs, btrfs, vfat, exfat, ntfs3 and fuseblk, one row per device (snaps are always 100 % full, Docker's overlays repeat the disk, a dead network mount hangs); hwmon temperatures and fans, SMART through `root.read("smart")` |
| girni board | `root.read("bmc")`, 30 s; never read the BMC log in a request |
| Processes | `/proc/<pid>/{stat,cmdline,cgroup}`; identity (pid, start); end with `os.pidfd_open` + start check + `signal.pidfd_send_signal`; mask `user:pass@`, `--password x`, `--token x`, `KEY=…`/`TOKEN=…` in commands |
| Services | `systemctl list-units --type=service --all --output=json`, `list-unit-files`, `show -p …` (never `Environment`), user units with `XDG_RUNTIME_DIR` |
| Journal | `journalctl -o json --all` (`MESSAGE` may be a byte array: decode, strip ANSI); follow with a child process killed on unsubscribe; batch 500 ms, cap 200 lines, count skipped |
| Containers | Docker Engine API over `/var/run/docker.sock`; figures from `/sys/fs/cgroup/system.slice/docker-<id>.scope/`; log frames have an 8-byte header; never `inspect` output |
| pm2 | cap `pm2`: the process of `~/.pm2/pm2.pid` lives (without it the command would start a daemon of its own); `pm2 jlist` and `pm2 start\|stop\|restart <id>` with `PATH` and `PM2_HOME` from that process's `/proc/<pid>/environ`; before an `op` the id must still have the name of the request |
| Switching a PC on | `power.wake`: six bytes `ff`, then the address of `agent.json` `wake` 16 times, as UDP to port 9 of the broadcast address of each network port that has a `device` folder (so not Docker's) |
| Updates | `apt-get -s -o Debug::NoLocking=1 dist-upgrade` (`Inst` lines; `-security` origin), automatic updates from `apt-config dump` (`APT::Periodic::Unattended-Upgrade`), snapd `GET http://localhost/v2/find?select=refresh` on `/run/snapd.socket`, `fwupdmgr get-updates --json`, `/var/run/reboot-required*`; cached 10 min |
| Sessions, users | `loginctl list-sessions --output=json`, `show-session`, `org.gnome.Mutter.IdleMonitor` `GetIdletime`, `getent passwd/group` |
| Power actions (agent) | `loginctl lock-session|unlock-session|terminate-session <seat0 session>` (`power.unlock` answers `{changed: true}` only when `LockedHint` was yes); `DisplayConfig` `PowerSaveMode` 0/3; `net.hadess.PowerProfiles` `ActiveProfile` |

Traps: girni's `ollama` writes about 18 000 journal lines a minute; `journalctl --list-boots -o json` is ignored by girni's systemd 249; a
desktop log out on girni kills the licence app and data uploader and GDM does not log in again until a restart.

## 4. Tests

`vpc/tests/test_system*.py` with fake `/proc`, `/sys`, `systemctl`, `journalctl` and Docker answers: CPU percent from two samples; a pid with a
changed start time is not signalled; command lines are masked; a protected unit is flagged with its reason; girni's licence app (with the title and
the cut kernel name of contracts 10.2), its shell and `gnome-terminal-server` answer `need_danger` on girni and an ordinary process does not; a row of
`services` carries what stops along with it; `power.impact` names the two programs; one `read` of `live` without a subscriber, two hours after the
last one, gives the load and the rates of now; journal byte arrays decode and 500 lines become 200 plus `skipped: 300`; `pkg.simulate` runs the lines
of contracts 10.3 with `-s`, one with exit 100 gives the message, and one that would remove `network-manager` gives `refused`; from girni's mount
table with its 27 snaps and 19 overlays only the real disks come out; from a `pm2 jlist` with environment variables only the fields of the topic come
out, and `pm2.op` refuses an id that has another name by now; `power.wake` sends 102 bytes with the address of `agent.json` and refuses a name that is
not in it. Every action and topic of the package answers in its shape. Web: the verdict line for each condition, and never "Nothing needs you." before
the unlock; Lock asks on girni and not on mercy; a protected row opens the hold sheet; NetworkManager has Restart and no Stop; `proc.signal_any` is
used for a root process; Updates finds a running `pkg.*` job again after the page was closed and removes a package by name; a restart planned before
the page was opened stands there with Cancel; Power and Users draw their setting rows.
