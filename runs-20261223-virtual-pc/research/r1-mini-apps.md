# R1. Telegram Mini Apps for the virtual PC (researched 23 December 2026)

Marks: [run] proved by a command on mercy; [src] read in a client's source; [doc] official documentation; [mine] my conclusion, not tested.

## 1. Recommendation

Build one Mini App at `https://pc.docketrun.in`. Open it from the chat's menu button and from an inline `web_app` button on each PC
card, never from a reply-keyboard button, because `initData` is then empty. Take raw pointer and keyboard events on a full-size
screen element, go full screen from a click, and draw a key bar for what a frame cannot capture (Alt+Tab, Super, Ctrl+Alt+Del, Esc).
For full keyboard capture on a computer, add an "Open in browser" mode: the same site as a top-level page or installed web app
with Keyboard Lock (Chrome and Edge only). The screen stream must not depend on WebRTC: Telegram Desktop on Linux has none.
No library upgrade is needed: the installed python-telegram-bot 21.11.1 (Bot API 8.3) has every bot-side call [run].

## 2. Versions and engines

Bot API 10.5 (22 November 2026) is the newest. The newest Mini App changes are the field `chat_join_request_query_id` (10.1,
11 June) and the rule of 10.2 (14 July, on since 20 July) that Mini App methods work only from the origin the app was opened at [doc].

| Client (version read) | `platform` | Engine and container [src] |
|---|---|---|
| Android 13.4.6 | `android` | Android System WebView (Chromium, updated by the phone) |
| iOS 13.5 source | `ios` | WKWebView of the phone's iOS |
| Desktop 7.5.4, Windows | `tdesktop` | WebView2 (Chromium, self-updating); old EdgeHTML only if WebView2 is missing |
| Desktop 7.5.4, macOS | `tdesktop` | WKWebView of the Mac |
| Desktop 7.5.4, Linux | `tdesktop` | system WebKitGTK 6.0, else 4.1, else 4.0; X11: inside Telegram; Wayland: own window |
| Web A (commit of 19 December) | `weba` | the user's browser, in an iframe |
| Web K (commit of 14 December) | `web` | the user's browser, in an iframe |

The native "Telegram for macOS" reports `macos` and was not studied. `version` is not 10.5 everywhere: Web K rewrites the server's
`tgWebAppVersion=8.0` to 9.0 [src], so web clients are handed an old number (Web A probably reports 8.0 [mine]). Gate calls with
`isVersionAtLeast`, and still expect `UNSUPPORTED`, because a version does not prove a feature.

The two PCs as the computer that does the controlling [run for what is installed; neither has Telegram Desktop]:

| | mercy (Wayland) | girni (X11) |
|---|---|---|
| Installed | Chrome 159.0.8154.58, Firefox 161.0.1, WebKitGTK 2.52.6 | Firefox 161.0, WebKitGTK 2.50.4; no Chrome |
| Telegram Web | works; Chrome can capture more keys | works; no Keyboard Lock in Firefox |
| Desktop, if installed | own window, no pointer lock, no WebRTC, H.264 needs a plugin | inside Telegram, no WebRTC [mine] |
| "Open in browser" full capture | yes, in Chrome | no |

## 3. How it is opened, and what `initData` holds [doc]

A non-empty `initData` carries `auth_date`, `hash`, `signature` and, in the ways below, `user`.

| Way of opening | Besides those | Notes |
|---|---|---|
| Menu button (`setChatMenuButton` or BotFather) | `query_id` | behaves like an inline button |
| Inline button `web_app` | `query_id` | private chats only |
| Reply-keyboard button `web_app` | `initData` is **empty** | only `sendData` (4096 bytes), which closes the app |
| Inline-mode results button | `initData` is **empty** | needs inline mode |
| Main Mini App: profile button, `t.me/<bot>?startapp=X&mode=fullscreen` | `chat_type`, `chat_instance`, `start_param` | set up in BotFather; no `query_id` |
| Direct link `t.me/<bot>/<app>?startapp=X&mode=fullscreen` | same as above | app created in BotFather |
| Attachment menu | `query_id`, `receiver` or `chat`, `start_param`, `can_send_after` | production: major advertisers only |
| Chat join request | `chat_join_request_query_id`, `chat` | not relevant |

`start_param` also arrives as the URL parameter `tgWebAppStartParam`. A `?pc=girni` in a button URL is not signed: use it to pick
the first screen, never to authorise. Check on the PC (self-test with a fake token passed [run]; not tried on real Telegram data):

```python
def check(init_data: str, bot_token: str, max_age: int) -> dict | None:   # raises ValueError on junk
    fields = dict(parse_qsl(init_data, strict_parsing=True, keep_blank_values=True))
    got = fields.pop("hash", "")
    data = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))       # "signature" stays in
    key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    want = hmac.new(key, data.encode(), hashlib.sha256).hexdigest()
    fresh = 0 <= time.time() - int(fields.get("auth_date", 0)) <= max_age
    return fields if hmac.compare_digest(want.encode(), got.encode()) and fresh else None
```

Then require a `user` whose `id` is allowed. `auth_date` is the moment of opening and does not refresh while the app stays open or
reloads, so check it once and give the app its own short session.

## 4. `window.Telegram.WebApp` by the version that brought it [doc][src]

Load `<script src="https://telegram.org/js/telegram-web-app.js?65"></script>` first in `<head>`.

| Version | Fields and methods | Events |
|---|---|---|
| 6.0 | initData, initDataUnsafe, colorScheme, themeParams, isExpanded, viewportHeight, viewportStableHeight, ready, expand, close, sendData, onEvent, offEvent, MainButton (type, text, color, textColor, isVisible, isActive, isProgressVisible; setText, onClick, show, hide, enable, disable, showProgress, hideProgress, setParams) | themeChanged, viewportChanged{isStateStable}, mainButtonClicked |
| 6.1 | version, isVersionAtLeast, headerColor, backgroundColor, setHeaderColor, setBackgroundColor, BackButton (isVisible, show, hide, onClick, offClick), HapticFeedback (impactOccurred, notificationOccurred, selectionChanged), openLink, openTelegramLink, openInvoice, MainButton.offClick | backButtonClicked, settingsButtonClicked, invoiceClosed |
| 6.2 | isClosingConfirmationEnabled, enableClosingConfirmation, disableClosingConfirmation, showPopup (1 to 3 buttons, message up to 256), showAlert, showConfirm | popupClosed |
| 6.4 | platform, openLink options, showScanQrPopup, closeScanQrPopup, readTextFromClipboard | qrTextReceived, clipboardTextReceived |
| 6.7 | switchInlineQuery | |
| 6.9 | CloudStorage (setItem, getItem, getItems, removeItem, removeItems, getKeys; 1024 keys of 4096 characters), requestWriteAccess, requestContact | writeAccessRequested, contactRequested |
| 7.0 | SettingsButton (isVisible, show, hide, onClick, offClick) | |
| 7.2 | BiometricManager (init, requestAccess, authenticate, updateBiometricToken, openSettings; isInited, isBiometricAvailable, biometricType, isAccessRequested, isAccessGranted, isBiometricTokenSaved, deviceId) | biometricManagerUpdated, biometricAuthRequested, biometricTokenUpdated |
| 7.7 | isVerticalSwipesEnabled, enableVerticalSwipes, disableVerticalSwipes | scanQrPopupClosed |
| 7.8 | shareToStory | |
| 7.10 | SecondaryButton (position), BottomButton.hasShineEffect, bottomBarColor, setBottomBarColor | secondaryButtonClicked |
| 8.0 | isActive, isFullscreen, isOrientationLocked, safeAreaInset, contentSafeAreaInset (top, bottom, left, right), requestFullscreen, exitFullscreen, lockOrientation, unlockOrientation, addToHomeScreen, checkHomeScreenStatus, downloadFile, shareMessage, setEmojiStatus, requestEmojiStatusAccess, Accelerometer, DeviceOrientation, Gyroscope (isStarted, values, start with refresh_rate 20 to 1000, stop), LocationManager (init, getLocation, openSettings, isInited, isLocationAvailable, isAccessRequested, isAccessGranted) | activated, deactivated, safeAreaChanged, contentSafeAreaChanged, fullscreenChanged, fullscreenFailed, homeScreenAdded, homeScreenChecked, accelerometer/deviceOrientation/gyroscope Started, Stopped, Changed, Failed; locationManagerUpdated, locationRequested, shareMessageSent, shareMessageFailed, emojiStatusSet, emojiStatusFailed, emojiStatusAccessRequested, fileDownloadRequested |
| 9.0 | DeviceStorage (setItem, getItem, removeItem, clear; 5 MB), SecureStorage (setItem, getItem, restoreItem, removeItem, clear; 10 items) | |
| 9.1 / 9.5 / 9.6 | hideKeyboard / BottomButton.iconCustomEmojiId / requestChat | |

`Serverless.call` exists too (Telegram's own hosting, not for us). `themeParams`: bg_color, text_color, hint_color, link_color,
button_color, button_text_color, secondary_bg_color, header_bg_color, accent_text_color, section_bg_color,
section_header_text_color, subtitle_text_color, destructive_text_color, section_separator_color, bottom_bar_bg_color. CSS variables:
`--tg-theme-*`, `--tg-color-scheme`, `--tg-viewport-height`, `--tg-viewport-stable-height`, `--tg-safe-area-inset-*`, `--tg-content-safe-area-inset-*`.

## 5. What works in which client [src: the event handlers of all five]

| Feature | Android | iOS | Desktop | Web A | Web K |
|---|---|---|---|---|---|
| requestFullscreen | yes | yes | yes | computer browsers only | yes |
| Back, main, secondary, settings buttons; popups; closing question; theme; CloudStorage; downloadFile; safe-area events | yes | yes | yes | yes | yes |
| activated / deactivated | yes | yes | never sent | yes | yes |
| Swipe switch, orientation lock, expand, hideKeyboard | yes | yes | ignored | ignored | ignored |
| Haptics | yes | yes | no | no | browser vibration |
| Biometrics | yes | yes | unavailable | unavailable | unavailable |
| SecureStorage | Keystore | Keychain | UNSUPPORTED | UNSUPPORTED | UNSUPPORTED |
| DeviceStorage | yes | yes | yes | UNSUPPORTED | yes |
| Home screen shortcut | yes | yes | unsupported | unsupported | unsupported |
| Motion sensors | yes | yes | UNSUPPORTED | UNSUPPORTED | only if the browser has them |
| Location | yes | yes | unavailable | yes | yes |
| QR scanner | yes | yes | "cannot scan" popup | "unsupported" notice | closes at once |
| readTextFromClipboard | attach-menu or allow-listed bots | same | side or attach menu bots | **yes, after a dialog** | attach-menu bots |
| requestChat | yes | yes | yes | no | no |

## 6. Mouse and keyboard on a computer (the owner's 01:44 request)

| View | How the app is hosted | Pointer lock | Keyboard Lock | WebRTC |
|---|---|---|---|---|
| Web A, Chrome | iframe; may write the clipboard and go full screen, may not read it | yes, after a click [run] | refused [run] | yes [run] |
| Web K, Chrome | iframe; the same | yes, after a click [run] | refused [run] | yes [run] |
| Desktop Windows | top-level WebView2 [src] | yes [mine] | not verified | yes [mine] |
| Desktop Linux X11 | top-level WebKitGTK [src] | allowed by default [doc] | none [run] | none [run] |
| Desktop Linux Wayland | iframe under `https://web.telegram.org` in a separate window, sandbox without `allow-pointer-lock` [src] | **no** | none [run] | none [run] |
| Desktop macOS | top-level WKWebView [src] | not verified | none [doc] | yes [mine] |

The [run] entries come from copies of the Web A and K iframe attributes in headless Chrome 159, and from WebKitGTK 2.52.6 with
default settings offscreen, not from Telegram itself. The web iframes also refuse `keyboard-map`, so send `event.code` and `event.key`.

- Ordinary keys, arrows, F-keys and most Ctrl and Alt combinations reach the app after a click in it, if it calls `preventDefault()` [mine].
- A normal Chrome window keeps Ctrl+W, T, N, Shift+W, Shift+N, Shift+T, Ctrl+Tab and Ctrl+PageUp/Down. Chromium reserves nothing in
  an installed app window and only "exit" and "fullscreen" in full screen [src: Chromium]. So Telegram Web installed as an app helps (not tried).
- Telegram leaves WebView2's own shortcuts on (F5, Ctrl+R, Ctrl+F, Ctrl+P, zoom) [src][doc]: call `preventDefault()` and make a reload harmless.
- Alt+Tab, Super and Ctrl+Alt+Del do not reach a web iframe or a Linux or Mac view (Windows Desktop unverified, assume the same).
  In full screen Esc leaves full screen.
- Full capture that is documented to work: Chrome or Edge, a top-level page, `requestFullscreen()` then `navigator.keyboard.lock()`;
  holding Esc for 2 seconds leaves [doc].
- Clipboard: `navigator.clipboard.readText()` is refused in web iframes [run] and denied in Desktop's code [src]. A paste the user
  makes (Ctrl or Cmd+V into a focused field) arrives as a `paste` event [doc; in Telegram not tried]. The web iframes allow
  `writeText()` in a click [run]; keep a visible text box as a fallback.
- Before full screen the app is small: Web A 420x680, Web K 480x688, Desktop 384x694 and resizable [src]. Full screen is required.

## 7. Exact calls (not run as a whole)

```python
await bot.set_chat_menu_button(chat_id=uid, menu_button=MenuButtonWebApp("Virtual PC", WebAppInfo("https://pc.docketrun.in/")))
InlineKeyboardButton(f"Open {pc.name}", web_app=WebAppInfo(f"https://pc.docketrun.in/?pc={pc.name}"))
```

```js
const tg = window.Telegram.WebApp, at = (v) => tg.isVersionAtLeast(v);
tg.ready(); tg.expand();
if (at('7.7')) tg.disableVerticalSwipes();                     // a drag must not close the app
if (at('6.2')) tg.enableClosingConfirmation();
startButton.addEventListener('click', () => {                  // full screen needs a user click in browsers
  if (at('8.0')) tg.requestFullscreen();
  field.focus({preventScroll: true});                          // hidden textarea: paste, phone keyboard, IME
});
const isPaste = (e) => (e.ctrlKey || e.metaKey) && e.code === 'KeyV';
for (const t of ['keydown', 'keyup']) window.addEventListener(t, (e) => {
  if (e.isComposing || e.keyCode === 229 || isPaste(e)) return; // phone and IME text; never block paste
  e.preventDefault();
  send({t, code: e.code, key: e.key, repeat: e.repeat});
}, true);
field.addEventListener('paste', (e) => { e.preventDefault(); send({t: 'paste', text: e.clipboardData.getData('text/plain')}); });
const flush = (e) => {                                          // phone keyboards give no usable keydown
  if (e.isComposing) return;
  if (!field.value) send({t: 'tap', code: 'Backspace'});
  else if (field.value.length > 1) send({t: 'text', text: field.value.slice(1)});
  field.value = ' ';                                            // one space, so Backspace still changes something
};
field.value = ' '; field.addEventListener('input', flush); field.addEventListener('compositionend', flush);
view.style.touchAction = 'none';
const at01 = (e) => { const r = view.getBoundingClientRect();   // use the drawn picture's box if it is letterboxed
  return {x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height, button: e.button, buttons: e.buttons}; };
view.addEventListener('pointerdown', (e) => { e.preventDefault(); view.setPointerCapture(e.pointerId);
  if (e.pointerType === 'mouse') field.focus({preventScroll: true});  // on touch this would raise the keyboard
  send({t: 'down', ...at01(e)}); });
view.addEventListener('pointermove', (e) => sendPerFrame({t: 'move', ...at01(e)}));   // at most one per animation frame
view.addEventListener('pointerup', (e) => send({t: 'up', ...at01(e)}));
view.addEventListener('contextmenu', (e) => e.preventDefault());                      // right click is button 2
view.addEventListener('auxclick', (e) => e.preventDefault());
view.addEventListener('wheel', (e) => { e.preventDefault(); send({t: 'wheel', dx: e.deltaX, dy: e.deltaY, unit: e.deltaMode}); }, {passive: false});
const release = () => send({t: 'releaseAll'});                  // otherwise Ctrl or Alt stays pressed on the PC
window.addEventListener('blur', release); view.addEventListener('pointercancel', release);
document.addEventListener('visibilitychange', () => document.hidden && release());
tg.onEvent('deactivated', release);                             // Desktop never sends it, hence the DOM events
copyButton.addEventListener('click', () => navigator.clipboard.writeText(remoteClipboard));
if (at('8.0')) tg.downloadFile({url: oneTimeUrl, file_name: name});   // web iframes block a plain <a download>
```

## 8. Traps

1. Send no `X-Frame-Options`, and no `frame-ancestors` that leaves out `https://web.telegram.org`: Web A, Web K and Linux Wayland
   Desktop embed the app, and it stays blank (tdesktop issue 31859). `webk.telegram.org` and `weba.telegram.org` also serve clients [run].
2. Stay on one origin: a redirect to another one loses every Mini App method (rule of 10.2).
3. With the focus outside the app, typing goes into the Telegram chat box and Enter sends it, passwords included [mine]. Show
   clearly whether the keyboard is captured.
4. Release all keys on blur and hide; `preventDefault` on Ctrl+V's keydown kills the paste.
5. `lockOrientation` keeps the current orientation; it cannot turn the phone to landscape.
6. Telegram's header can still close the app with swipes disabled: keep the closing question on.
7. A download needs `Content-Disposition: attachment; filename="..."` and `Access-Control-Allow-Origin: https://web.telegram.org`,
   at a URL the client can fetch without your headers [doc].
8. The page can reload at any time: keep nothing that only lives in the page.
9. Full screen on a second Windows monitor can be placed wrongly (tdesktop issue 30963, open).

## 9. What is impossible

- Alt+Tab, Super and Ctrl+Alt+Del cannot be captured in Telegram Web or in Linux or Mac Desktop, nor at all in Firefox or Safari.
  Buttons send them instead.
- The computer's clipboard cannot be read without the user pasting (Web A's dialog is the one exception).
- No pointer lock in Linux Wayland Desktop (absolute mouse positions do not need it) and no WebRTC in Linux Desktop.
- No fingerprint unlock on a computer: biometrics and secure storage are phone only.

## 10. What must be installed

Nothing for the Mini App. Only if a Linux PC is to view through Telegram Desktop: Telegram Desktop, and `gstreamer1.0-plugins-bad`
(`h264parse`) there for H.264. Without it mercy's WebKitGTK decodes VP8 and AV1, not H.264 or VP9 [run].

## 11. What other parts must know

- Relay: one HTTPS origin; headers as in trap 1; CSP with `script-src 'self' https://telegram.org` and `connect-src 'self' wss://pc.docketrun.in`.
- Screen: WebSocket plus WebCodecs `VideoDecoder` (Chrome, Edge, Firefox 130+, Safari 16.4+, WebKitGTK [run]; not Firefox on
  Android). Pick by `VideoDecoder.isConfigSupported`, offer VP8 beside H.264 and a JPEG fallback.
- Input on the PC: take `code` (physical key), `key` (character), text, paste (set the PC's clipboard, press Ctrl+V), releaseAll;
  pointer x and y are 0 to 1 of the chosen monitor.
- Security: the check of section 3. On phones, a fingerprint is a random token from the PC saved with `updateBiometricToken` and
  returned by `authenticate`; elsewhere a PIN. "Open in browser" needs a one-time link, because there is no `initData` outside Telegram.
- Chat: `web_app` buttons work only in private chats. The standalone page should be an installable PWA.

## 12. Not verified

- Nothing was tried in a real Telegram client, on a phone, or on Windows or a Mac: section 5 is from source.
- Whether WebView2 on Windows honors Keyboard Lock and gives F5 and Ctrl+R to the page first; whether macOS menus take Cmd keys.
- Whether Chrome on GNOME Wayland asks before Keyboard Lock takes system shortcuts.
- Which computer and client the owner will use.

## Sources (read 23 December 2026)

- https://core.telegram.org/bots/webapps, /bots/api-changelog, /bots/api, /api/web-events, /api/links
- https://telegram.org/js/telegram-web-app.js
- https://github.com/telegramdesktop/tdesktop (7.5.4, 22 December), desktop-app/lib_webview, desktop-app/lib_ui
- https://github.com/Ajaxy/telegram-tt, morethanwords/tweb, DrKLO/Telegram, TelegramMessenger/Telegram-iOS
- https://github.com/telegramdesktop/tdesktop/issues/31859 and /30963
- https://github.com/chromium/chromium (main): chrome/browser/ui/accelerator_table.cc, browser_command_controller.cc
- https://developer.chrome.com/docs/capabilities/web-apis/keyboard-lock, https://wicg.github.io/keyboard-lock/
- https://learn.microsoft.com/en-us/microsoft-edge/webview2/reference/winrt/microsoft_web_webview2_core/corewebview2settings
- https://webkitgtk.org/reference/webkitgtk/stable/class.PointerLockPermissionRequest.html
- MDN: Keyboard.lock, paste event, keydown event, addEventListener; mdn/browser-compat-data (VideoDecoder, Keyboard)
