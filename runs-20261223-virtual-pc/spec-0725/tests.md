# How it is proven

Part of [SPEC.md](SPEC.md). Each package proves itself with its own command (listed with its slice); this file adds the whole. Run one suite at
a time with few workers; nothing stays running after a command ends. The tests of sections 1 and 2 switch no network, Bluetooth, sound, display,
power, service or package on a real PC, do not use the tmux server `claude-rc`, and never run on girni. Only section 3 touches the real PCs, and only
what it puts back itself.

## 1. Commands (from the repository root)

```bash
.venv/bin/python -m pytest -q                                         # the bot, its present tests plus test_vpc_ui.py
$(readlink -f .venv/bin/python) -m venv vpc/.venv                    # once
vpc/.venv/bin/pip install -q -r vpc/requirements.txt pytest==9.2.0 cryptography==3.4.8   # 3.4.8 is girni's version
vpc/.venv/bin/python -m pytest vpc/tests -q                           # agent, root (test mode), screen helpers
uv run --python 3.10 --with-requirements vpc/requirements.txt --with pytest==9.2.0 --with cryptography==3.4.8 \
   pytest vpc/tests -q                                                # girni's Python
/usr/bin/python3 -I -B -c "import sys; sys.path.insert(0,'.'); import vpc.root.main, vpc.screen.main"   # system Python 3.14
(cd front && go vet ./... && go test -p 2 ./... && ./check-image.sh)
(cd vpc/door && go vet ./... && go test -p 2 ./...)
(cd vpc/web && npm ci && npx tsc --noEmit && npx vitest run --maxWorkers=2 && npm run build)
(cd vpc/web && npx playwright test)                                    # the end-to-end run, section 2
```

`vpc/pytest.ini` makes `vpc/` the root folder of its own tests. Without it pytest loads the bot's `conftest.py`, which needs
python-telegram-bot, and every `vpc` command stops with an ImportError.

No venv has `gi` (GNOME, GStreamer, GTK); it belongs to `/usr/bin/python3` on both PCs. Tests of that code start it as a process there. On mercy
nothing but `vpc/tests/real` may be skipped (`-rs` shows what was).

**The whole registry** (`vpc/tests/test_whole.py`, P12): loads every agent area and every root area and fails when a `by: A` id does not have exactly one
handler, a `by: R` id exactly one verb, a topic of `registry.TOPICS` exactly one provider, or when an area has one that the registry does not know. It
also fails when the id of an action stands in no test of the package that implements it (the files under `vpc/tests` without this one and
`test_common_*`).

## 2. End-to-end run (`vpc/web/e2e/`, Playwright with the installed Chrome, `channel: 'chrome'`)

`vpc/tests/e2e/stack.py` (started and stopped by Playwright's global setup and teardown) builds front and door, then starts on random free
ports: the front with a test link certificate; for a "mercy" and a "girni": a vpc-root in test mode (temp folders, `exec: "record"`, a fake
Bot API that records messages, a test Ed25519 key), a vpc-agent (temp config, `screen_cmd` = a fake child that sends JPEG and VP8 test frames
and records its input, terminals on private tmux sockets), a door with a test certificate. Chrome maps both names to the front
(`--host-resolver-rules`, `ignoreHTTPSErrors`); passkeys through the CDP virtual authenticator. What would touch the PC comes from `fixtures`
(contracts 2): the topics and `U` actions of network, devices, displays, windows and packages, and the `caps` that make one of the two a girni; the
settings rows write into a private GSettings file; figures, processes, services and logs are read from the real PC.

| # | Scenario | Passes when |
|---|---|---|
| 1 | Browser pairs with a code, sets no PIN (PIN preset), unlocks | Home shows both cards with figures and their quick switches |
| 2 | `/tg/` with `init_data` signed by the test key and a fake `BiometricManager` that keeps one value | figures without unlock; terminal tab asks for the unlock; a forged HMAC-only `init_data` is refused; after the PIN the fingerprint is switched on for both PCs, and after `auth.lock` it unlocks each of them twice, the second time with the token that the first unlock brought |
| 3 | Second browser connects by number, approved from the first after 3 minutes (test clock) | numbers match; a wrong number is refused; the **Check** button names the page on which the browser asked; the passkey is made and unlocks, for both PCs; Paired devices lists both browsers; after three wrong numbers a third browser may not ask, while the second one still gets in; after Remove it is out |
| 4 | Terminal, as user and as root | `echo vpc-$((6*7))` shows `vpc-42`; reload: the terminal is still there; the root terminal needs the unlock and carries its mark |
| 5 | Files, as user and as root | 5 MB upload, cut and continued, downloaded again with the same SHA-256; a search and the sizes of a folder show their rows; `../x` refused |
| 6 | Screen | the fake picture is drawn; a click at a known point reaches the child as `mv` + `btn` with the right 0..1 values; `KeyA` arrives as `code`; the dead-man releases; a desktop unlocked for it is locked again 60 s after the view was closed, and also after the page was only hidden (test clock) |
| 7 | A `rev` action | Keep after reconnect keeps; without Keep the fake restore runs after 60 s (test clock) |
| 8 | Signed action replayed, altered, or with a wrong PIN five times | refused; lockout; one message in the fake Bot API, and none for a start, an opened screen or a finished action; Activity shows the refused action, a restarted unit, a deleted file, a changed setting and the unlocked desktop |
| 9 | Lock everything | screen and terminal views end on both PCs, the unlock sheet shows |
| 10 | Front restart; then "mercy" stopped | the app reconnects within 30 s; girni's own page opens, and the device that was connected there unlocks with the PIN and opens a terminal |
| 11 | System | Restart of a plain unit stands with its exact argv in `exec.log`; a protected one (`gdm`) opens the hold sheet and asks for the PIN; NetworkManager and `user@…` offer no Stop; a `sleep` that the test started ends through Processes; Restart mercy shows its sentence, counts down, and Cancel stops it; one that is planned for 15 minutes later is still there with Cancel after a reload and in another browser |
| 12 | Network | the pages draw the fixtures; a DNS change and joining a Wi-Fi reach `exec.log`, the password does not; Wi-Fi on asks nothing, off asks; a speed test shows its result, and Run is grey on the other PC meanwhile |
| 13 | Devices | Bluetooth, sound, printers and drives send exactly the expected lines to `acts.log`; a pairing question appears on any page and its answer arrives as `bt.answer` |
| 14 | Desktop and settings | a toggle, a choice, a slider and a list are changed and still are after a reload; a row with `act` runs that action; a row marked `rev` (text size) shows the change bar, goes back without Keep and stays after Keep, without a reconnect; an app's permissions show and one is taken away; a window is closed; girni greys what it lacks |
| 15 | Screenshots | Home, unlock, hold sheet, terminal, files, screen, settings at 390×844 and 1440×900, light and dark, into `test-results/` |

## 3. On the real PCs (the lead runs it: on mercy after the last review round, before the installation; on girni after its installation, with his word)

`VPC_REAL=1 vpc/.venv/bin/python -m pytest vpc/tests/real -q` calls the real handlers through `local_ctx`; the root verbs run in
`sudo -A /usr/bin/python3 -I -B vpc/tests/real/root_run.py`. On girni the code lies in the bot's folder after `./deploy.sh`, and the second and third
line of section 1 make its venv. `test_reading.py` holds what only looks (the first three points without the pointer) and runs on mercy already at the
end of P12; `test_put_back.py` holds the rest.

- **Reading:** the live figures return numbers, also from one reading with nobody subscribed; the parsers accept the real output of `nmcli`, `ip`, `ss`,
  `systemctl`, `journalctl`, Docker, pm2, pulsectl, BlueZ, DisplayConfig, gsettings and the portal store; the settings rows exist or report `absent`. On
  girni `check_pid` answers `danger` for the running licence app, the data uploader, the shell above each and the terminal server.
- **Every setting against the PC's own schemas:** each row of gsettings is written through the real helper with another value of its kind, read back and
  reset, in a private keyfile (ui-settings.md 4), so that a wrong key or type of this PC shows. Nothing on the desktop changes, so this runs on girni
  too.
- **mercy's screen**, through the real screen area and its child (`screen_cmd` points into the working copy, because nothing is installed yet):
  `monitors` names `DP-4`, `HDMI-2` and `HDMI-3`; the first picture of each arrives, then those of all three at once; only size and codec are looked at.
  While Face Guard is locked, a pointer movement is held with `control` `face_guard`. While it is not, and nobody has touched mercy for 10 minutes, the
  pointer moves one pixel and back (after what always goes before the first input, ui-screen.md 5), and Mutter's `GetIdletime` falls below 1 s.
- **Changes that the test puts back** (in a `finally`), only on things that it made itself or to the value that was there: volume and balance of the
  default output 1 % up and back; the row `weeknumbers` switched and back; `power.profile` set to the profile that is on; the present display
  layout sent with Mutter's method 0, which only checks; a user unit and a system unit `vpc-selftest.service` (in `/run/systemd/system`) through
  every `op`; a `sleep` of the user and one of root ended; a scratch folder of the user and one of root in `/var/tmp` through every file action;
  a user and a root terminal with `id`, resize, history, paste and close, and nothing left of their scopes; a Wi-Fi rescan, a Bluetooth search
  of 5 s, one speed test, `pkg.simulate`, a note on the desktop.
- **The quick switches, each off and on again** (mercy only): mute, night light, Do not disturb, Bluetooth when nothing is connected to it; and, when
  nobody has touched mercy for 10 minutes, screens off and on, and at the very end lock and unlock (this clears the clipboard; should the unlock fail,
  the PC only asks for his password).
- **On girni** only what no colleague notices: reading, the settings in the keyfile, a scratch folder, terminals, `vpc-selftest.service`, a `sleep`, the
  display layout with method 0; no sound, no lock, no screens off, no speed test. And its screen, when nobody has used the desk for 10 minutes:
  `monitors` names its one real monitor, the first picture arrives (only its size and codec are looked at), and through the real input path the pointer
  moves one pixel and back, read again with `XQueryPointer`.
- **The rest is named:** the run ends by printing every action id that has never run on a real PC (power, users, packages, firmware, VPN,
  hotspot, addresses, printing, drives, pairing, switching girni on and so on) and every settings row whose effect nobody has seen there, which are most
  of them. The list stands in the report, and section 4 works it off with him.

## 4. With real devices (after installation; needs the owner)

Phone (Telegram, then browser), Telegram Desktop or Web with mouse and keyboard, plain Chrome at `pc.docketrun.in`: pairing, fingerprint,
terminal typing, the three monitors, touchpad feel, clipboard, sound, files up and down, a `rev` network change on mercy with him at the PC
(first a new DNS server without a tap on Keep, which has to go back), Wi-Fi off for 1 minute, a Bluetooth pairing, mercy's screen while Deskflow has the
pointer on the laptop, girni's own page, girni's screen while a colleague sits there, and the list of section 3 as far as he wants it tried. What cannot
be checked without him is reported as not checked.
