# `vpc/tests/machines/`: test machines, stand-ins, the table, and the tests on a real PC

QEMU/KVM machines from Ubuntu cloud images (`image.py`), a snapshot per state of the tree with the app installed (`tree.py`, `machine.py`), stand-ins
for Telegram, the front, certificates, DNS and push (`standin.py`, `fakes/`), and one row of a table per thing to prove (`table.py`, `cases/`,
`run.py`). `vpc/tests/real/` runs the same handlers on a real PC. Everything made lies below `~/.cache/vpc-machines` (`VPC_MACHINES`).

## Traps

- **The PC is shared.** `places.py` gives out four machines at most and keeps 8 GB of the group free; never start QEMU past it. Nothing stays after a run.
- **hostapd's instance name is the interface** (`hostapd@wlan1`, config `/etc/hostapd/wlan1.conf`); `hostapd.service` wants another file and is masked.
- **busybox of 22.04 has no `sleep infinity`**: the compose program of the image runs `tail -f /dev/null`.
- **A door that runs on this PC does not start without `web/config.json`** with `place`, `letter` and `shape` (`told.page_config`).
- **A new pair code ends the one before**, so `fakes/pages.mjs` pairs once per size.
- **A signed action needs the `epoch` of the unlock** in its body (`device.py`).
- **A machine is ended over ssh, not with `run()`**: the connection ends with the machine, and `run()` would then ask one that is going.
- **The systemd of 22.04 knows `--kill-who`, not `--kill-whom`**: `systemctl kill` with the newer spelling ends with an error and kills nothing;
  the default (all processes) needs no option.
- **pip must not read this PC's config** (`PIP_CONFIG_FILE=/dev/null`, one index): it names another index. Wheels are for the Python of the machine.
- **Vite refuses a second build of one project**, also one of somebody else: `tree.py` passes `--bypass-lock` and builds into a folder of its own.
- **The disk that lies in the images stays**: a change of `images/provision.sh` needs `image.py rebuild <column>` (about 10 minutes).
- **A snapshot of the tree is shared by every run on this PC**: `tree.forget` keeps those that a run folder names in `base` and
  those younger than two hours, so one run does not take another's away.
- **A power cut (`cut_power`) loses what was just written in the machine**: what the harness puts in ends with `sync` (`standin.prepare`).
- **On Wayland only a window with the keyboard reaches the clipboard** (`fakes/clipwindow.py`), and windows and clipboard of the app need
  our GNOME extension in the snapshot (`tree.extension`).

## What the cases have to reckon with

- **A case with `needs="deb"` and `breaks=True` gets a machine of its own** (`bench.py`); the other `deb` cases share one, which
  the first of them has set up.
- **Two machines from one image have one `/etc/machine-id`**, by which the bot's list tells PCs apart: the second gets a new one.
- **The test's phone is a browser**: "remove all browsers" signs it out too (close 4001).
- **`tester` is in neither `docker` nor `lpadmin`**: the containers page says so, and the printer cases add him.
- **The access points of the test radio hand out no address**: `cases/wifi.py` starts a dnsmasq on them.
- **apt reads the index of a `file:` source in place**: a package added to the image's repository is known without an update.
- **A server has no NetworkManager**: `on_server` (`cases/network.py`) turns every action through nmcli into the proof of the refusal.
- **A secret answer is sealed with its own key** (`vpc1 seal reply`, `overview.secret_act`), not with the one of the request.
- **A peer written into vpc-root's `peers.json` by hand is not in `/etc/vpc/pcs.json`**: that file is made at changes only.
- **The PC cuts a phone that nobody reads for half a minute.** A machine that runs on gets a new line for each row (`bench.py`); inside
  a row, call `again(world)` after anything that takes longer (a setup, a full disk, a wait for the old address).
- **A test machine has no default route**: a setup step that needs the network and fails there does not fail the run, it waits 30
  minutes ("This PC has no network"). `setup.log` names the reason.
- **A PC that a case sets up itself has a name of its own** (`~/.config/vpc/agent.json`); `who["host"]` is the one of the snapshot.
- **The stand-in Telegram tells bots apart for their long polls only**: chats, webhook and updates are one for all tokens.
  `getMe` answers the number of the token, and a file goes into the chat with `give()`.
- **A command of the chat reaches the PC he is on**, else it draws the first page: a case taps the PC before (`commands.on_pc`).
- **`vpc devices` quotes a name with an apostrophe in double quotes**, and the test's phone is "Ajay's phone".
- **The old bot is unpacked only with `VPC_OLD_BOT=1`** (`oldpc.py`), which needs the owner's yes (given for test machines only).
  Without it `setup.old_bot`, `setup.bot_fails`, `setup.bot_back`, `setup.girni_*` and `disaster.removal` get no result (`Held`).
- **What those rows ask lives in `oldpc.py`** (`alive`, `others`, `says_old_bot`, `old_files`, `app_stays`) and is tried without a
  machine in `test_checks.py`; what the PC has to be afterwards in `test_checks_back.py`. `setup.girni_*` (`girni.py`) are rows of one
  `run.py` each; started side by side they share `out/<column>.json`.
- **A terminal in the machine is `flows.typed`** (`fakes/typist.py`): what the setup asks there is answered by `flows.ASKS`; a new
  question needs its rule, else the row ends after its limit with the transcript in `typed-*.txt`.
- **`--remove --purge` takes the package with it**: a case that sets the PC up again calls `flows.opened` first.
- **A new case file of the setup, the joined PCs or the disasters also goes into `AREAS` of `vpc/tests/test_install_cases.py`.**
  That test reaches a proof only when its `do` gets through on a PC that answers nothing; else the proof needs a test of its own
  (`test_install_cases_page.py`).
- **`setup.page` presses the page of the setup** (`pageflow.py`): QEMU's keys, and the page read through accessibility
  (`fakes/pagereader.py`). A new question of the setup needs its answer there. GNOME knows a new desktop entry only some 5 s later.

## Real PCs (`vpc/tests/real/`)

- `VPC_REAL=1` or everything is skipped. `test_put_back*.py` change things: never start them on a shared PC without reading what they skip.
  `VPC_REAL_ALONE=1` adds what a colleague would notice (sound, quick switches, Bluetooth, speed test, screens, lock); the pointer test needs ten
  minutes of rest at the desk. `VPC_REAL_PC=girni|mercy` names the column of the table; no program asks a PC for its name.
- Run them as the agent runs, from the desktop or with `systemd-run --user --wait --pipe`: from a plain ssh shell polkit refuses the power mode.
- `root_run.py <case>…` is for `sudo`; without a case it does nothing. `with_him.py` asks the list that only he can see and never asks for a secret.
- `files.trash_empty` never runs there. No test sets a PIN.
- To try them without a real PC, copy the tree into a machine and run them there as `tester`.
