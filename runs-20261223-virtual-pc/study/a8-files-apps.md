# a8: files, programs, windows, clipboard, notifications, lock

Study of 23 December 2026: mercy (Ubuntu 26.04, GNOME 50.1, Wayland) and girni (22.04, GNOME 42.9, X11). "Proven" is a command run today on that PC, "source" is installed code or official documentation. Desktop trials on mercy ran in a private headless GNOME session (own D-Bus, HOME, runtime folder, memory cap), so the real desktop and clipboard were not touched.

## 1. Recommendation

- File work in stdlib Python (runs in the bot's venv). Desktop work as helper scripts run by `/usr/bin/python3`, because the venv has no `gi` on either PC. Root work: the same file helper under `sudo -A /usr/bin/python3 -I`.
- mercy: our own small GNOME Shell extension for windows and clipboard. girni: libwnck plus a small clipboard holder process. No package has to be installed.
- Start programs with `systemd-run --user --scope`, with the session's own environment instead of the bot's, output to /dev/null.
- Notifications: `notify-send` to send, a D-Bus monitor to read. Lock and unlock: `loginctl`.

## 2. What works where

| What | mercy | girni |
|---|---|---|
| Browse, edit, copy, zip, trash, root files | yes (parts proven, section 7) | same tools present |
| Thumbnails | proven: ffmpeg, pdftoppm, GNOME cache | pdftoppm and gdk-pixbuf proven, ffmpeg present |
| App list and icons | proven, 75 of 75 have an icon | proven, 82 of 82 |
| Start an app, open a link | proven with a test program and URL handler | scope with session variables proven, nothing opened |
| List windows | only through our extension (headless proof) | libwnck proven: 8 windows with pid and icon |
| Activate, minimize, close | extension, proven headless | libwnck, proven only on mercy's Xwayland |
| Clipboard | extension, also while locked; wl-copy only without overview or lock | holder process needed |
| Send, read notifications | proven headless; monitor allowed on the real bus | monitor allowed; nothing sent |
| Lock, unlock | source only, not executed | source only, not executed |

## 3. Shared rules

- Session environment: take the user manager's, as JSON, for every desktop call: `busctl --user --json=short get-property org.freedesktop.systemd1 /org/freedesktop/systemd1 org.freedesktop.systemd1.Manager Environment`, run with `XDG_RUNTIME_DIR=/run/user/<uid>` (34 variables on mercy, 40 on girni, with DISPLAY, XDG_DATA_DIRS, USER, LANG; no bot token). Do not cache it: XAUTHORITY changes per login.
- `loginctl show-user <user> -p Display --value` gives the desktop session (2 on both). Empty: nobody is logged in, so say that apps, windows, clipboard and notifications are unavailable. Both PCs log in by themselves at boot (`/etc/gdm3/custom.conf`).
- File names are bytes. A non-UTF-8 name reaches Python as `\udcff`; JavaScript turns it into U+FFFD and the path is lost. Send such names as base64, or refer to entries by index.
- Suggested operations: `fs.list/stat/read/write/search/du/zip/copy/move/rename/trash/restore/delete/chmod/chown/upload/download`, `drives.*`, `apps.list/launch/open`, `windows.list/activate/minimize/close`, `clipboard.get/set`, `notify.send/stream`, `session.status/lock/unlock`.

## 4. Files

- **List**: `os.scandir` + `lstat`; sort and page on the PC (200 a page), hidden files as a switch, symlinks shown as links.
- **Search**: a cancellable job in the open folder. mercy: `fd -H -i -E .git -E node_modules -E .cache -E .venv -E __pycache__ <text> <folder>`, content with `rg`. girni has neither: `find` with the same prunes, `grep -rIl`. Do not use the indexers: localsearch on mercy has 2 files indexed, a tracker3 search on girni returned nothing.
- **Thumbnails**: (1) GNOME's cache `~/.cache/thumbnails/{normal,large}/md5(uri).png`, `uri = 'file://' + urllib.parse.quote(path, safe="/!$&'()*+,=:@")`, fresh when the PNG text `Thumb::MTime` equals the mtime; (2) else into our own cache: `ffmpeg -i F -vf "scale='min(256,iw)':-2" -frames:v 1 T.jpg` (video: `-ss 1` before `-i`), `pdftoppm -f 1 -l 1 -scale-to 256 -png -singlefile F T`; SVG as it is. Time and memory limit on each: these files are untrusted.
- **Preview**: images as bytes (shrink large ones first). PDF as page images, `pdftoppm -r 100 -f N -l N -png`. Text and code: first or last 256 KB, binary when there is a NUL byte. MP4/H.264 as it is; else `ffmpeg -ss T -i F -vf scale=-2:480 -c:v h264_nvenc -b:v 900k -c:a aac -movflags +frag_keyframe+empty_moov+default_base_moof -f mp4 pipe:1`. Office files: `soffice -env:UserInstallation=file:///<cache>/lo --headless --convert-to pdf --outdir <cache> F`, then as PDF.
- **Edit text**: read returns a sha256; save refuses if the file changed, resolves symlinks (`realpath`), writes a temp file beside it, restores mode and owner, `fsync`, `os.replace`. Keep CRLF; refuse binary and very large files.
- **Copy, move, rename**: never overwrite silently (check first, offer "name (2)"); `cp -a` / `mv` as jobs with progress and cancel (kill the process group). Across drives a move is a copy plus delete.
- **Trash**: `gio trash -- <path>`; `gio trash --list` prints `trash:///name<TAB>original path`; `gio trash --restore trash:///name` (list and restore need the session bus; both PCs have these options). /tmp on mercy (tmpfs) and other system mounts refuse: offer "delete for good" behind a second confirmation. `sudo gio trash` should put root's files into root's trash (not tried).
- **Folder as zip**: `zipfile.ZipFile(stream, 'w', ZIP_DEFLATED, compresslevel=1)` writes straight into the transfer, no temp file. Skip symlinks and special files; a non-UTF-8 name raises, so skip and report it.
- **Permissions and root**: show mode, owner, group; change through the root helper. Recursive delete, chmod, chown only after typing the folder name, with `chown -h`, never following links. Helper call: JSON (or upload bytes) on stdin of `SUDO_ASKPASS=$HOME/.claude/scripts/sudo-askpass.sh sudo -A /usr/bin/python3 -I filehelper.py`.
- **Drives**: `lsblk -J -b -o NAME,PATH,TYPE,SIZE,FSTYPE,LABEL,MOUNTPOINTS,RM,HOTPLUG,TRAN,MODEL`, `shutil.disk_usage`; `sudo udisksctl mount|unmount|power-off -b /dev/X` (a service is not an active session, so polkit would ask a password).
- **Use by folder**: read `du -x -B1 --max-depth=1 <folder>` line by line (lines arrive as each child finishes, also with mercy's uutils du), with cancel and a cached result. mercy's home: 10.7 million files, 132 s. Root for unreadable parts.

### Transfers and limits

| Way | Phone to PC | PC to phone |
|---|---|---|
| Telegram chat (cloud Bot API, source core.telegram.org) | 20 MB (`getFile`) | 50 MB as document, 10 MB as photo |
| Mini App through the relay | any size, chunks of 256 KB | see below |

- Chat: ask for "send as file" (photos are compressed). `await (await doc.get_file()).download_to_drive(path)`; `reply_document(path, write_timeout=600)` (the library's media write default is 20 s). `bot.py` handles only text today: add a handler for documents, photos, video, audio.
- Mini App upload: `<input type=file>`, offsets and sha256, `.part` then rename, check free space first, resume from the `.part` size.
- Mini App download of large files: `Telegram.WebApp.downloadFile({url, file_name})` needs an HTTPS URL answering with `Content-Disposition: attachment` and `Access-Control-Allow-Origin: https://web.telegram.org`. The native downloader cannot decrypt, so the relay would see the bytes. Proposal: up to 50 MB "send to chat"; larger through a one-time short-lived relay URL if he accepts that.
- Not recommended: a local Bot API server (2000 MB up, no download limit): needs `api_id`/`api_hash` from him, `logOut` from the cloud (10 minutes before going back), and girni's take-over would have to change.
- mercy to girni from the chat: `pcs.shell` is text only; add a binary pipe (`ssh girni 'cat > f.part'`). 50 MB took 8 s over mercy's Wi-Fi.

## 5. Programs and windows

**List** (helper, with the session's XDG_DATA_DIRS): `Gio.AppInfo.get_all()` filtered by `should_show()`. Without XDG_DATA_DIRS the snaps are missing (64 instead of 75 on mercy, 79 instead of 82 on girni). Flatpak is not installed. Icons, without a display: `t = Gtk.IconTheme.new(); t.set_custom_theme('Yaru'); t.lookup_icon(name, 128, 0).get_filename()` (GTK 3); absolute icon paths as they are; serve PNG and SVG unchanged.

**Start and open** (for a file or web address: `gio`, `open`, `<path|url>`):

```
env = dict(v.split('=', 1) for v in json.loads(out)['data']) | {'XDG_RUNTIME_DIR': f'/run/user/{os.getuid()}'}
subprocess.run(['systemd-run', '--user', '--scope', '--collect', '--quiet', '--slice=app.slice', f'--unit=app-tgbot-{id}-{n}',
                '--', 'gio', 'launch', desktop_file, *files], env=env, stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL)
```

`env=` replaces the bot's environment. Use the same `env` for every desktop helper.

**Windows on mercy**: `Introspect.GetWindows` and `Shell.FocusApp` answer "Access denied". Extension in `~/.local/share/gnome-shell/extensions/virtual-pc@docketrun/`, `metadata.json` with `"shell-version": ["50"]` and `"session-modes": ["user", "unlock-dialog"]`. The tested calls:

```
export:    this._dbus = Gio.DBusExportedObject.wrapJSObject(IFACE, this); this._dbus.export(Gio.DBus.session, PATH);
           Gio.DBus.session.own_name('in.docketrun.Pc1', Gio.BusNameOwnerFlags.NONE, null, null)
list:      global.display.get_tab_list(Meta.TabList.NORMAL_ALL, null)     // most recently used first
fields:    w.get_id(), get_title(), Shell.WindowTracker.get_default().get_window_app(w)?.get_id(), get_pid(), get_monitor(), has_focus(), minimized
act:       Main.activateWindow(w)   w.minimize()   w.delete(global.get_current_time())
clipboard: St.Clipboard.get_default().get_text(St.ClipboardType.CLIPBOARD, cb) / set_text(type, text)
client:    busctl --user --json=short call in.docketrun.Pc1 /in/docketrun/Pc1 in.docketrun.Pc1 Windows
```

Enable by adding the uuid to `org.gnome.shell enabled-extensions`, then reboot once (the PC logs in by itself at boot) or log out and in. Images in the clipboard: `get_content`, `set_content('image/png', bytes)` exist (not exercised).

**Windows on girni** (helper with DISPLAY and XAUTHORITY):

```
Wnck.set_client_type(Wnck.ClientType.PAGER); s = Wnck.Screen.get_default(); s.force_update()
[w for w in s.get_windows() if w.get_window_type() == Wnck.WindowType.NORMAL]  # get_xid, get_name, get_pid, get_icon, is_active, is_minimized
t = GdkX11.x11_get_server_time(Gdk.get_default_root_window()); w.activate(t); w.close(t); w.minimize()
# then run Gtk.main_iteration_do for 0.4 s, or the request is not sent
```

Close asks the app, which may show "save?": list again and tell him to open the screen. Force quit (SIGTERM to the pid) only after a confirmation. After starting an app, activate its window through this list: whether GNOME raises it by itself was not tested.

## 6. Clipboard, notifications, lock

**Clipboard.** mercy: extension `GetClipboard`/`SetClipboard`. Mutter has no data-control protocol, so `wl-copy` and `wl-paste` need keyboard focus: they hang while the overview is open or the screen is locked. Fallback without the extension: `busctl --user set-property org.gnome.Shell /org/gnome/Shell org.gnome.Shell OverviewActive b false`, then `timeout 3 wl-copy`. While the live screen runs, its Mutter RemoteDesktop session can carry the clipboard too (`EnableClipboard`, `SelectionOwnerChanged`, `SelectionRead`, `SetSelection`, `SelectionTransfer` to `SelectionWrite`/`SelectionWriteDone`; proven headless).
girni: a long-lived GTK 3 helper takes `set` requests and keeps owning the selection; read with `Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text()`. There is no clipboard manager, so content set by a process that exits is gone (proven). Both: read only on request, never sync by itself. To the phone: show the text with a Copy button; from the phone: a text box he pastes into (`readTextFromClipboard` works only for attachment-menu launches).

**Send**: `notify-send -a Telegram "title" "text"` with DBUS_SESSION_BUS_ADDRESS.

**Read and forward**: one long-running process, off by default, with a filter per app:

```
busctl --user monitor --json=short \
  --match "type='method_call',interface='org.freedesktop.Notifications',member='Notify'" \
  --match "type='method_call',interface='org.gtk.Notifications',member='AddNotification'"
# Notify payload.data = [app, replaces_id, icon, summary, body, actions, hints, expire]
# AddNotification payload.data = [app_id, id, {"title": {...}, "body": {...}}]
```

Drop every `Notify` whose hints contain `x-shell-sender-pid`: GNOME's notification service (both PCs) forwards each one to the shell, so it appears twice.

**Lock and unlock** (not executed):

```
S=$(loginctl show-user $USER -p Display --value)
loginctl lock-session $S        loginctl unlock-session $S
loginctl show-session $S -p LockedHint
```

No sudo: logind lets the session's own user do it (systemd v249 and v259 `bus_session_method_lock`). GNOME 42 and 50 answer `Unlock` with `deactivate(false)` in `screenShield.js`: no password is asked. `org.gnome.ScreenSaver SetActive false` does the same (proven headless). Put unlock behind the PIN. mercy does not lock by itself today (`lock-enabled false`, `idle-delay 0`).

## 7. Trials (shortened output)

```
# mercy, headless: env -i HOME=$T/home XDG_RUNTIME_DIR=$T/rt XDG_{CONFIG,DATA,CACHE}_HOME=... XDG_SESSION_ID=a8none \
#   dbus-run-session -- bash inner.sh   (gnome-shell --headless --virtual-monitor 1280x720 --mode=<no agents>)
wayland-info            -> wl_data_device_manager, primary selection, xdg_activation; no data-control
Introspect.GetWindows   -> Call failed: Access denied      (same on both real sessions)
ext Windows/Activate/Minimize/Close on two test windows -> all as expected
overview open           -> wl-copy rc=124, wl-paste rc=124 (6 s timeout)
overview closed         -> wl-copy rc=0 41ms, wl-paste rc=0, focus back on the window
locked                  -> wl-copy rc=124; ext Set/Get works; SetActive false -> unlocked
copy, lock, unlock      -> clipboard empty (screenShield.lock clears it, 42 and 50)
monitor                 -> Notify twice (second has x-shell-sender-pid), AddNotification once
RemoteDesktop clipboard -> SelectionRead got b'a8-win'; after SetSelection wl-paste -> b'a8-from-mutter-rd'
wl-copy -t image/png    -> round trip identical
gio trash, --list, --restore -> file back
Wnck on Xwayland        -> list, activate, minimize, close worked
# mercy, real user manager
systemd-run --user -- gio launch probe.desktop        -> program killed with the unit, no output
systemd-run --user --scope -- gio launch ...          -> survives, no DISPLAY
systemd-run --user --scope --setenv=... -- gio launch -> survives with display
A8_FAKE_SECRET=leaks systemd-run --user --scope -- sh -c 'echo $A8_FAKE_SECRET' -> leaks
env=<user manager environment> + systemd-run --user --scope -> program sees DISPLAY, WAYLAND_DISPLAY, USER, LANG
same call, stdout=PIPE vs DEVNULL                     -> returns after 3.0 s vs 0.0 s
printf '{...}' | sudo -A /usr/bin/python3 -I -c ...   -> uid 0, 25 ms; 1 MB binary stdin unchanged
gio trash <file on /tmp>  -> "Trashing on system internal mounts is not supported"
find ~ 76 s;  fd -u ~ 9 s;  fd with the excludes 1.7 s (warm);  clip.mkv HEVC 5 s -> H.264 0.46 s
# girni, queries only
python3 - count < wnck.py   -> normal windows: 8 workspaces: 2 ... with pid: 8 with icon: 8
CLIPBOARD_MANAGER owner     -> 0x0;  own test selection: read while owner lives, None after
scope from a bare env + --setenv -> DISPLAY=:0, window list reachable
```

Tested extension and scripts (scratch, a reboot removes them): `/tmp/claude-1000/s/913393529009/scratchpad/t/`.

## 8. Traps

1. A plain `systemd-run --user` unit kills the started program when `gio` exits.
2. `--scope` hands the caller's environment on: without `env=` every started app gets the bot token.
3. With `stdout=PIPE` the launch call waits until the app closes. Use DEVNULL.
4. `wl-copy` hangs in the overview, and GNOME opens in the overview at login (seen headless; `disable-overview-on-startup` is false on mercy).
5. Locking the screen empties the clipboard (both versions).
6. Each notification is seen twice on the monitor.
7. A GNOME upgrade turns the extension off until `shell-version` is updated; a new extension loads only at login.
8. Without XDG_DATA_DIRS snap apps disappear from the list.
9. Python's `as_uri()` is not GLib's escaping, so thumbnail names do not match; use the `quote` call above.
10. mercy runs sudo-rs and uutils `du`/`date`, girni GNU: test root and shell calls on both.

## 9. Impossible, or not as he may expect

- No list or switching of Wayland windows on mercy without the extension (keyboard through the live screen only).
- No apps, windows, clipboard or notifications while nobody is logged in to the desktop.
- No files over 20 MB up or 50 MB down through the chat.
- No large download that is both native and hidden from the relay.
- The monitor sees only notifications that arrive while it runs.

## 10. To install

- mercy: the extension (our own files, no package) and one logout or reboot.
- girni: nothing. Optional `fd-find` and `ripgrep` for faster search.

## 11. For other parts

- Screen: GNOME starts in the overview; `OverviewActive` can be set by any session program; its RemoteDesktop session can serve the clipboard; a headless seat has no keyboard until virtual input exists.
- Relay: small chunks with back-pressure; an HTTPS download route with the two headers and a one-time token; video in the Mini App needs MSE or a whole blob (not tested on a phone).
- Security: the root helper is a user-writable file run with sudo, and the password is readable by that user; the file browser reaches `.env` files and keys (PIN for those?); any session program can call the extension; desktop unlock needs no password and is missing from a10's level table (add it behind the PIN); starting a `.desktop` file runs code.
- Bot: document handler, upload timeout, binary ssh pipe, clean environment.

## 12. Open points, not tested

- The extension on mercy's real session; activate and close on girni's real windows (colleagues' desktop).
- A real app window started from the phone, and whether it comes to the front.
- Starting a snap from a system service on girni: a hook refused preparing the script there (`chmod` on another machine). On mercy `firefox --version` ran from a transient system service.
- Downloads, `<input type=file>` and video in the Telegram webviews (phone, Desktop, Web).
- One of my queries wrote `/tmp/null` on girni through a typing error; I removed it.
