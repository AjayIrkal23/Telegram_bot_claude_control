# A11: the second door, the same app in a normal browser at pc.docketrun.in

Studied on 23 December 2026. **[run]** proved tonight with a command, **[read]** in a primary source or in code, **[mine]** my conclusion. This builds on a10 (device key,
channel, `rootd`, levels, PIN), a9 (relay, Coolify) and r1 (mouse, keyboard) and does not repeat them.

## Answer

It is possible and worth building, and it does not make the whole weaker than Telegram alone if the five conditions in section 6 hold. The first one concerns both doors: **the page has to come from mercy
and not from the Docketrun server.** a10 calls it impossible to protect a page from the server that delivers it. That is right, so mercy has to be that server. The Docketrun server then only passes on
encrypted bytes and holds no certificate for the name. This works with the Traefik version that runs there [run, on the loopback address]. Without it, the number, the encryption and the passkey only help
against a relay that goes bad alone: whoever controls the server that delivers the page sends a page of his own and needs none of the keys, in Telegram just as in the browser.

Three corrections to the plan so far:
1. "He compares the number and taps Allow" is out of date. He has to **type** the number (section 1).
2. One PIN for both PCs (01-STATE.md) does not hold. Its hash also lies on girni, readable for the login that colleagues use [run: owner `docketrun`, mode 600; content not opened].
   All six-digit numbers can be tried there within hours (1.6 h at best, computed from a10's 373 ms on 64 threads).
3. Pointer lock is no advantage of the browser, because Telegram Web allows it too (r1). The advantages are Keyboard Lock, reading the clipboard, ordinary downloads, passkeys, push messages and no frame.

## 1. Connecting a new browser

**What he sees.** He opens the address and taps "Connect this browser". The page shows a number such as `5456 7992`. The bot writes: "A browser wants to control mercy:
Chrome on Windows, Airtel, India, not the connection of your phone, 01:52", with the buttons "Check" and "Not me". "Check" opens the app in Telegram on his phone, where he
types the number and his PIN. The page in the browser then goes on by itself: name, passkey, done. The bot reports the new browser with a "Remove" button.

**Why typed, and why in the app.** NIST no longer accepts comparing two numbers and approving, because people approve without comparing; the number has to be carried over
[read: SP 800-63B-4, 3.1.3]. So the question never shows the number, and no button allows anything without it. The approval is an action of a10's level `danger` on a phone that is
already paired, so it needs that phone's key and the PIN. A stolen Telegram session has neither. Number and PIN never stand in the chat.

```
lp(), the P-256 device key (not exportable, IndexedDB, persist()), pc_pub, root_pub, dev, hello: as in a10.   pc = "mercy" or "girni"
W1 browser -> PC   {v:1, pub, c}                 nB = 32 random bytes, kept back;  c = SHA256(lp("vpc1 web commit", pc, pub, nB))
W2 PC -> browser   {req, pc_pub, root_pub, nP}   req = 16 and nP = 32 random bytes, made only after c has arrived
W3 browser -> PC   {req, nB, kind, own}          the PC recomputes c and drops the request if it differs; one try
   both sides      T = lp("vpc1 web pair", pc, pub, nB, pc_pub, root_pub, nP)
                   number = first 8 bytes of SHA256(lp("vpc1 web number", T)) as a big-endian integer, modulo 10^8, shown as 1234 5678
W4 phone -> rootd  {approve: number, pin}        in a10's inner channel; exactly one waiting request must have this number
W5 browser -> PC   a10's hello with this key     refused before W4; W4 also unlocks the first session, in which the passkey is made
```

`kind` is one word each from two fixed lists (browser, system), `own` says "my computer" or "only for today", and all other fields have fixed lengths. **Why the commitment `c`:** without
it a relay in between could try values until both sides show the same number. 10^8 tries take about 20 seconds on one core of mercy (5.2 million SHA-256 of this length per second [run]).
With it, each side fixes its values before it sees the other's, so one conversation succeeds with a chance of 1 in 10^8. **The limits below are part of this strength, not only comfort:** a
relay that knows the browser's number could otherwise open requests with the PC until one fits. A flood can use up the 20 requests; then no new browser can be connected by number, while
paired browsers, Telegram and a10's code still work.

| Where | Limit |
|---|---|
| PC, all addresses together | 20 requests in 10 minutes, 100 a day, 10 waiting at once; each lives 5 minutes and works once. A hostile relay then has 1 in 5 million per 10 minutes. The counters survive a restart |
| PC, approval | Three numbers in a row that fit no request close connecting for an hour. The phone says in red: "No browser shows this number. If you typed it correctly, somebody is in between: close the page." |
| Telegram | One message at a time, edited instead of repeated, only the first with sound, at most 3 a day that he did not ask for |
| After "Not me" or two unanswered questions | Closed. Only "Connect a browser" in the app opens it again, for 10 minutes |
| Relay | 5 connections a minute per address. This keeps noise away and does not count as protection |
| Page | Sends nothing before the tap, because scanners open every new address, and never starts a second request by itself |

| The question shows | Comes from | Who can forge it |
|---|---|---|
| Browser and system | The browser itself, reduced to fixed words | Everybody who asks |
| Network operator and country | The address that the server saw, looked up in a table on the PC (iptoasn.com, public domain) | A stranger by using another connection (VPN); the server at will |
| "Same connection as your phone", or not | The PC compares both addresses | A stranger in the same office or hotel network; the server |
| Time, PC, refused requests today | The PC | Nobody outside |

It shows no city, because the place of an address can be wrong (RFC 10027, 6.1.1), and never raw text from the browser: a User-Agent can hold a link, and his own bot would send it.

| Other ways to connect | When | Strength |
|---|---|---|
| "Open in the browser" in the Telegram app: `openLink` with a one-time secret of 128 bits behind `#`, then a10's pairing | Same phone or computer | No number and nothing to guess. To try with a live client |
| `sudo vpc pair` on the PC (a10), 26 characters pasted into the page | Telegram is down, or no phone is paired yet | As in a10 |
| The phone's passkey, by QR code and Bluetooth | Stage 2, from the second browser on | RFC 10027 (6.2.3.5) asks for this whenever the devices can do it. A fake page or a distant attacker fails. Chrome and Edge can do it on Linux too, Firefox there cannot [read] |

## 2. After connecting: the passkey

**Who asks and who checks.** The relying party is `pc.docketrun.in`, never `docketrun.in`: a page may claim its own name or one above it, so every other app of the company could ask for a
passkey of `docketrun.in`. `rootd` checks the answer; it arrives in a10's inner channel where the PIN would be (`record 0 = {sig, passkey, outer}`, without `initData`).

```js
create({publicKey: {rp: {id: "pc.docketrun.in", name: "Virtual PC"}, user: {id: ownerHandle, name: "mercy", displayName: "mercy"},  // ownerHandle: 32 random bytes, made once
  challenge: SHA256(lp("vpc1 passkey", "create", pc, th)), pubKeyCredParams: [ES256 (-7), RS256 (-257)], attestation: "none",
  authenticatorSelection: {residentKey: "preferred", userVerification: "required"}, excludeCredentials: knownIds}})
get({publicKey: {rpId: "pc.docketrun.in", challenge: SHA256(lp("vpc1 passkey", "unlock", pc, th)), userVerification: "required"}})
```

`th` is the hash of this channel in a10. It holds fresh values of both sides and the key of the PC, so an answer is worth nothing in another connection or for the other PC [run].
`rootd` checks: type, challenge, exact origin, no `crossOrigin` or `topOrigin`, hash of the relying party, flags "present" and "verified", known passkey, signature, and the counter if it is
not 0. That is 20 lines with the `cryptography` that both PCs have [run on both]. W3C publishes test vectors (Level 3, section 16). The library `webauthn` 3.1.0 needs `cryptography` 49.

**Two keys, two questions.** The browser key says which browser this is; the passkey says that he sits there. Apple and Google copy passkeys to his other devices. That opens nothing,
because a browser without a paired key has to be connected first. The browser key alone shows only the lock screen.

| What | Where | Who can get at it |
|---|---|---|
| Browser key | IndexedDB of that browser, not readable by script [run] | Programs of the same user there: the standard does not promise encryption on the disk [read] |
| Passkey | Password manager or security chip, usually copied to his other devices | Whoever can unlock the device or his Apple or Google account |
| List of browsers, public keys, counters, PIN hash | `rootd`, root only, on each PC for itself | Root on that PC |
| Certificate key, page | mercy, own system user | Root on mercy |
| Server | Nothing | |

**Proving itself again without asking him.** Opening the page needs the browser key and one touch for the passkey. After a reload or a broken connection the browser key is enough while the
unlock lasts: 15 minutes without input, 4 hours at most (a10's limits for computers; NIST allows 15 minutes and 12 hours at its highest level). **On a computer the first unlock of a day also
asks for the PIN**, and `danger` always does, because a laptop's own password also opens its passkey and a thief may have seen it. On a phone the PIN comes back after 30 days (a10). A
browser's entry ends after 90 days without use and after a year at the latest.

**Several devices.** Every browser is its own entry on every PC, at most ten, connected with that PC's number and PIN. If the password manager already holds the passkey, `excludeCredentials` ends `create` with
`InvalidStateError` [run] and the page uses `get`; without that list the new passkey replaces the old one, because `rp.id` and `user.id` are the same [read: Level 3].

**Without passkeys.** Ubuntu has no passkey store of its own. Chrome there uses Google's password manager or the phone; Firefox there needs a security key or an extension [read]. Such a browser
unlocks with its key and the PIN each time. `rootd` remembers which browser has a passkey and never accepts the PIN alone from it; otherwise "no passkey here" would be a way around it.

**A computer that is not his ("only for today").** The key stays in memory, no passkey is made, and W4 on the phone unlocks the session, so the PIN is never typed there. It ends with the tab
or after 4 hours. That computer's owner can still watch everything.

**A stolen laptop.** Locked: the thief has nothing. Open and unlocked: he has the running session until it ends. With the laptop's password he passes the passkey; then `danger` still asks for
the PIN, but if the PIN was already entered that day he can work as the owner until midnight or until the browser is removed. "Remove" (in the chat, in the app on any paired device, or
`sudo vpc` on the PC) deletes the entry and the push address, ends connections and terminals of this browser within a second, and tells the page to delete its key. The passkey may stay in the
password manager and is worthless there; Chrome and Safari can be told to drop it (`signalUnknownCredential`), Firefox cannot [read]. There is also "Remove all browsers" and "Close the
browser door", after which the address works only inside Telegram.

## 3. The page itself

| Measure | Stops | Does not stop |
|---|---|---|
| Strict Content-Security-Policy, Trusted Types (Chrome 83, Safari 26, Firefox 148) | Foreign text that turns into script: names of Wi-Fi networks, Bluetooth devices, files, windows | Whoever delivers the page: he sends this header too |
| Subresource integrity | A changed file on another host | The host of the page, because the hashes stand in the page |
| Service worker that holds a version | Nothing reliably. The browser fetches the worker's file past the worker, a new one may take over at once (`skipWaiting`), and the request carries `Service-Worker: script`, so the server can give the check another file than the watching page [read] | It is still useful for the start without network and for push |
| Hash or release notice from the bot; the PC compares the public page | Mistakes and clumsy changes | A server that sends his browser something else than the PC |
| Page on another host than the relay | A server taken over alone | Whoever has that host's account, or the DNS |
| **TLS ends on mercy, CAA entry** | The server and everybody with access to it | DNS of docketrun.in, mercy itself, browser extensions, his device, a first visit without https |
| Signed web apps, WAICT | Nothing yet: WAICT is a draft, and Google's page offers Isolated Web Apps only for managed devices | |

**How to build it**

1. **DNS at BigRock, once, by hand.** The server stands at the address of the name, so it could get a certificate for it at any time; its Traefik does exactly that for the other apps (HTTP-01). The
   CAA entry allows only the account of the PC. Let's Encrypt honours both parameters [read, 4 October 2026]. Order: account on the PC, then the entries, then the first certificate.
   ```
   pc        A  51.21.151.81     pc        CAA 0 issue "letsencrypt.org; validationmethods=tls-alpn-01; accounturi=https://acme-v02.api.letsencrypt.org/acme/acct/<mercy>"
   pc-girni  A  51.21.151.81     pc-girni  CAA 0 issue "letsencrypt.org; validationmethods=tls-alpn-01; accounturi=https://acme-v02.api.letsencrypt.org/acme/acct/<girni>"
   ```
2. **Coolify (changes a9's call).** No `domains`, `"autogenerate_domain": false`, `"is_container_label_readonly_enabled": false` (both are true by default [read in the v4.x branch]), and as `custom_labels`:
   ```
   traefik.enable=true
   traefik.tcp.routers.vpc.entrypoints=https
   traefik.tcp.routers.vpc.rule=HostSNI(`pc.docketrun.in`) || HostSNI(`pc-girni.docketrun.in`)
   traefik.tcp.routers.vpc.tls.passthrough=true
   traefik.tcp.services.vpc.loadbalancer.server.port=8443
   ```
3. **Relay.** It reads the name in the first TLS message without answering it (frp does the same in `vhost/https.go`), asks that PC for a data socket with a9's ticket and copies bytes. Page, `initData`
   and Origin checks leave the relay. The secret of a PC is good for its own name only.
4. **Front on the PC.** a9's web part moves here, with Go's `autocert` (x/crypto v0.62.0, answers tls-alpn-01) or Caddy 2.11.9, as a system user that may reach only its files and the socket of `pcd`.
   No port is opened. Let's Encrypt certificates last 64 days from 10 February 2027, so renewal must be automatic.
5. **a10's channel stays as it is,** inside this TLS: it still keeps the PIN away from `pcd`.
6. **One page, two PCs.** The page comes from mercy and opens its socket for girni at `pc-girni.docketrun.in`, where TLS ends on girni and mercy's page is an allowed Origin. girni's own copy of the page is
   for the time when mercy is off and has to be connected separately. The bot's card opens the address that is alive.

**What it costs and brings [mine].** The first opening takes about 0.4 s longer (two more round trips between server and mercy, computed from a9's 180 ms); later the service worker has the shell. With mercy off
there is no page. Before any login strangers reach a TLS and web server on mercy; without passthrough they would reach a10's one fixed message there, since a new browser has no `initData` that the relay could check.
In return the download address that Telegram demands (a8, a10 trap 11) ends on mercy too, so the relay does not see the files.

**If DNS cannot hold CAA.** I could not check BigRock (its help pages refuse automatic reading; it is not on SSLMate's list of 2022). Then `pc` and `pc-girni` are handed by NS entries to a DNS host that can, for
example deSEC. **If he does not want TLS on the PC,** a separate page host is second best. The plan of a9 comes third: both doors then depend on everyone who can change that server, including the login on girni,
which can read the folder `DOCKETRUN_EC2` [run: owner and mode only].

**The honest sentence in the app:** "This page comes directly from mercy. The Docketrun server passes on encrypted data: it can cut the connection, but not read it. These can still see and do everything that you do
here: whoever controls mercy or the DNS entries of docketrun.in, and this computer with its browser extensions. The page cannot prove this itself, because a forged page would say the same." With a9's plan it must
read: "Whoever can change files on the Docketrun server can see and do everything that you do here, and in Telegram." W3C says the same of passkeys: malicious code on the origin "has the potential to invalidate any
and all security guarantees WebAuthn may provide" (Level 3, 13.4.8).

**Headers for `/`:** a10's policy with `frame-ancestors 'none'` and both names in `connect-src`, plus `Cross-Origin-Opener-Policy: same-origin`, `Strict-Transport-Security` and, after a trial in report-only mode,
`require-trusted-types-for 'script'`. `style-src` keeps `'unsafe-inline'`, because xterm.js needs it (issue 4445, open on 17 December). Telegram's button opens `/tg/`, which alone may be framed and alone loads
Telegram's script. No cookies at all.

## 4. What differs from the Telegram way

| Subject | In Telegram | In the browser |
|---|---|---|
| Start | Path `/tg/`, `initData` | Path `/`, browser key. Never decide by `window.Telegram`: the script creates it everywhere [read] |
| Theme, back | `themeParams`, `BackButton` | `prefers-color-scheme` and a switch; browser history, and an arrow of our own because the installed app on an iPhone has none |
| Haptics | Phones | `navigator.vibrate`, only Chrome on Android [read]. Never the only feedback |
| Messages | The bot | The bot stays the main way. Web Push is an extra and off at first; mercy encrypts and sends it, and the text says no more than "mercy needs you". On iPhone only in the installed app [read] |
| Keyboard | A frame may not lock it [read] | Chrome and Edge: full screen, then `navigator.keyboard.lock()`. Firefox and Safari: key bar |
| Mouse | Pointer lock in Telegram Web A and K | The same, not on iPhone and iPad; Chrome on Android from 144 [read] |
| Clipboard, files | Paste event, `downloadFile` | `readText()` after permission, ordinary downloads, drag and drop |
| Full screen | Telegram's call | The browser's call; not on an iPhone, where the installed app replaces it [read] |

**Installing [read].** Android: Chrome installs it as a real app. iPhone and iPad: Share, "Add to Home Screen"; since iOS 26 every site opens as an app there. Windows, Linux, macOS: Chrome or Edge; Safari has "Add to Dock".
Firefox does not install from a manifest. **Install first, then connect:** on an iPhone and in Safari's Dock app the installed app has its own storage and does not get the browser key. In a Safari tab the key is deleted
after 7 days without a visit; in the installed app it stays.

## 5. Attacks that this door adds, and the tests

| Attack | What stops it | Test and expected result |
|---|---|---|
| Server reads or changes the page | TLS ends on mercy | From outside the certificate is the one on mercy (loopback [run]); a marker text is not in a recording made on the relay |
| Server gets a certificate of its own | CAA entry | An order with another account at Let's Encrypt's staging service is refused because of CAA |
| Relay stands in between while connecting | Commitment, typed number | 2000 pairs of separate conversations never show the same number; a changed `nB` is refused [run] |
| Relay or stranger tries often | Limits on the PC | 30 requests at once: 20 are answered [run]; the same with a restart in between |
| Strangers ring his phone | One message, then closed | 1000 requests: one message; a paired browser goes on working |
| Approval without looking | The number must fit | A wrong, used or 5 minutes old number is refused [run]; the right PIN without a number too |
| Text smuggled into the question | Fixed words | A User-Agent with HTML, a link and right-to-left signs: only words of the list arrive |
| Fake page shows the number of a stranger's request | "Other connection", PIN only on the phone; stage 2 | Connecting from another network shows the warning. The rest is in section 6 |
| Old passkey answer, or one made for girni | Challenge bound to the channel | Refused as "answer for another connection" [run] |
| Another page asks for the passkey | Relying party, exact origin | `pc-girni.docketrun.in`: the browser refuses. `girni.pc.docketrun.in`: the browser **answers**, mercy refuses [run] |
| Passkey without finger or face; "no passkey here" | Flag "verified"; `rootd` knows | Refused [run]; the PIN alone from a browser with a passkey is refused |
| Copied browser profile, stolen laptop | Passkey, daily PIN, removal | The copy stops at the passkey. After "Remove" the connection ends within a second and no push arrives |
| Script in a name | Policy, `textContent` | A Wi-Fi, file, process and window name `<img src=x onerror=…>` is shown as text, no policy report |
| Foreign frame, foreign page opens the socket | `frame-ancestors`, exact Origin, no cookies | Both refused |
| Push address in the office network | Only the push hosts of Google, Mozilla, Apple and Microsoft | `https://192.168.29.1/x` is refused when it is stored |
| Colleague on girni | mercy takes nothing from girni | girni's list, keys and relay secret are refused by mercy and cannot claim its name |
| Broken input before login | Fixed lengths, own user, sandbox | Random bytes for ten minutes: the front lives, its memory stays flat |

## 6. Verdict

**Not weaker than Telegram alone, and on a computer stronger than Telegram's own window, if all five hold:**
1. TLS ends on the PC and the CAA entry stands. This lifts both doors. Without it both are only as safe as the Docketrun server.
2. A new browser comes in only by a typed number and the PIN on a paired phone, or by a one-time secret from a paired device or the PC itself.
3. Every unlock needs the browser key and the passkey or PIN; on a computer the PIN once a day; `danger` always the PIN.
4. mercy takes nothing from girni, and girni has another PIN.
5. Chat, app and PC can each close the door, and every new browser and unlock is reported.

**What stays weaker even then:** extensions and programs on that computer see what he sees (advice: the installed app in a browser profile without extensions); a stolen laptop together with its password (section 2); a
fake page can trick him while he connects by number (NIST counts nothing typed as safe against that; stage 2 closes it); and strangers can reach one more program. **What is better:** a passkey cannot be typed into
a fake page, and a paired browser still works when Telegram is down.

## 7. Traps

1. **Do not deploy a9's version first and switch later.** With `domains` set, Coolify fetches a certificate for `pc.docketrun.in`, and the server keeps a valid one for up to 90 days [mine].
2. A CAA entry for `pc` ends the wildcard for this name, so the A entry has to come with it (RFC 4592) [read].
3. Never write ``HostSNI(`*`)`` there: TCP rules come before the HTTP rules, so it would take over all sites of the company [read].
4. girni's address stands beside mercy's (`pc-girni`), never below it (`girni.pc`), as the test shows.
5. A phone stops the page while he is in Telegram. The request must live on the PC, and the page asks again with `req` and a signature.
6. The new buttons need their own handler before the catch-all `on_button` in `bot.py`; waiting requests live in `rootd`, because `chat_data` is lost at a restart.

## 8. Only the owner can decide

1. DNS entries at BigRock and one TCP rule in the company's Traefik; or he accepts that whoever can change the Docketrun server can take both PCs, also through Telegram.
2. Another PIN for girni and a new one for mercy.
3. PIN once a day on computers (advised) or every 30 days.
4. Computers that are not his: "only for today", or not at all.

**To install:** the front on both PCs (one Go binary built on mercy, or Caddy). **Not checked:** CAA at BigRock, passthrough and the two Coolify fields on the real server (4.7.13), whether somebody holds a certificate for
`*.docketrun.in`, Firefox, Safari and phones, a real fingerprint (Chrome's virtual one was used), passkeys in the installed iPhone app, `openLink` in a live client.

## 9. Proof (trial code in `/tmp/claude-1000/s/913393529009/scratchpad/trial/`, may vanish)

```
node door.mjs        Chrome 159 headless, page answered from a file, PC side in Python: numbers equal; other number refused; key copy "InvalidAccessError"; unlock ok, 3 ms
door_pc.py selftest  same result on mercy (Python 3.14, cryptography 46.0.5) and girni (3.10, 3.4.8); Chrome's passkey answer also accepted on girni
tls_trial.py         Traefik 3.7.17 and 3.8.3, Coolify's flags, 127.0.0.1: pc -> page and certificate of "the PC"; other name -> neighbour app; acme-tls/1 reaches "the PC"
dig, openssl         pc, pc-girni and girni.pc -> 51.21.151.81 (wildcard); no CAA, no DNSSEC; name servers BigRock; the server shows its default certificate
```

## Sources (read 23 December 2026; browsers then: Chrome 159, Firefox 162, Safari 27.3)

- WebAuthn Level 3, W3C Recommendation of 25 August 2026: https://www.w3.org/TR/webauthn-3/ · Web Cryptography Level 2, draft of 21 December 2026: https://www.w3.org/TR/webcrypto-2/
- RFC 10027, Cross-Device Flows, August 2026: https://www.rfc-editor.org/rfc/rfc10027 · CAA parameters: RFC 8657 · wildcards: RFC 4592 · push: RFC 8291, 8292
- NIST SP 800-63B-4: https://pages.nist.gov/800-63-4/sp800-63b.html · Service Workers, draft of 11 December 2026: https://w3c.github.io/ServiceWorker/
- https://letsencrypt.org/docs/caa/ (4 October 2026), https://letsencrypt.org/2026/10/07/64-day-certs · https://doc.traefik.io/traefik/reference/routing-configuration/tcp/tls/ · https://pkg.go.dev/golang.org/x/crypto/acme/autocert
- mdn/browser-compat-data v8.1.14 (17 December 2026), https://passkeys.dev/device-support/ (21 September 2026), https://developers.google.com/identity/passkeys/supported-environments (19 May 2025)
- https://webkit.org/tracking-prevention/, WebKit blog 14445 (the Dock app gets only cookies), 17333 (iOS 26), 13878 (push) · MDN "Making PWAs installable" · https://wicg.github.io/keyboard-lock/
- WAICT draft v2 (15 April 2026): https://github.com/waict-wg/waict-integrity-spec · https://chromeos.dev/en/web/isolated-web-apps · https://core.telegram.org/bots/webapps · Coolify v4.x `proxy.php`, `openapi.yaml`
