# How it is proven

The whole on every Ubuntu, in machines that may break, and the table of every function: [test-machines.md](test-machines.md).
Every control pressed and every picture looked at, in the app and in the bot: [visual-check.md](visual-check.md).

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
(cd vpc/web && node scripts/pwa-check.mjs)                             # service worker, manifest, offline page, notifications, in the installed Chrome
(cd vpc/web && node scripts/fit.mjs all)                               # the phone layout of every area (ui-shell.md 2.1)
(cd vpc/web && node src/areas/code/check.mjs)                          # the editor in the installed Chrome (ui-code.md 8)
(cd vpc/web && npx playwright test)                                    # the end-to-end run, section 2
(cd vpc/web && node qa/run.mjs --changed)                              # from P22 on, the visual check: 0 only when every control, page and state has a verdict (visual-check.md)
```

`scripts/pwa-check.mjs` (P13) needs no build of the app: it serves `public/`, the made manifests and a small page of its own from inside its process, on
`127.0.0.1` with a random port, and ends with it. It checks in the installed Chrome what jsdom cannot: both registrations, a message for each, the click, the
offline page with a server that is silent and without a network, and `Page.getInstallabilityErrors` (empty).

`vpc/pytest.ini` makes `vpc/` the root folder of its own tests. Without it pytest loads the bot's `conftest.py`, which needs
python-telegram-bot, and every `vpc` command stops with an ImportError.

No venv has `gi` (GNOME, GStreamer, GTK); it belongs to `/usr/bin/python3` on both PCs. Tests of that code start it as a process there. On mercy
nothing but `vpc/tests/real` may be skipped (`-rs` shows what was).

**The whole registry** (`vpc/tests/test_whole.py`, P12): loads every agent area and every root area and fails when a `by: A` id does not have exactly one
handler, a `by: R` id exactly one verb, a topic of `registry.TOPICS` exactly one provider, or when an area has one that the registry does not know. It
also fails when the id of an action stands in no test of the package that implements it (the files under `vpc/tests` without this one and
`test_common_*`).

## 2. End-to-end run (`vpc/web/e2e/`, Playwright with the installed Chrome, `channel: 'chrome'`)

`vpc/tests/e2e/stack.py` (started and stopped by Playwright's global setup and teardown) builds front and door, then starts on random free ports: the
front with a test link certificate; for a "mercy" and a "girni": a vpc-root in test mode (temp folders, `exec: "record"`, a fake Bot API that records
messages, a test Ed25519 key), a vpc-agent (temp config, `screen_cmd` = a fake child that sends JPEG and VP8 test frames and records its input, and
that reports `pause` and `resume` as contracts 14.4 says, terminals on private tmux sockets), a door with a test certificate. Chrome maps both names
to the front (`--host-resolver-rules`, `ignoreHTTPSErrors`, and `--ignore-certificate-errors-spki-list=<hash of the test certificate's key>`, because without
it Chrome registers no service worker there); passkeys through the CDP virtual authenticator.

**Notifications without Google.** A real subscription would go to Google's service, so an init script puts a function of the test in place of
`PushManager.prototype.subscribe`: it returns a subscription with keys that the test made and an address below `push_api` (contracts 2), where a small server
of the test (`vpc/tests/data/push/service.py`, P13) takes what vpc-root sends, answers with the status that the test wants (201, 410, 429, 500) and keeps it. The
test decrypts it, checks the signature, hands the text to `ServiceWorker.deliverPushMessage` (CDP) and reads `registration.getNotifications()`. A tap is a
`NotificationEvent` that the test dispatches inside the worker. All of this was tried on 23 December with Chrome 159, without a window. What would touch the PC comes from
`fixtures` (contracts 2): the topics and `U` actions of network, devices, displays, windows and packages, and the `caps` that make one of the two a
girni; the settings rows write into a private GSettings file; figures, processes, services and logs are read from the real PC.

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
| 15 | Screenshots | Home, unlock, hold sheet, terminal (one, and two side by side), files, the editor (a file, the difference, beside the terminal), screen (the mouse area at three heights), settings, the dialog about a new version, the section Notifications and the offline page at 390×844 and 1440×900, light and dark, into `test-results/` |
| 16 | The app of its own | no installability error on either page, each with its own name; "mercy" stopped: the page opens `offline.html` within 10 s with the way to girni's page, and goes on by itself when mercy is back, to the page that was asked for; a new `build` in `config.json`: with a terminal open only the line on top, after leaving it the dialog with exactly the entries that are newer, nothing reloads by itself, **Update now** brings the same page and it is still unlocked, **Later** is silent for 4 hours (test clock of the page); `hello` with a higher `v`: the card says so and offers girni's page, and nothing was sent; a page whose script is missing shows its plain text after 10 s |
| 17 | Notifications | switched on for "mercy" and "girni" in one page: two registrations, two keys, `devices.json` holds both, the audit log neither address nor `auth`; the test arrives; a fourth wrong PIN is silent, the fifth gives one push of `access` and one chat message **without** a sound; after the fake service answers 500 or 410 the next one rings in the chat; a 61 s job of root (test clock) is pushed and is not in the chat; quiet hours make it silent, not the lockout; the tap goes to Activity without a reload while a terminal is open; [Lock everything] on it opens the question and locks nothing before the tap; after Lock everything nothing is sent until the next unlock, then it works again without another tap; after Remove never |
| 18 | Claude | with a fake `claude` and `gh` on a private tmux socket: search a project, start it, the link and its last lines show; the chat's `running` lists the same session; vpc-agent is ended and the session lives; a resumed chat opens as a terminal; stop asks and ends it; the login with a wrong and a right code, whose code stands in no log; the GitHub page changes when the code was entered |
| 19 | Files in both directions | 12 files and a folder of three levels to "mercy", the connection cut in the middle, paused, gone on, one cancelled: all others with the same SHA-256; a name that is there, kept as "name (2)"; two files shared from outside (a `POST` to `/share`) arrive after the question; a zip of a folder comes back whole; Transfers shows all of it after a reload |
| 20 | Files in the chat | three files to the bot are one question, land in "From Telegram" of "girni" and overwrite nothing; one of 21 MB is not tried; without the yes in the app the chat shows no folder; with it a file arrives in the chat; after Lock everything the next tap is refused |
| 21 | Every page on every size | ui-shell.md 2.1 on every page of `registry.PAGES` and the pages inside a tab (contracts 17),  both PCs, in the real app, light and dark: no finding |
| 22 | Code | a repository of the test is opened from Files, from the page Claude and from a path in a terminal at its line; a change is saved and `git status` in the terminal beside it shows it; meanwhile the terminal writes the same file: the line on top appears, Compare shows both, a blind save is refused by the PC; the browser is closed with unsaved text and opened again: the draft is there, that of `.env` is not; the search finds a word in three files and opens the third at its line; the tree, the changes and the difference agree with `git` |
| 23 | Working in the terminal | two terminals side by side, one of "mercy" and one of "girni", come back after a reload; find and the jump between prompts in 5,000 lines; a saved command of the folder runs with two taps; the fake of Claude Code (its recorded screen, a question with arrows, an input of several lines) gets Shift+Tab, Esc, a new line and a paste of three lines as such, and shows true colour |
| 24 | The edge of the mouse area | on a touch window of 390×844 dragged up, down, closed and opened again, turned sideways: kept for each PC and direction after a reload; the child got no input from it and one `rate` for each drag |
| 25 | Web login | set in the app inside Telegram; a new browser shows the form and nothing about a PC (the page's text is searched for both names); wrong name, wrong password: the same sentence, times within 10 % of each other over 20 tries; right: Home shows mercy and girni with figures, no unlock; a terminal asks for the number; after it the PIN or passkey works on that PC; reload: signed in; "only for today": gone; "Not me" in the chat: out within 2 s, and the right password opens nothing; a new password: girni, which was stopped at that moment, refuses the old browser within the hour (test clock) |
| 26 | Attacks on it | 400 wrong tries from 50 addresses: strangers hear `busy`, the known browser and the number still work, one message; a pass altered, for the other PC, too old, from girni's key; a recorded login played again; a page of girni's origin sends `login`: refused; the files of girni are searched for name, password and hash: none |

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

**The app of its own, only on his phone:** installing from the button (iPhone: by hand), the icon and the three shortcuts; that the phone connected in Chrome is
still connected in the installed app (Android); the test notification with the app closed and the screen locked, its sound, its picture, its button; a tap that
opens the right page after the phone's own unlock and the app's; "Lock everything" from the notification; a job of a minute with the phone in the pocket, and
whether the battery saving of the phone holds it back; quiet hours; mercy off: the offline page and the way to girni's page; the chat silent and the phone loud,
never both loud; after the next release the dialog on a phone that had the app open.

**The editor and the terminal, on his phone and his computer:** selecting with the finger and the handles, ten lines of TypeScript with the phone's own keyboard, saving while Claude writes the same file; a real session of Claude Code in the terminal for a quarter of an hour, with
Shift+Tab, Esc, a question, a long paste and a turn of the phone; the edge of the mouse area under his thumb.

**The web login, with his browsers:** Chrome's and the phone's password managers offer to keep name and password after the first login and fill them in at the second; the installed app stays signed in; the message about a new browser arrives while he looks at that browser.
