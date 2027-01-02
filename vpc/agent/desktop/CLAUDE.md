# `vpc/agent/desktop/`: the settings and the desktop

Handlers stand in `areas/{settings,desktop}.py`; rows are data in `rows_*.py`, joined by `areas/settings_rows.py`. A row names its schema and key;
`read*.py` turns it into what the app shows, `write.py` into operations. `vpc/agent/helpers/` holds what needs `gi` and runs under `/usr/bin/python3`.

## Traps

- **GSettings ends a program that names an unknown schema or key**, so `helpers/gsettings.py` looks both up first. What a version of GNOME lacks is
  decided by that answer, never by a version number.
- **dconf answers a program with what it has just written, also when it cannot store it** (full disk, no `dconf-service`). Reading back proves something
  only after `Gio.Settings.sync()`, which the helper calls before every read.
- **A theme's name holds the style and the colour** (`Yaru-blue-dark`), so a plain reset of one takes the other with it: `write.defaults`. Only Gtk has
  a theme `Adwaita-dark`, the icons do not.
- **Ubuntu's defaults apply only with `XDG_CURRENT_DESKTOP=ubuntu:GNOME`** (dock on the left and fixed). Every read takes the environment of the
  user manager; a `gsettings get` in a plain shell shows other values.
- **A test that writes must use `GSETTINGS_BACKEND=keyfile` and no D-Bus address of the real desktop**, else it changes it.
  `tests/data/desktop/private.py` has the environment and the tripwire, `bus.py` a private bus for what listens. A test that waits for a change
  calls `Bus.dconf()`, a real dconf on that bus, because the keyfile backend hears of changes only through inotify.
- **inotify runs out** (128 instances and 65536 files for a user), because editors and dev servers take it. GLib then looks again every 4 seconds or
  refuses the monitor. `watch.py` lives without it: only the default apps and the login programs then wait for the slow look.
- **Mutter rewrites `monitors.xml` at its start** (GNOME 50 adds `<layoutmode>` copies). Keep replaces only the configurations of the same monitors.
- **One program argument holds at most 128 KiB**: the clipboard text goes to the extension through `helpers/extension.py`, not through `busctl`.
- **An open page follows the PC by signals**, never by reading again and again: `helpers/watch.py` (one for all pages, `follow.py`) says which key or
  service moved, `topic.py` reads the rows that it feeds and moves `settings_rev`, on which core's `SettingRows` asks again. A new row that is no
  GSettings key needs its service in `watch.py` and its reader in `topic.FED`; without them it waits for the slow look (5 minutes).
- **The list of apps follows by signals too** (`apps.watch`): `watch.py` says installed or removed (`Gio.AppInfoMonitor`), an X11 window that comes or
  goes (Wnck) and the extension's `AppsChanged` on Wayland. An extension loads at the next login, so until then a Wayland PC learns of a closed app
  only at the slow look.
- **Ubuntu keeps a language that has translations, not the locale he chose**: `SetLanguage` makes another one of any other without a word (`C`
  becomes `en`), so `C` is not offered and the row may read back another value. `SetFormatsLocale` takes a locale only, so a reset turns such a
  language into one with `language2locale`.
- **GNOME deletes no temporary files on a PC with systemd** (`gsd-housekeeping` leaves them to it), so `read_system.housekeeping` says so instead of
  offering the button.

- **A helper that loads Gtk 3 names the Gdk version first** (`gi.require_version("Gdk", "3.0")`), else gi takes Gdk 4 and Gtk then fails to import.
- **`_NET_WM_PID` is what a program says about itself.** `wnck.py` asks the X server (XRes), because Force quit kills that process.
- **On X11 GNOME ignores "show this window" while the overview is open or the screen is locked**, so `wnck.py` looks whether it happened.
- **Mutter refuses the whole of `monitors.xml`** when one mode has the refresh rate 0 (virtual and dummy monitors have it).
- **Mutter refuses a layout with a gap or one that does not start at 0,0.** The way back after a monitor was unplugged therefore goes through
  `layout.joined`. The stand-in in `tests/data/desktop/states.py` has the same rules.
- **Gtk hands out every line end of the clipboard as a newline**, so the holder on X11 looks at who owns the clipboard and never at its text.
- **The text of a notification is markup for GNOME, and `notify-send` reads `\n` and `\101` in it as well**; the title is neither. `notify.py` writes and
  reads both. A picture in a notification comes from `busctl` as numbers, 1 MB for 256 x 256 pixels.
- **GNOME switches RDP on without a password and then lets nobody in**; `sharing.py` asks `grdctl status` first, never with `--show-credentials`.
- **`colormgr` writes its field names in the language of the session**, so it runs with `LC_ALL=C.UTF-8`. A new program whose words are read needs it too.
- **`colormgr device-set-enabled` switches on for `True` alone**; any other word switches off and ends with 0.

## Tests

`vpc/.venv/bin/python -m pytest vpc/tests/test_settings_*.py vpc/tests/test_desktop_*.py -q`. `test_desktop_shell.py` (Wayland, the extension of this
PC's GNOME) and `test_desktop_x11.py` (X11 on Xvfb) start a private GNOME Shell (`tests/data/desktop/shell.py`). It opens in the overview only after its
start animation, so leaving the overview before that does nothing.
