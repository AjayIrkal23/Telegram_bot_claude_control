# `vpc/agent/desktop/`: the settings and the desktop

Handlers stand in `areas/{settings,desktop}.py`; rows are data in `rows_*.py`, joined by `areas/settings_rows.py`. A row names its schema and key;
`read*.py` turns it into what the app shows, `write.py` into operations. `vpc/agent/helpers/` holds what needs `gi` and runs under `/usr/bin/python3`.

## Traps

- **GSettings ends a program that names an unknown schema or key**, so `helpers/gsettings.py` looks both up first. What a version of GNOME lacks is
  decided by that answer, never by a version number.
- **Ubuntu's defaults apply only with `XDG_CURRENT_DESKTOP=ubuntu:GNOME`** (dock on the left and fixed). Every read takes the environment of the
  user manager; a `gsettings get` in a plain shell shows other values.
- **A test that writes must use `GSETTINGS_BACKEND=keyfile` and no D-Bus address of the real desktop**, else it changes it.
  `tests/data/desktop/private.py` has the environment and the tripwire, `bus.py` a private bus for what listens.
- **Mutter rewrites `monitors.xml` at its start** (GNOME 50 adds `<layoutmode>` copies). Keep replaces only the configurations of the same monitors.
- **One program argument holds at most 128 KiB**: the clipboard text goes to the extension through `helpers/extension.py`, not through `busctl`.
- **An open page follows the PC by signals**, never by reading again and again: `helpers/watch.py` (one for all pages, `follow.py`) says which key or
  service moved, `topic.py` reads the rows that it feeds and moves `settings_rev`, on which core's `SettingRows` asks again. A new row that is no
  GSettings key needs its service in `watch.py` and its reader in `topic.FED`; without them it waits for the slow look (5 minutes).

## Tests

`vpc/.venv/bin/python -m pytest vpc/tests/test_settings_*.py vpc/tests/test_desktop_*.py -q`. `test_desktop_shell.py` starts a private GNOME Shell.
