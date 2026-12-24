# A6: Settings inventory of mercy and girni (23 December 2026)

mercy: GNOME Shell 50.1, Settings 50.3, Wayland. girni: GNOME Shell 42.9, Settings **41.7** (not 42), X11. The switch list comes from the `.ui` files inside
both Settings binaries and from Ubuntu's source packages; gsettings keys were dumped on both PCs. Nothing was changed: the only "writes" were
verify-only display calls and writes into GSettings' in-memory backend.

## Recommended way
1. Run the PC agent as a systemd **user** service of the desktop user (linger is on for both). `pkcheck` authorises a user service for reboot, suspend, time,
   host name, locale, power profile and NetworkManager. `claude-rc-bot.service` (system service) is refused or challenged for reboot, suspend, NTP, power
   profile and network, an ssh shell on girni for reboot, NTP and network. The user manager also holds `DISPLAY`, `XAUTHORITY` and `WAYLAND_DISPLAY`.
2. Keep one registry on the PC (`id, panel, label, kind, backend, risk, root`). The Mini App sends an id and a value, never a schema, key or command.
3. Read and write gsettings in one helper run by `/usr/bin/python3` (`gi` on both): 832 keys on mercy and 675 on girni read in 3 ms, process 50 ms.
```python
src = Gio.SettingsSchemaSource.get_default()
schema = src.lookup(schema_id, True)        # never Gio.Settings.new(): an unknown schema kills the process (exit 134)
if not schema or not schema.has_key(key): return "absent"                  # hides what a PC does not have
st = Gio.Settings.new_full(schema, None, path)                             # path only for relocatable schemas
spec = schema.get_key(key); value = GLib.Variant.parse(spec.get_value_type(), text, None, None)
if not spec.range_check(value): return "rejected"                          # enum names and ranges differ per version
st.set_value(key, value); Gio.Settings.sync()                              # sync before the helper exits
```
Run on both with `GSETTINGS_BACKEND=memory`: double, enum, string array, tuple array, uint32 and relocatable writes worked, bad values were refused.
4. Displays go through `org.gnome.Mutter.DisplayConfig` at `/org/gnome/Mutter/DisplayConfig` on the session bus, on both PCs.
```
GetCurrentState() -> serial, monitors[((connector,vendor,product,serial), modes[], props)], logical[(x,y,scale,transform,primary,monitors,props)], props
ApplyMonitorsConfig(u serial, u method, a(iiduba(ssa{sv})) [(x,y,scale,transform,primary,[(connector,mode_id,{})])], a{sv})   0 verify, 1 temporary, 2 persistent
```
Sequence: read state, build the layout, method 0, method 1, start a 60 s timer; without a confirmation apply the old layout again with the new serial.
"Keep for good" is method 2, which shows "Keep these display settings?" on screen and reverts after 20 s; Enter keeps (mutter and shell source).
Method 0 was run on both with five layouts; serial and layout were the same afterwards.

## How to read the table
`x:key` means `gsettings get|set <schema> key`. di=org.gnome.desktop.interface, ds=…desktop.session, sv=…desktop.screensaver, pr=…desktop.privacy,
nt=…desktop.notifications, wm=…desktop.wm.preferences, in=…desktop.input-sources, kb/ms/tp=…desktop.peripherals.keyboard/mouse/touchpad,
ax=…desktop.a11y (axa .applications, axi .interface, axk .keyboard, axm .mouse, axz .magnifier), bg=…desktop.background, mu=org.gnome.mutter,
pw/co/mk=org.gnome.settings-daemon.plugins.power/color/media-keys, dk/dg/ta=org.gnome.shell.extensions.dash-to-dock/ding/tiling-assistant,
sp=org.gnome.desktop.search-providers, mh=…desktop.media-handling, DC=DisplayConfig above.
**Root**: no; pk = allowed to a user service, otherwise `sudo -A`; sudo = always. **PC**: MG both, M mercy, G girni, none = nothing to act on.
**Risk**: - none, C confirm, R revert after 60 s, P PIN, N do not offer. Read calls ran on both PCs unless marked (M) or (not run). No set call was run.

## Inventory

| Setting | Read (and write) | Values or set call | Root | PC | Risk |
|---|---|---|---|---|---|
| **Displays** | | | | | |
| Monitors, modes, scales, layout | `DC GetCurrentState` | read only | no | MG | - |
| Join, mirror, single, monitor on or off | logical list | mirror = several monitors in one entry; off = leave it out | no | MG | R |
| Primary display | `primary` | exactly one true (verify refused none) | no | MG | R |
| Arrangement | `x`, `y` | monitors touch, one starts at 0,0 | no | MG | R |
| Orientation | `transform` | 0 normal, 1 90°, 2 180°, 3 270°, 4-7 flipped | no | MG | R |
| Resolution and refresh rate | mode id | a listed id such as `1920x1080@60.000` | no | MG | R |
| Scale | mode's supported scales | M 1, 1.25, 1.33, 1.5, 1.67, 2; G 1, 2 (verify refused 1.25) | no | MG | R |
| Fractional scaling (41) | `mu:experimental-features` | add `x11-randr-fractional-scaling` | no | G | R |
| Scaling for legacy apps (50) | `org.gnome.mutter.wayland:xwayland-scaling-factor` | on = 0.0, off = 1.0 | no | M | - |
| Variable refresh, HDR, Adjust for TV | mode and monitor properties | M: no VRR modes, colour modes [0,2]; no underscan property | - | none | - |
| Night light on | `co:night-light-enabled`; `org.gnome.SettingsDaemon.Color NightLightActive` | bool | no | MG | - |
| Night light schedule and warmth | `co:night-light-schedule-automatic`, `-from`, `-to`, `night-light-temperature` | bool; hours as decimals; 1700-4700 K | no | MG | - |
| Night light pause ("Restart filter") | same service `DisabledUntilTomorrow` | `busctl --user set-property … b true` | no | MG | - |
| Screens off now (not in Settings) | `DC PowerSaveMode` (writable) | 0 on, 3 off | no | MG | C |
| Brightness of a monitor | `org.gnome.Shell.Brightness HasBrightnessControl` (M: false) | only with `ddcutil` | i2c | none | - |
| **Colour** | | | | | |
| Profile per device, default, on/off | `colormgr get-devices` | `colormgr device-make-profile-default`, `device-set-enabled` | pk | MG | - |
| Import or add a profile; calibrate | same | `colormgr import-profile`, `device-add-profile`; calibrating needs a sensor | pk | MG | - |
| **Power** | | | | | |
| Power mode | `powerprofilesctl list`, `get` | `powerprofilesctl set …`; G has no performance | pk | MG | C |
| Dim screen | `pw:idle-dim` | bool | no | MG | - |
| Automatic screen blank and delay | `ds:idle-delay` | seconds, 0 = never | no | MG | - |
| Automatic suspend plugged in, delay | `pw:sleep-inactive-ac-type`, `-timeout` | nothing or suspend; seconds. M: suspend masked | no | MG | N on G |
| Power button behaviour | `pw:power-button-action` | nothing, suspend, hibernate, interactive | no | MG | C |
| Battery suspend, saver, percentage, charge limit; automatic brightness | `pw:sleep-inactive-battery-*`, `power-saver-profile-on-low-battery`, `ambient-enabled`, `di:show-battery-percentage`, UPower `EnableChargeThreshold` | no battery (`upower -e`), no light sensor | no | none | - |
| Lock now | `loginctl show-user $USER -p Display` | `loginctl lock-session <id>` | no | MG | C |
| Unlock | `org.gnome.ScreenSaver GetActive` | `loginctl unlock-session <id>`, asks no password | no | MG | P |
| Log out | session list | `gnome-session-quit --logout --no-prompt` (ends the desktop) | no | MG | P |
| Suspend | logind `CanSuspend` (M: no) | `systemctl suspend` | pk | G | N |
| Restart, power off | logind `CanReboot` | `systemctl reboot`, `poweroff` | pk | MG | P |
| **Multitasking** | | | | | |
| Hot corner | `di:enable-hot-corners` | bool | no | MG | - |
| Screen edges (window resize) | `mu:edge-tiling` | bool | no | MG | - |
| Reopen windows after login | `ds:save-restore` | bool | no | M | - |
| Dynamic or fixed workspaces, number | `mu:dynamic-workspaces`, `wm:num-workspaces` | bool; 1-36 | no | MG | - |
| Workspaces on primary display only | `mu:workspaces-only-on-primary` | bool | no | MG | - |
| App switching: current workspace only | `org.gnome.shell.app-switcher:current-workspace-only` | also write `dk:isolate-workspaces` | no | MG | - |
| App switching: each monitor only | `dk:isolate-monitors` | bool | no | MG | - |
| **Appearance and wallpaper** | | | | | |
| Style light or dark | `di:color-scheme` | default, prefer-dark; also `gtk-theme` Yaru or Yaru-dark | no | MG | - |
| Accent colour (50) | `di:accent-color` | blue…slate, brown; also set `gtk-theme`, `icon-theme` to the Yaru variant | no | M | - |
| Accent colour (41) | `di:gtk-theme`, `di:icon-theme` | `Yaru-<bark,blue,…,viridian>[-dark]`; G now uses Adwaita | no | G | - |
| Wallpaper | `bg:picture-uri`, `picture-uri-dark`, `picture-options` | `file://` URI; zoom, centered, scaled… | no | MG | - |
| Add picture | - | upload to `~/.local/share/backgrounds/`, then set the URI | no | MG | - |
| **Ubuntu desktop and dock** | | | | | |
| Desktop icons on or off | `gnome-extensions list --enabled` | `gnome-extensions enable\|disable ding@rastersoft.com` | no | MG | - |
| Icon size, new-icon corner, home folder | `dg:icon-size`, `start-corner`, `show-home` | tiny-large; four corners; bool | no | MG | - |
| Dock on or off | same list | `gnome-extensions enable\|disable ubuntu-dock@ubuntu.com` | no | MG | C |
| Auto-hide, panel mode | `dk:dock-fixed` (false = hides), `dk:extend-height` | bool | no | MG | - |
| Dock icon size | `dk:dash-max-icon-size` | pixels (48) | no | MG | - |
| Show dock on | `dk:multi-monitor`, `preferred-monitor-by-connector` | all, or a connector name | no | MG | - |
| Dock position | `dk:dock-position` | LEFT, BOTTOM, RIGHT | no | MG | - |
| Volumes, unmounted, network, trash | `dk:show-mounts`, `show-mounts-only-mounted`, `show-mounts-network`, `show-trash` | bool; only-mounted false = include unmounted | no | MG | - |
| Enhanced tiling, popup, tile groups | extension `tiling-assistant@ubuntu.com`, `ta:enable-tiling-popup`, `ta:disable-tile-groups` | on/off; bool | no | M | - |
| Pinned apps (not in Settings) | `org.gnome.shell:favorite-apps` | desktop ids | no | MG | - |
| **Notifications** | | | | | |
| Do not disturb | `nt:show-banners` | false = quiet | no | MG | - |
| Lock-screen notifications | `nt:show-in-lock-screen` | bool | no | MG | - |
| Program list | `nt:application-children` | read only | no | MG | - |
| Per program: on, sound, banners, content, lock screen | `nt.application:/org/gnome/desktop/notifications/application/<child>/` | `enable`, `enable-sound-alerts`, `show-banners`, `force-expanded`, `show-in-lock-screen`, `details-in-lock-screen` | no | MG | - |
| **Search** | | | | | |
| App search as a whole | `sp:disable-external` | bool | no | MG | - |
| Per program and order | `sp:disabled`, `enabled`, `sort-order` | desktop ids | no | MG | - |
| Search locations | `org.freedesktop.Tracker3.Miner.Files:index-recursive-directories`, `index-single-directories` | `$HOME`, `&DOCUMENTS`, paths | no | MG | - |
| **Online accounts** | | | | | |
| List accounts | `org.gnome.OnlineAccounts` `GetManagedObjects` (0 on both) | read only | no | MG | - |
| Per service switches (mail, calendar…) | account properties `MailDisabled`, `CalendarDisabled`… | set property (no account to try) | no | MG | C |
| Remove account | same | `org.gnome.OnlineAccounts.Account.Remove` | no | MG | P |
| Add account | - | only in a window on the PC (live screen) | - | - | - |
| **Sharing and remote** | | | | | |
| Device name | `hostnamectl --pretty` (M) | `hostnamectl set-hostname --pretty "…"` | pk | MG | C |
| File sharing, password | `org.gnome.SettingsDaemon.Sharing ListNetworks s gnome-user-share-webdav` | schema `…desktop.file-sharing` absent on both | - | none | - |
| Media sharing and folders | same with `rygel` (off) | `EnableService`, `DisableService`; `~/.config/rygel.conf` | no | MG | C |
| Desktop sharing (RDP) | `grdctl status` | `grdctl rdp enable\|disable`; `systemctl --user enable --now gnome-remote-desktop` | no | MG | P |
| Remote control or view only | `org.gnome.desktop.remote-desktop.rdp:view-only` | `grdctl rdp disable-view-only\|enable-view-only` | no | MG | P |
| Legacy VNC and its auth method (41) | `…remote-desktop.vnc:enable`, `auth-method` | `grdctl vnc enable`, `set-auth-method prompt\|password` | no | G | P |
| RDP or VNC user and password | never read them | `grdctl rdp set-credentials`, `vnc set-password`; `set-tls-cert`, `set-tls-key` | no | MG | P |
| Remote login to the login screen (50) | `systemctl is-enabled gnome-remote-desktop` | `sudo grdctl --system rdp enable` | sudo | M | P |
| Secure shell | `systemctl is-enabled ssh ssh.socket` | `sudo systemctl enable\|disable --now ssh` (M also `ssh.socket`) | sudo | MG | N on G, P on M |
| **Mouse and touchpad** | | | | | |
| Primary button | `ms:left-handed` | bool | no | MG | C |
| Pointer speed, acceleration, scroll direction | `ms:speed`, `ms:accel-profile`, `ms:natural-scroll` | -1…1; default, flat, adaptive; bool | no | MG | - |
| Touchpad on, off while typing, speed | `tp:send-events`, `disable-while-typing`, `speed` | no touchpad in `/proc/bus/input/devices` | no | none | - |
| Secondary click, tap, scroll method; pointing stick; tablet; test areas | `tp:click-method`, `tap-to-click`, `two-finger-scrolling-enabled`, `edge-scrolling-enabled`, `natural-scroll`, `…pointingstick:*` | no hardware; test areas are windows | no | none | - |
| **Keyboard** | | | | | |
| Input sources add, remove, order | `in:sources` | `[('xkb','us'),('xkb','in')]`; codes in `/usr/share/X11/xkb/rules/evdev.xml` | no | MG | C |
| Same source for all windows or per window | `in:per-window` | bool | no | MG | - |
| Alternate characters key, compose key | `in:xkb-options` | `lv3:…`, `compose:…` entries | no | MG | - |
| Login screen layout | `localectl status` | `localectl set-x11-keymap …` | pk | MG | C |
| Overview shortcut | `mu:overlay-key` | `Super`, `''` | no | MG | - |
| All shortcuts, reset all | `gsettings list-recursively` of `…wm.keybindings`, `…shell.keybindings`, `…mutter(.wayland).keybindings`, `mk` | string arrays; `gsettings reset-recursively` | no | MG | C |
| Custom shortcuts | `mk:custom-keybindings` + `mk.custom-keybinding:<path>` | `name`, `command`, `binding` (runs a command) | no | MG | P |
| Num Lock | `kb:numlock-state`, `remember-numlock-state` | bool | no | MG | - |
| **Accessibility** | | | | | |
| Always show the menu | `ax:always-show-universal-access-status` | bool | no | MG | - |
| Screen reader | `axa:screen-reader-enabled` | bool | no | MG | - |
| High contrast | `axi:high-contrast` | bool | no | MG | - |
| On/off shapes | `axi:show-status-shapes` | bool | no | M | - |
| Reduced motion, animations | `axi:reduced-motion` (M); `di:enable-animations` | no-preference, reduce; bool | no | MG | - |
| Large text, text size | `di:text-scaling-factor` | 0.5-3.0 | no | MG | R |
| Cursor size | `di:cursor-size` | 24, 32, 48, 64, 96 | no | MG | - |
| Sound keys | `axk:togglekeys-enable` | bool | no | MG | - |
| Always show scrollbars | `di:overlay-scrolling` | false = always | no | MG | - |
| Overamplification | `org.gnome.desktop.sound:allow-volume-above-100-percent` | bool | no | MG | - |
| Visual alerts, flash area | `wm:visual-bell`, `visual-bell-type` | bool; fullscreen-flash, frame-flash | no | MG | - |
| Screen keyboard | `axa:screen-keyboard-enabled` | bool | no | MG | - |
| Enable features by keyboard | `axk:enable` | bool | no | MG | - |
| Cursor blinking and speed | `di:cursor-blink`, `cursor-blink-time` | bool; 100-2500 ms | no | MG | - |
| Repeat keys, speed, delay | `kb:repeat`, `repeat-interval`, `delay` | bool; ms | no | MG | - |
| Sticky keys, two-key off, beep | `axk:stickykeys-enable`, `-two-key-off`, `-modifier-beep` | bool | no | MG | C |
| Slow keys, delay, three beeps | `axk:slowkeys-enable`, `-delay`, `-beep-press`, `-beep-accept`, `-beep-reject` | bool; ms | no | MG | C |
| Bounce keys, delay, beep | `axk:bouncekeys-enable`, `-delay`, `-beep-reject` | bool; ms | no | MG | C |
| Mouse keys | `axk:mousekeys-enable` | bool | no | MG | - |
| Locate pointer | `di:locate-pointer` | bool | no | MG | - |
| Activate windows on hover | `wm:focus-mode` | click, sloppy | no | MG | - |
| Double-click delay | `ms:double-click` | ms | no | MG | - |
| Simulated secondary click | `axm:secondary-click-enabled`, `-time` | bool; seconds | no | MG | - |
| Hover click | `axm:dwell-click-enabled`, `dwell-time`, `dwell-threshold` | bool; seconds; pixels | no | MG | R |
| Zoom and factor | `axa:screen-magnifier-enabled`, `axz:mag-factor` | bool; 0.1-32 | no | MG | R |
| Magnifier view, follow, edges | `axz:screen-position`, `lens-mode`, `mouse-tracking`, `focus-tracking`, `scroll-at-edges` | enums from the schema | no | MG | - |
| Crosshairs | `axz:show-cross-hairs`, `cross-hairs-clip`, `-thickness`, `-length`, `-color`, `-opacity` | bool, number, colour | no | MG | - |
| Colour filters | `axz:invert-lightness`, `brightness-red/green/blue`, `contrast-red/green/blue`, `color-saturation` | numbers | no | MG | - |
| **Privacy and security** (blank delay and lock-screen notifications are above) | | | | | |
| Automatic screen lock and delay | `sv:lock-enabled`, `lock-delay` | M off, G on | no | MG | P |
| Lock screen on suspend | `sv:ubuntu-lock-on-suspend` | bool | no | MG | - |
| Forbid new USB devices | `pr:usb-protection`, `usb-protection-level` | `usbguard` inactive: no effect | no | none | - |
| Restrict viewing angle | `pr:privacy-screen` | no hardware | no | none | - |
| Location and permitted apps | `org.gnome.system.location:enabled`; store `location` | bool (M on, G off) | no | MG | C |
| Camera access and permitted apps | `pr:disable-camera`; store `devices` id `camera` | binds portal apps only | no | MG | C |
| Microphone (portal apps) | `pr:disable-microphone`; store `devices` id `microphone` | same limit | no | MG | C |
| File history and duration | `pr:remember-recent-files`, `recent-files-max-age` | days, -1 forever | no | MG | - |
| Clear history | `~/.local/share/recently-used.xbel` | empty the list | no | MG | C |
| Auto-empty trash, temp files, period | `pr:remove-old-trash-files`, `remove-old-temp-files`, `old-files-age` | bool, days | no | MG | C |
| Empty trash, delete temp files now | `gio trash --list` | `…SettingsDaemon.Housekeeping EmptyTrash`, `RemoveTempFiles` | no | MG | C |
| Send error reports (never, ask, auto) | `pr:report-technical-problems`; `com.ubuntu.WhoopsiePreferences` (system bus) | `SetReportCrashes`, `SetAutomaticallyReportCrashes` | pk | MG | C |
| Monthly and upgrade system reports | `ubuntu-insights consent` (M) | `ubuntu-insights consent -s true\|false` | no | M | C |
| Connectivity checking | NetworkManager `ConnectivityCheckEnabled` | set property | pk | MG | - |
| Device security, Security Center | `fwupdmgr security` (M: HSI 1) | read only; Security Center is an app | no | M | - |
| Thunderbolt direct access | `boltctl list` | no devices | - | none | - |
| Screen time recording, limit, grey | `org.gnome.desktop.screen-time-limits:history-enabled`, `daily-limit-enabled`, `daily-limit-seconds`, `grayscale` | bool; seconds | no | M | - |
| Eyesight and movement reminders | `…desktop.break-reminders:selected-breaks`; `.movement:interval-seconds`, `duration-seconds`; `:play-sound` | `['eyesight','movement']` | no | M | - |
| **Apps** (per program Search and Notifications are above) | | | | | |
| Program list, open | `Gio.AppInfo.get_all()` (149 M, 203 G) | `gio launch <file.desktop>` | no | MG | C |
| Details, find in Software | - | windows; installing belongs to apt and snap | - | - | - |
| Run in background, screenshots, wallpaper, inhibit shortcuts | `org.freedesktop.impl.portal.PermissionStore Lookup` (M): `background`, `screenshot`, `wallpaper`, `gnome` | `SetPermission(sbssas)` with `yes`/`no` | no | MG | C |
| Autostart (switch only on 50) | `~/.config/autostart`, `/etc/xdg/autostart` | user copy of the file; `Hidden=true` = off | no | MG | C |
| Global shortcuts | `…settings-daemon.global-shortcuts:applications` | remove the entry | no | M | - |
| Required permissions of snaps | `snap connections <app>` (M) | `sudo snap connect\|disconnect` (25 snaps M, 17 G) | sudo | MG | P |
| File and link types, reset | `gio mime <type>` | `gio mime <type> <app.desktop>`; reset edits `~/.config/mimeapps.list` | no | MG | C |
| Storage, clear cache | `du` of the program's folders (not run) | delete its cache folder | no | MG | C |
| Default web, mail, calendar, music, video, photos, calls, SMS | `xdg-mime query default <type>` | `gio mime` per type; web `xdg-settings set default-web-browser` | no | MG | C |
| Removable media: never autostart | `mh:autorun-never` | M true, G false | no | MG | - |
| CD, DVD, music, photos, software, other | `mh:autorun-x-content-start-app`, `-ignore`, `-open-folder` | content types | no | MG | - |
| **System: region, date, time** | | | | | |
| Your language | Accounts `User1000 Language` | `SetLanguage`; next login | no | MG | C |
| Your formats | `org.gnome.system.locale:region`; Accounts `FormatsLocale` | gsettings and `SetFormatsLocale` | no | MG | - |
| Login screen language and formats | `localectl status` | `localectl set-locale LANG=…` | pk | MG | C |
| Installed languages | `locale -a` | `sudo apt install language-pack-…` | sudo | MG | C |
| Automatic date and time | `timedatectl show -p NTP` | `timedatectl set-ntp true\|false` | pk | MG | C |
| Set date and time | `timedatectl` | `timedatectl set-time "YYYY-MM-DD hh:mm:ss"` (NTP off) | pk | MG | N on G |
| Automatic time zone | `org.gnome.desktop.datetime:automatic-timezone` | bool | no | MG | N on G |
| Time zone | `timedatectl show -p Timezone` (Asia/Kolkata both) | `timedatectl set-timezone` (owner: never on servers) | pk | MG | N on G |
| 24 h or AM/PM | `di:clock-format`, `org.gtk.Settings.FileChooser:clock-format` | 24h, 12h | no | MG | - |
| First day of week | `org.gnome.desktop.calendar:week-start-day` | default, monday… | no | M | - |
| Week day, date, seconds, week numbers | `di:clock-show-weekday`, `-date`, `-seconds`; `…desktop.calendar:show-weekdate` | bool | no | MG | - |
| **System: users** (`org.freedesktop.Accounts`) | | | | | |
| User list | `ListCachedUsers` (M 1, G 2) | read only | no | MG | - |
| Add user, enterprise login | - | `CreateUser`; enterprise needs domain logins | sudo | MG | P |
| Remove user and files | - | `DeleteUser(uid, true)` | sudo | MG | P |
| Administrator | `AccountType` (1 = yes) | `SetAccountType`; never for the agent's user | sudo | MG | P |
| Name, picture, language of a user | `RealName`, `IconFile` (not run) | `SetRealName`, `SetIconFile` | own: no | MG | - |
| Password, set at next login | - | `SetPassword`, `SetPasswordMode` | sudo | MG | N for the desktop user |
| Automatic login | `AutomaticLogin` (true on both) | `SetAutomaticLogin` (off = no desktop after a reboot) | sudo | MG | P |
| Fingerprint, parental controls | `fprintd-list` (no device) | parental controls are a window | - | none | - |
| **System: about and updates** | | | | | |
| About: OS, hardware, CPU, memory, disk, GNOME, window system, kernel, firmware, graphics | `/etc/os-release`, `lscpu`, `free`, `lsblk`, `gnome-shell --version`, `uname -r`, `lspci`, `/sys/class/dmi/id/bios_version` | read only | no | MG | - |
| Updates waiting | `apt list --upgradable` (M 147, G 171); `snap refresh --list`, `fwupdmgr get-updates` (not run) | `sudo apt-get update && sudo apt-get upgrade`, `snap refresh`, `fwupdmgr update` | sudo | MG | P |
| Automatic updates | `/etc/apt/apt.conf.d/20auto-upgrades` (1, 1), `/etc/update-manager/release-upgrades` (lts), `snap refresh --time` (M) | edit as root | sudo | MG | C |
| **Listed only** (other helpers or no hardware): Wi-Fi, Network, Bluetooth, Sound, Printers; WWAN, Wacom | | | | | |

In short: `gnome-control-center --list` gives 24 panels on mercy, 33 on girni. Only mercy: accent colour, wellbeing, tiling assistant, autostart switch, remote login, performance mode.
Only girni: fractional-scaling switch, VNC, possible suspend. Mutter's monitor names: mercy HDMI-3, DP-4 (primary), HDMI-2 from left; girni DP-3 (primary), VGA-4-1 connected but off.

## Traps
1. `Gio.Settings.new` on an unknown schema aborts the process; a missing key does too. Look up first.
2. Outside the session set `XDG_RUNTIME_DIR` and `DBUS_SESSION_BUS_ADDRESS` (X11 also `DISPLAY=:0`, `XAUTHORITY=/run/user/1000/gdm/Xauthority`).
3. Some switches write several places: accent colour (three keys), SSH (service, on mercy also socket), app switching (shell and dock), autostart (file).
4. Connector names change (girni's monitor is DP-3 now, DP-2 in the facts file): store monitors by vendor, product and serial.
5. A display call needs the current serial, else "configuration is based on stale information".
6. girni's X screen is 2944x1080 but shows 1920x1080. Use `xrandr --current`; a plain `xrandr` probes the hardware again.
7. GNOME Shell (both versions) blocks Mutter remote desktop and screencast while the screen is locked (source). Unlock first.
8. `loginctl unlock-session` and ScreenSaver `SetActive(false)` open the lock without a password (source), so both need the PIN.
9. SSH off on girni cuts mercy's way to it. A new password for the desktop user breaks `sudo -A`, which uses a stored one.

## Impossible from outside
- Windows only (use the live screen): add online account, colour calibration, enterprise login, parental controls, GNOME Software, test areas.
- Waking mercy after power off (Wi-Fi only). Suspend on mercy (`suspend.target` masked, `CanSuspend` = no).
- HDR, variable refresh, Adjust for TV, monitor brightness today; blocking camera or mic for programs that bypass the portal; BIOS settings (only reboot into setup).

## To install
Nothing for the table. Optional: `ddcutil` on both for brightness, contrast and input over DDC/CI (`/dev/i2c-*` exists; needs group `i2c` or root).
`gnome-user-share` and `usbguard` only if file sharing or USB protection are wanted.

## For the other parts
- Screen and input: capture girni's monitor rectangle, not the whole X screen; layout is logical on mercy (`layout-mode` 1), physical on girni (2). mercy has AnyDesk, RustDesk.
- Architecture: user service, not the system bot and not ssh, for polkit actions. Both PCs log in automatically, so the desktop returns after a reboot.
- Network and Bluetooth: girni has no Bluetooth adapter (`/sys/class/bluetooth` empty, against the facts file). mercy also listens with `ssh.socket`.
- Power: girni has `/dev/ipmi0` and a BMC keyboard; check whether its BMC can switch it on from outside.
- Sound: Settings also holds `org.gnome.shell.ubuntu:startup-sound` (M) and the overamplification key above.

## Open points
- No set call, lock, unlock, power action or install was run. Set calls come from `--help`, D-Bus introspection, Settings source or standard use.
- A hook refused two reads on girni, so they were not run there: `hostnamectl chassis` and `snap refresh --time`. The main session would need the
  owner's word for them; nothing in the build depends on them.
- Untested: whether GDM logs in again after a log-out, and every account property of Online Accounts (no account exists).
