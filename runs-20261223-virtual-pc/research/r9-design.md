# R9. Look and feel of the virtual PC on a phone and in a desktop window (researched 23 December 2026)
Marks: [doc] official page; [src] client or library source read; [run] command on mercy; [mine] my design or conclusion, not tried in Telegram.

## 1. Answer
One responsive app with its own direction, **Signal Box**. The two PCs are two lines that never look alike (iris circle **M**, saffron
square **G**), controls keep Telegram's shape, live values are segmented meters, and a change that can cut the line is a countdown on
Telegram's own bottom buttons. A start screen shows both PCs with quick switches; each PC has five tabs and a search button, so every
common action is one or two taps [mine]. Layout follows the width of the app box, never the platform, because Desktop and Web open narrow
and can be resized or made full screen [src]. Desktop's default light theme fails 4.5:1, so text colours must be computed [src, run].
Telegram's design rules [doc]: mobile first; controls mimic Telegram's own; 60 fps; labels on inputs and images; follow the theme colours;
respect both safe areas; cut animations and effects on weak Android phones.

## 2. Direction, and what was borrowed
Three candidates [mine]. **A, Signal Box** (railway): each line has its colour and letter, every lever is labelled, dangerous levers are
interlocked, a thrown lever that is not confirmed springs back. B, datasheet (monospace, hairlines): reads as one more terminal, small
targets, weak identity. C, glass control centre after iOS 26: blur costs frames on weak phones and lowers contrast. A wins because the
worst mistakes here are acting on the wrong PC and cutting the line that controls it. It shapes identity, confirming and countdown;
there is no skeuomorphic decoration.

| Source | Taken |
|---|---|
| iOS Settings (Apple HIG); Android (AOSP rules) | search at the bottom; Cancel as safe default; values on rows; 10-15 items a screen; path in results |
| GNOME 50 and HIG; Home Assistant | one control per row; reduced motion; standard keys; one quick search with category chips, Ctrl/Cmd K |
| Apple Home, Apple Remote Desktop | status and favourites first; tile icon acts; several screens watched from one place |
| Synology, Unraid; Termius | monitoring as its own place; one control panel; key row above keyboard, long-press drag for arrows, pinch text |
| Raycast, Linear; Windows App | one command field ranked by use; user-pinned bottom bar; touch or mouse-pointer mode with a connection bar |

## 3. Tokens [mine; contrast run]
| Token | Value |
|---|---|
| Neutrals | Telegram theme only: page `secondary_bg_color`, section `section_bg_color`, text, hint, separator, header, bottom bar |
| Line M (mercy) | fill `#5B4BD6` with white text (6.1:1); text and rail `#5141C4` on light, `#A99BFF` on dark |
| Line G (girni) | fill `#F29A1F` with `#1F1400` text (8.1:1); text `#9A5300` and rail `#B36200` on light, `#FFB454` on dark |
| Danger | theme `destructive_text_color`, contrast-corrected, always with icon, stripes and words. No amber warnings: amber is girni |
| Status | lamp: filled disc in the line colour = online, hollow ring = offline, half = connecting. No green and red dots |
| UI type | Atkinson Hyperlegible Next (variable 200-800, OFL): name 22/700, row 16/400, note 13/400, tile value 24/700 `tabular-nums` |
| Other type | Atkinson Hyperlegible Mono for IPs, paths, IDs; Cascadia Mono for the terminal (box drawing, blocks, braille) |
| Shape, icons | radius 12 (sheets 16), rail 4 px, rows 48-56 px, targets 44 px or more; Tabler 3.61.0 (MIT), filled variant = "on" |
| Meter | 20 ticks in the line colour, above 90 % in the danger colour, number always written; 60 s sparkline for network; no donuts |

Atkinson because its makers design it to keep 1, I, l and O, 0 apart, which matters for IPs, device names and UUIDs on a small screen.

## 4. Telling the two PCs apart, on every screen [mine]
- Roundel with shape, letter and colour, plus the name; colour is never the only signal.
- Header in the app: roundel, name, place ("home desktop", "office server, shared"), state; the other roundel on the right switches in one tap.
- Telegram's header is tinted: `setHeaderColor(mix(theme header, line, 14 % light, 24 % dark))`; its title stays above 10:1 [run].
- mercy is always first and left. A button that acts carries the name ("Restart girni") and the line colour.
- Screen and terminal keep a 3 px frame in the line colour and a name chip, also full screen. In the browser door `document.title` names the PC.

## 5. Map of screens [mine]
```
Start (menu button)  both PC cards · search both · Activity (audit, jobs, PC notifications) · Lock all · This app (devices, PIN, haptics, keys)
PC (a card's button sends ?pc=, which only picks the screen)
  Overview   verdict line · quick switches · live tiles · Claude sessions and projects
  Screen     monitor picker · live view · touch or touchpad · keys · clipboard · sound · windows and programs
  Terminal   sessions · new here (folder picker with recents) · user or root · key row · snippets
  Files      places · folder · search in folder · upload · send to chat · drives · trash
  Settings   Network  Wi-Fi, cable, IP and DNS, VPN, hotspot, proxy, firewall, ports, speed test
             Devices  Bluetooth, sound, displays, printers, cameras, mouse, keyboard
             System   power, processes, services, containers, apps, updates, storage, logs, users, date, region, about
             Desktop  appearance, dock, notifications, multitasking, accessibility, privacy, sharing, online accounts
             Work     Claude Code (projects, resume, account), GitHub, Face Guard (mercy)
  Search     round button beside the tabs, on every tab
```
Taps from Start: screen, terminal, files, any quick switch, CPU/RAM/network detail, Wi-Fi list 1; speed test, end a process, open a
project in Claude 2; restart 2 plus confirm and PIN; root terminal 2 plus PIN; any other setting 2 plus typing. Android's back gesture
reaches the app's `BackButton` whenever it is shown [src].

## 6. Screens [mine]
Start at 390 px; both cards and the search field are meant to fit without scrolling:
```
Your PCs                                             [activity] [lock]
┃(M) mercy                                 ● 182 ms      ┃ = 4 px rail in the line colour
┃ home desktop · unlocked 27 min
┃ CPU ▮▮▮▯▯▯▯▯ 12 %    RAM 14 of 30 GB    ↓2.1 ↑0.3 MB/s
┃ [Wi-Fi ›]  [Bluetooth ›]  [Mute]  [Lock]
┃ [ Screen ]   [ Terminal ]   [ Files ]   [⋯ power, Claude]
┃[G] girni · office server, shared · used 3 min ago      (same layout: Mute, Do not disturb, Lock…, Screens off…)
( Search both PCs )
```
PC Overview:
```
┃(M) mercy · online · unlocked 27 min                              [G]
 1 thing needs attention: 147 updates ›
 [Wi-Fi  <network> ›]        [Bluetooth  1 ›]       quick switches, two per row
 [Sound ───●── 62 %  ›]      [Night light]
 [Do not disturb]            [Power: balanced ›]
 [Screens off]               [Lock]
 CPU ▮▮▯▯ 12 %  41 °C    │  Memory 14 of 30 GB       tiles at most 88 px high, tap = detail
 GPU 3 %  VRAM 0.8 GB    │  Network ↓2.1 ↑0.3
 Disk / 61 %             │  Top: chrome 8 %, claude 3 %
 Overview   Screen   Terminal   Files   Settings     (search)
```
Wide: from a 600 px box an icon rail plus content; from 960 px three panes: 248 px sidebar (search on top, both lines with their sections),
320 px list, the rest detail. Screen view: canvas with a right inspector (monitors, keys, clipboard, quality). Terminal: session list plus
terminal, optional split mercy │ girni. Overview: 4-6 tiles per row, and "Both" puts the PCs side by side. On Desktop and Web add "Expand"
(full screen) and "Open in browser" (full key capture, one-time link, r1). Hover states, 2 px focus ring in the line colour, right click
opens a row's action list, files drop onto the Files tab.

## 7. Switches, tiles, search [mine]
- A quick switch has two targets: the body toggles, the chevron opens the panel. A settings row opens on the body and toggles on the switch.
  States: off, on, working (ring until the PC confirms), failed (old value back, reason in a toast), locked (padlock), can cut the line
  (badge "60 s"). Long press: pin, unpin, reorder.
- Frequent items first, values visible without opening, "Advanced" only when it hides 3 or more items.
- Tiles ask for data (`watch` every 3 s, study a7) only while visible: stop on `deactivated` and `visibilitychange`. On opening, draw the
  last known values greyed with their age, then replace them (opening a channel takes about 1 s by a9's estimate).
- Search: field at the bottom on phones, on top of the sidebar when wide. It covers the PC's registry (label and synonyms: reboot and
  restart; ip, dns, gateway), actions, and live names (processes, services, apps, networks, devices). A result shows its path ("Network ›
  Wi-Fi"), roundel, value and an inline switch. Order: exact, prefix, word, subsequence, then use frequency; an empty field shows recents.
  Chips: All, Settings, Actions, Apps, Files. A setting a PC lacks stays findable, greyed, with the reason.
- The registry is a small manifest and is filtered in the app on purpose; files and logs are searched on the PC.

## 8. Danger, the way back, states [mine]
| Level (a10) | Looks | Confirm |
|---|---|---|
| look | nothing | none |
| use | padlock until unlocked | unlock sheet: roundel, 6 dots, own keypad; fingerprint button on phones |
| root | shield and "root", not red | `showPopup` naming PC and effect, only when something is interrupted |
| danger, and whatever stops colleagues' work | danger colour, striped edge, list of what stops | own sheet: PC name shown, hold 1.2 s (keyboard: type the name), Cancel focused |

Texts that must be there (a7): "Restart mercy: it waits for the disk password at its own keyboard. You cannot bring it back from here."
"Restart girni: these programs stop: … The two programs in terminal windows do not start again by themselves."

Pending change (a4): "Applying…", then "Reconnecting to mercy. Goes back in 47 s" (counts on from the PC's last number), then native
buttons **Keep on mercy · 31 s** and **Go back now**, then "Kept" or "Went back, nothing changed". One per PC; other risky controls are
off meanwhile; closing question on. Where Keep cannot arrive (Wi-Fi off, no cable) offer "Off for 1, 5 or 15 min" and show "offline on
purpose, back in 4:12". The 10 s window before suspend, restart and power off uses the same bar with **Cancel**.

| State | On screen |
|---|---|
| Loading | after 150 ms a skeleton shaped like the result, values "—"; after 10 s "mercy has not answered", Retry, Use the chat |
| Offline | card greyed, hollow lamp, "offline since 01:40", last values with age, actions off. mercy: "cannot be started from here"; girni: "power on: not set up" |
| Relay down or restarting (code 1012) | banner "Reconnecting…"; after 30 s "The chat still works: /status, /lock" and a button to the chat |
| Not allowed (4001), not paired | full screen: one sentence and the one next step (the pairing code from the PC) |
| Refused by the PC | sheet "girni refused", its reason, the safer way if there is one; never a bare code |
| Nobody logged in, locked screen, no hardware | control absent, or greyed with one sentence; "Unlock girni" (PIN) when that is the remedy |
| Empty | one sentence and one button: "No terminal open." "New terminal in ~" |
| Somebody at girni | banner "A person is using girni. Input is held." and "Take over" (a2) |

## 9. One hand, theme, motion, haptics, keys [mine]
- Tabs, search and primary buttons at the bottom, sheets rise from below, nothing vital in a top corner, rows are full-width targets.
  Telegram's Back is top left: Android's gesture covers it; add a left-edge swipe for iPhone if a test shows it is missing.
- Theme: follow `themeChanged` and `colorScheme`; the browser door follows `prefers-color-scheme` with Telegram's day and night values.
- Motion: press 80 ms, switch 160, push and sheet 240, exit 180; `document.startViewTransition?.()` for push and pop; countdown linear;
  numbers never animate. Reduced motion: opacity only (with React, `<MotionConfig reducedMotion="user">`; its default is "never" [doc]).
  Android user agent with performance class `LOW`: no blur, no transitions.
- Haptics (phones): selection = PC or segment change; light = switch, key; medium = long press; heavy = hold complete;
  success, warning, error = result, change pending or reverted, refusal. A setting turns them off.
- Keys outside terminal and screen: Ctrl/Cmd K or `/` search; `1`, `2` PC; `g` then `o s t f c` tabs; arrows, Enter; Space toggles;
  Esc or Alt Left back; Shift L lock all; `?` list. Inside them every key goes to the PC: show "Keyboard goes to girni", and give
  buttons for Alt+Tab, Super, Ctrl+Alt+Del, Ctrl+W.

## 10. Exact calls [doc, src; run against a stub on Node, not in Telegram]
```js
const tg = window.Telegram?.WebApp, inTg = !!tg?.initData;          // false in the browser door at pc.docketrun.in
const at = (v) => inTg && tg.isVersionAtLeast(v);
if (inTg) { tg.ready(); tg.expand(); }
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const lum = (h) => rgb(h).map((v) => v / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  .reduce((s, c, i) => s + c * [0.2126, 0.7152, 0.0722][i], 0);
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
const mix = (a, b, t) => '#' + rgb(a).map((v, i) => Math.round(v * (1 - t) + rgb(b)[i] * t).toString(16).padStart(2, '0')).join('');
const readable = (fg, bg, text) => { for (let t = 0; t < 1; t += 0.1) { const c = mix(fg, text, t); if (ratio(c, bg) >= 4.5) return c; } return text; };
function paint(pc) {                                               // pc = { name, fill, on }
  if (!inTg) return;
  const p = tg.themeParams, bg = p.section_bg_color ?? p.bg_color, css = document.documentElement.style;
  for (const [name, c] of [['--hint', p.hint_color], ['--link', p.link_color], ['--danger', p.destructive_text_color]])
    if (c) css.setProperty(name, readable(c, bg, p.text_color));
  if (at('6.9')) tg.setHeaderColor(mix(p.header_bg_color ?? p.bg_color, pc.fill, tg.colorScheme === 'dark' ? 0.24 : 0.14));
}
let onMain = () => {}, onSecond = () => {};                        // every onClick adds a handler: register once
if (at('6.1')) { tg.MainButton.onClick(() => onMain()); tg.BackButton.onClick(() => history.back()); }
if (at('7.10')) tg.SecondaryButton.onClick(() => onSecond());
function pending(pc, secondsLeft, keep, goBack) {                  // once a second with the PC's remaining seconds
  onMain = keep; onSecond = goBack; tg.enableClosingConfirmation();
  tg.MainButton.setParams({ text: `Keep on ${pc.name} · ${secondsLeft} s`, color: pc.fill, text_color: pc.on, is_visible: true, is_active: true });
  if (at('7.10')) tg.SecondaryButton.setParams({ text: 'Go back now', position: 'left', is_visible: true });
}
const showBack = (deep) => at('6.1') && tg.BackButton[deep ? 'show' : 'hide']();
const expandWindow = () => at('8.0') && tg.requestFullscreen();    // from a click only; handle fullscreenFailed
const grabDrags = (on) => at('7.7') && tg[on ? 'disableVerticalSwipes' : 'enableVerticalSwipes']();   // screen, terminal, sliders
```
```css
.app { container-type: inline-size; height: var(--tg-viewport-stable-height, 100dvh);
  padding-top: calc(var(--tg-safe-area-inset-top, env(safe-area-inset-top)) + var(--tg-content-safe-area-inset-top, 0px));
  padding-bottom: calc(var(--tg-safe-area-inset-bottom, env(safe-area-inset-bottom)) + var(--tg-content-safe-area-inset-bottom, 0px)); }
@container (min-width: 600px) { .shell { grid-template-columns: 72px minmax(0, 1fr); } }
@container (min-width: 960px) { .shell { grid-template-columns: 248px 320px minmax(0, 1fr); } }
[data-pc="0"] { --line: #5b4bd6; }  [data-pc="1"] { --line: #f29a1f; }
```

## 11. What works on which PC
| In the design | mercy | girni | From |
|---|---|---|---|
| Wi-Fi, Bluetooth, flight mode | shown | absent, no hardware | a4 |
| Power modes | performance, balanced, saver | balanced, saver | a6 |
| Restart / power on from the app | will not return without him / impossible | stops office programs / needs the BMC login | a7 |
| Address and DNS | editable, with the way back | read only | a4 |
| "Update all" | offered with the list | list only: it would replace NVIDIA and database packages | a7 |
| Live screen | ready to control | view-only until "Take control"; one shared pointer | mine, a2 |
| Window list / Face Guard | needs a GNOME extension / shown | shown / absent | a8, repo |

Clients (r1 §5): all have Back, main, secondary and settings buttons, popups and CloudStorage; full screen too (Web A: computers only).
Desktop ignores haptics; Web A has neither haptics nor `DeviceStorage`; no computer client scans QR codes; fingerprint is phone only.

## 12. Traps
1. Telegram defaults fail 4.5:1: Desktop light hint `#999999` on white 2.85, white on `#40a7e3` 2.67, destructive `#d14e4e` 4.28 [src, run].
2. a10's policy `default-src 'none'` has no `font-src`: self-hosted fonts are blocked. Add `font-src 'self'` (and `media-src blob:` if needed).
3. Windows open small: Desktop 384×694, Web A about 420×680, Web K 480×688 [src]. The wide layout appears only after resizing or Expand.
4. `DeviceStorage` fails on Web A: keep pins and order on the PC, cache in `localStorage`, nothing secret.
5. Haptics are never the only signal.
6. Atkinson has no box drawing or arrows [run]: the terminal uses Cascadia Mono, arrows are icons.
7. Desktop treats an Escape that reaches its panel as Back when the Back button is shown, else it closes [src]: show Back off the root screen.
8. With focus outside the app, typing lands in the Telegram chat box (r1): the capture badge matters.
9. `onClick` of the bottom buttons piles up handlers [src].
10. Do not route with `location.hash`; Telegram passes launch data there [src].

## 13. Impossible
Changing Telegram's header title (no API) or the shape of its buttons and popups. Forcing landscape: `lockOrientation` only keeps the current
one. Haptics on Desktop and Web A. Capturing Alt+Tab and Super inside Telegram. Bringing mercy back after a remote restart.

## 14. To install
Nothing on either PC. In the app build: `@fontsource-variable/atkinson-hyperlegible-next` and `-mono`, `@fontsource/cascadia-mono` (5.3.1,
OFL), `@tabler/icons` or `-react` 3.61.0; if React is chosen `react` 19.3.1, `motion` 15.0.3, `vite` 8.4.5 (npm, 23 December).
App icons 192, 512, 180: draw an SVG of the two roundels and render it; no paid generation needed.

## 15. What the other parts must know
- Agent and protocol: per PC a manifest `{id, panel, label, words, kind, level, risk, absentReason}`; identity `{index, name, place,
  shared, canWake}`; pins and order stored on the PC; pending change `{id, what, seconds, cuts, can_confirm}`; job list for Activity.
- Security: add `font-src`; levels map to §8; unlock, pairing and PIN sheets use §3 and the roundel.
- Screen and terminal: frame and chip of §4, view-first on girni, capture badge, root terminal with a striped edge in the danger colour.
- Chat panel: the same markers as text, 🟣 M mercy and 🟧 G girni (circle and square, as in the app).
- Browser door (a11): same app with in-page Back and bottom buttons, install button, offline page, "New version" banner.

## 16. Open points
- Owner (defaults apply if silent): iris and saffron; girni's screen view-only first; whether "Restart mercy" is offered; BMC login for girni.
- Not tried in a real Telegram client or on his phone: iPhone back swipe, Escape on Desktop, view transitions on WebKitGTK, header tint.
- iOS 27, Android 17 and GNOME 51 exist by now; nothing here depends on iOS 26 or Android 16 behaviour.

## Sources (read 23 December 2026)
- https://core.telegram.org/bots/webapps (newest change there: Bot API 10.1, 11 June 2026); https://telegram.org/js/telegram-web-app.js?65
- github.com source: tdesktop 7.5.4 `attach_bot_webview.cpp`, `window_theme.cpp`; lib_ui `separate_panel.cpp`, `colors.palette`;
  telegram-tt `BrowserModal*`, `useWebAppFrame.ts`; tweb `browser.tsx`, `webApp.tsx`; DrKLO/Telegram `BotWebViewContainer.java`
- https://developer.apple.com/design/human-interface-guidelines/search-fields (8 June 2026), /settings, /alerts, /split-views, /playing-haptics
- https://source.android.com/docs/core/settings/settings-guidelines (9 October 2026); https://release.gnome.org/50/
- https://developer.gnome.org/hig/patterns/containers/boxed-lists.html , /hig/reference/keyboard.html
- https://www.home-assistant.io/blog/2026/02/04/release-20262/ , /dashboards/tile/
- https://support.apple.com/guide/iphone/intro-to-home-iph22d98bbca/ios , https://support.apple.com/guide/remote-desktop/
- https://kb.synology.com/en-us/DSM/help/DSM/AdminCenter/ControlPanel_desc?version=7 , https://docs.unraid.net/unraid-os/release-notes/7.2.0/
- https://docs.termius.com/terminal/mobile-terminal , https://manual.raycast.com/action-panel
- https://linear.app/changelog/2026-01-22-customize-your-navigation-in-linear-mobile
- https://learn.microsoft.com/en-us/windows-app/input-keyboard-mouse-touch-pen , https://www.brailleinstitute.org/freefont/
- fonts.google.com metadata and registry.npmjs.org for licences, glyph coverage and versions
