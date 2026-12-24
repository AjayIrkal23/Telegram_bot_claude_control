# Every function, for real, on every Ubuntu

Part of [SPEC.md](SPEC.md). Packages P18 (machines, table, cases) and P19 (the runs and the repairs). His words (23 December, 08:21): "test the whole app, each and every feature … so that I don't want to
face errors later … supported for all the Ubuntu PCs versions".

tests.md proves the parts against stand-ins. This file proves the finished, installed app: the real installer, the real services as root and as the user, the real desktop, in virtual machines that may
break. What is too dangerous on mercy and girni is done here first.

## 1. Which systems

| Ubuntu | Python, `cryptography` | Desktop | Sessions | GStreamer, tmux, systemd, NetworkManager | Known from |
|---|---|---|---|---|---|
| 22.04 LTS | 3.10.6, 3.4.8 | GNOME 42 | Wayland and X11 | 1.20, 3.2a, 249, 1.36 | girni (X11, NVIDIA) |
| 24.04 LTS | 3.12.3, 41.0.7 | GNOME 46 | Wayland and X11 | 1.24, 3.4, 255, 1.46 | nowhere yet |
| 26.04 LTS | 3.14.3, 46.0.5 | GNOME 50 | Wayland only | 1.28, 3.6a, 259, 1.54 | mercy (Wayland, AMD) |
| 26.10 | 3.14.7, 49.0.0 | GNOME 51 | Wayland only | 1.28, 3.7b, 261, 1.58 | nowhere yet; "the newest version between two LTS" |

(Versions from Launchpad, 23 December 2026.) Each with one and with several monitors. A card that encodes video is on mercy (AMD) and girni (NVIDIA); the machines have none, so they prove the way
without one. **Ubuntu Server** 24.04 and 26.04 without a desktop: everything but screen, windows, desktop settings, sound and programs works, and those say "This PC has no desktop." amd64 only.

Not supported, and the installer says so in one sentence and changes nothing:

- **20.04 and older**: Python 3.8, which the code cannot run on, no updates from Ubuntu since 2025.
- **23.04 to 25.10**: their support has ended (25.10 in July 2026). They would probably work; nobody tests them.
- Other desktops (KDE, Xfce) and other distributions: screen, windows and settings speak to GNOME.

When 28.04 or a new version in between comes out: a row in `SUPPORTED`, an image, one run of the table.

### What the code needs beyond mercy and girni (for the owners of the files)

| Package | Addition |
|---|---|
| P12 (`install.sh`) | the list `SUPPORTED`; the package lists of install.md 1, step 2; a PC without a desktop; Python of the system for the agent's venv up to 3.14 |
| P5 (screen) | the kind of session decides, never the PC: Wayland with GNOME 42, 46, 50 and 51 through Mutter, X11 with 42 and 46 through XShm. An encoder is used only when a first picture really came out of it: `vah264enc` exists from GStreamer 1.22, so on 22.04 without NVIDIA it is `x264enc`, then `vp8enc`, then `jpegenc`. Whether GNOME 42 lets the clipboard through the remote-desktop session is to be tried; if not, the clipboard goes through the extension there |
| P11 (extension) | windows and clipboard on Wayland need the extension everywhere, not only on mercy: one build for GNOME 42 (`imports.gi`) and one for 46 to 51 (ES modules), each with its versions in `metadata.json`; the installer puts the right one |
| P3, P10 | parsers against the `nmcli` of 1.36 and 1.58, `ss`, `ip`, `ufw` and `apt` of all four; connections that netplan owns (from 24.04 `/etc/netplan/90-NM-*.yaml`) are changed through NetworkManager only |
| P8 | tmux 3.2a and 3.7b; `OOMPolicy` for scopes from systemd 253 |
| P20 | git 2.34 to the one of 26.10, and a PC without git |
| P10 (sound) | PulseAudio itself on 22.04, PipeWire's stand-in from 24.04 |
| P11 (rows) | a row looks for its schema, key and program and says `absent` with the reason; the table shows for each system which ones are absent, and one that is absent everywhere is a mistake |

## 2. The machines (`vpc/tests/machines/`)

On mercy with QEMU and KVM, which are installed and which his user may use; no libvirt, nothing to install on mercy. **One machine at a time**, 4 GB and 4 processors, a disk that grows to 25 GB.

- **Memory comes first.** Claude's commands share one limit of 10 GB (`app.slice/claude-code-bash`). A trial machine that ran beside builders on 23 December filled it, and the kernel ended the machine
  and work of others. So `machine.py` starts one only when that group and the PC both have 6 GB free (`memory.max` minus `memory.current`; `free -m`), looks again every 10 s, saves and stops the machine
  below 2 GB, and never runs while a builder works. It stays inside the group; a place of its own outside is not something a script takes for itself. infra-ai goes first. Nothing
  is left running after a command: `machine.py` ends its machine also when it is killed, and the last command of each check looks for `qemu-system`.
- **Images** in `~/.cache/vpc-machines/` (not `/tmp`, about 40 GB in all): Ubuntu's cloud images `jammy`, `noble`, `resolute`, `stonking` (0.6 to 0.9 GB, SHA-256 checked, tried: a machine answers
  15 s after its start). A small disk with `user-data` (made with `xorriso`) gives user, key and a password. Then, once for each column, without a hand on it: the full kernel with its extra modules (the cloud
  kernel has neither a simulated radio nor a simulated Bluetooth; tried), `ubuntu-desktop-minimal` with automatic login, NetworkManager as the renderer, the kind of session, monitors. The result is kept as
  a snapshot `ready`; each run starts from a copy on top of it (`qemu-img create -b`), so going back takes a second. `rebuild` makes them anew, and a file of versions says what was tested.
- **Monitors**: `virtio-vga` with several outputs, switched on by the kernel line `video=Virtual-2:1920x1080@60e`; if that does not give Mutter a second one, the kernel's `vkms`. To be settled first.
- **Radio**: `mac80211_hwsim` with two radios inside the machine: one is the Wi-Fi of the PC, on the other `hostapd` offers a network with a password and an open one. **Bluetooth**: `btvirt` (22.04 in
  `bluez-tests`, from 24.04 in `bluez-test-tools`) over the kernel's `hci_vhci`, with two controllers that find and pair each other. Both modules lie in the extra modules of the full kernel of all
  four versions (seen in Ubuntu's file lists; not yet tried). **Sound**: QEMU's sound card without an output; a test tone is heard on the monitor of the output. **Printer**: a queue of CUPS that prints into a file. **Drive**: a second disk that QMP plugs in and
  pulls out as USB. **Camera**: none; its cell says so.

### The world around a machine (`standin.py`, on mercy, inside the runner's process)

While a case runs a machine reaches nothing but these stand-ins (QEMU's user network with `restrict=on` and a `guestfwd` for each) and a cache of Ubuntu's packages; only the making of an
image may go to Ubuntu's servers. No real address, certificate, token or bot is touched, and no part of
the app runs in a test mode: names and trust are bent outside of it.

| Real | In the machine |
|---|---|
| the front on the server | our own `vpc-front`, built from the tree |
| `pc.docketrun.in` | `pc-test.machines.internal` of a `pcs.json` for the test with two PCs, the second one a machine that does not answer |
| Let's Encrypt | Pebble, Let's Encrypt's own test server, set as `acme.directory`; its authority is in the machine's trust store |
| `api.telegram.org` | `fake_telegram.py` of the end-to-end run behind a certificate of the test's authority; the name leads there through `/etc/hosts` |
| the push services | `service.py` of P13 as `fcm.googleapis.com`, the same way |
| Claude, GitHub | the fake `claude` and `gh` of the bot's tests, first in the user's PATH |
| the speed test, public address | a small server with the same answers |
| his phone | `Device` of `vpc/tests/e2e/client.py` for actions, Chrome on mercy (without a window) for pages |

What this cannot show: signed `init_data` of the real Telegram (its key is built in, so the Telegram door stays with tests.md 2 and his phone).

## 3. One table, written by the test (`table.py`)

**Rows**: every id of the registry, every topic of `registry.TOPICS`, every settings row of contracts 10.5, every page of `registry.PAGES`, every command of `vpc` and of the chat, every part of the installer and
every disaster of section 5. They are read from the code, not typed. **What only the page does** stands in no list of the code; these rows are typed, in `cases/page.py`, and each is done with finger or mouse in the installed Chrome against the machine:

| Row | Works when |
|---|---|
| `page.screen.edge` | the edge of the mouse area goes with the finger, closes, opens, snaps, is kept for each PC and direction, and the machine got no input from it (ui-screen.md 2) |
| `page.screen.panel` | the same for the panel on the computer |
| `page.term.tabs`, `.split`, `.find`, `.prompts`, `.keys`, `.commands`, `.paths` | ui-terminal-files.md 1, with the shell and the tmux of this Ubuntu |
| `page.term.claude` | the recorded screen of Claude Code without a gap, its keys, a paste as one |
| `page.code.open`, `.write`, `.find`, `.tabs`, `.tree`, `.search`, `.git`, `.diff`, `.changed`, `.draft`, `.beside` | ui-code.md 3 to 6, with the git of this Ubuntu; and once with `git` removed: that part is absent, all else works |
| `page.login`, `.set`, `.first_control`, `.notme`, `.pass` | contracts 25, with two machines' worth of PCs (the second one the stand-in that takes part) |
| `page.search`, `page.home`, `page.switch` | what he types finds the page; the cards; from one PC to the other on the same tab |
| `page.install`, `page.update`, `page.offline` | ui-shell.md 10 |

**Columns**: 1 22.04 Wayland, one monitor · 2 22.04 X11, two · 3 24.04 Wayland, two · 4 24.04 X11, one · 5 26.04 Wayland, three ·
6 26.10 Wayland, one · 7 24.04 Server · 8 26.04 Server · then **mercy** and **girni**.

**A cell** is `works`, `fails` or `not here: <why>`, with its evidence, a file under `out/<column>/<row>/`. What counts as evidence: for an action its answer *and* what the system itself says afterwards, asked
another way than the app does (`getent passwd` after `user.add`, `nmcli` after `net.dns.set`, the picture's size and a changed pixel after a click, the audit line); for a topic its answer beside the figure of
the system's own tool; for a settings row the value read with `gsettings` and the row's own effect where one can be seen; for a page its picture at 390×844 and 1440×900 without an error in the console and
without a finding of the fit check. These pictures are looked at like all others (visual-check.md 4).

- A row has a case in `cases/<area>.py`: `Case(do, proof, undo=None, not_here={"server": "no desktop", …})`. **A row without a case, a cell without a result, and a "not here" without a reason fail the run**, and
  so does a "not here" that is the same in every column of the machines and does not stand in section 6.
- After each case the machine is as before (`undo`, checked), or the case is marked `breaks` and starts from the snapshot.
- `python vpc/tests/machines/run.py <column> [row…]` runs one column or some rows, goes on where it was stopped, and writes `out/table.json` and `out/table.html` (rows by area, colours *and* words, a tap opens the
  evidence). The exit code is 0 only when every cell of the column is `works` or `not here` with a reason.

## 4. What the cases do for real

Everything that is recorded or faked elsewhere: every service operation on a unit of the test and `restart` on NetworkManager; users with password, administrator, deletion with files; packages in, out, updated,
an apt that is locked by another one; snaps and firmware as far as they are there; host name, time, zone, SSH; each row of settings; Wi-Fi scan, join, wrong password, forget, hotspot; address by hand, DNS,
IPv6, MAC, proxy, hosts file, VPN to a WireGuard peer in the stand-in, firewall on with and without a rule for SSH; Bluetooth pairing with a number; every sound action; printing; drives in, out and locked;
displays with Keep and without; windows, clipboard both ways, programs, default programs, sharing; terminals and files as the user and as root; transfers up, down and through the chat; Claude and GitHub with the
fakes; restart, log out, lock, unlock, screens off, power off (QMP says that it is off), a planned restart that is cancelled.

## 5. The disasters

Each on 22.04 X11 and 26.04 Wayland, those marked ● on every column. It passes when the state named here is there without a hand on the machine.

| What happens | Must be so afterwards |
|---|---|
| ● restart, and power cut (QMP `quit`) while the app is in use | both services run before anybody logs in; the page answers within 2 minutes; terminals are gone and their folders are offered; `devices.json`, PIN and audit chain are whole |
| ● a changed address or DNS without Keep | the old one is back after 60 s, measured from inside the machine |
| ● the same, and the agent, then vpc-root, is killed in the middle | the same |
| the same, and the machine is cut off the power in the middle | the old one is back after the start |
| Wi-Fi off for one minute; the network pulled for 5 minutes | back by itself, links again within 30 s, the queue of files goes on at its byte |
| the firewall switched on without Keep, and with Keep | off again; or on, and the app still answers |
| ● the disk filled to the last byte, then freed | nothing of ours is lost or half written, removing files works on the full disk, uploads say it before they begin, the audit log goes on without a gap that it does not name |
| the clock two days ahead, two days back, then right | nobody is let in by it, the way back still takes 60 s, certificate and push recover by themselves |
| ● the installer killed in each of its steps (one run for each), then started again | the second run ends well; before that either the old version runs or none, never half of one |
| ● an update over the version before; an update whose page does not start | open terminals live on, devices stay paired; the broken one goes back by itself |
| ● removal, with and without `--purge` | no unit, user file, folder, package or drop-in of ours is left (the lists of files and packages before and after are compared), the bot works on |
| vpc-root, the agent, the door, the desktop's shell each killed five times in a row | each is back, the page comes back by itself, nobody is unlocked who was not |
| no memory left (a program eats it) | the services are not what the kernel ends, and the page says what the PC is short of |
| suspend and wake by QMP | links within 30 s after waking |
| Ubuntu's own upgrade of all packages while the app runs | the app runs on, or is back after the restart that it asks for |
| two devices do the same thing at once: start, delete, change the network | one wins, the other is told |

## 6. What only real things can show

It stands here so that nobody thinks that the table covers it: encoding on AMD (mercy) and NVIDIA (girni); a real radio, a real headset, keyboard and printer; the camera and Face Guard (mercy); three real monitors and
the lock of a real GNOME session on them; mercy at its disk password; a computer that is really switched on over the network; firmware; Telegram's own windows with real `init_data`; his phone with fingerprint, share
sheet, notifications and the feel of touch and keyboard; the way over the internet and the direct path from outside. mercy's and girni's columns, tests.md 3 and tests.md 4 work this off.

## 7. Order

He said "deploy the app in the beginning and test the whole app". So that what he gets is tested already, and nothing dangerous is tried on his PCs first:

0. P22 has pressed every control, and every picture has a verdict ([visual-check.md](visual-check.md)), so that the machines do not run an app that is changed for its looks afterwards.
1. P18 builds machines, stand-ins, table and all cases, and proves them on one column (26.04 Wayland).
2. P19 runs the other columns and the disasters, repairs what fails (the smallest change, with a test beside the package's own tests), and runs the column anew. It ends when every column passes twice in a row
   without a change in between.
3. The review rounds of SPEC.md 11 over everything, repairs included; then the visual check once more for all that looks different since.
4. mercy: deployed as install.md 3 says.
5. **The same table on mercy**, right after: every row that can be put back, in the installed app, with its real hardware (tests.md 3 is this column). Rows that the machines have proven and that would hurt here are `not here: done on a
   machine`, with a link to that evidence.
6. With him: his phone, and the rows that need his hand (tests.md 4). Then girni after his word, the same way, with what no colleague notices.
7. The table goes into the report as it is: what works, what fails, what nobody has tried.

How long a column takes is unknown until P18 has run one; the first run writes it down.

**Windows** gets the same table with its own columns, in the specification of the Windows version (`spec-windows/`), later.
