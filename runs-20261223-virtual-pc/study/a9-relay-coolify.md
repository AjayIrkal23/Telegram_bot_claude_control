# A9: the public side (pc.docketrun.in): Coolify, Traefik and the relay

Studied 23 December 2026, 01:40 to 01:55, looking only. Nothing was changed on either PC or on the server. The Coolify API token was not used.

## Recommended way

- One small **Go** relay with one dependency (`github.com/coder/websocket` v1.8.17). One process serves the Mini App and pairs a phone with a PC.
- It lives in `relay/` of the bot repository. New Coolify project `virtual-pc`, Dockerfile app, GitHub App already there, watch path `relay/**`.
- One socket pair per channel (rpc, each terminal, each screen, files). The relay copies messages and keeps no queue.
- The relay holds no bot token. It checks Telegram's `signature` field in initData; the PC checks initData again and asks for a second proof.
- First release over the relay only. The Stockholm server costs about 0.4 s from click to picture. WebRTC as a second stage is worth it.

## What is on the server (read over ssh and from a read-only database session)

| Item | Value |
|---|---|
| Machine | 16 vCPU, 30 GiB (20 free), disk 14 %, load 1.7, **UTC** (not IST), a reboot is pending (`/var/run/reboot-required`), no automatic reboot |
| Versions | Coolify 4.7.13 (the notes say 4.7.5), Traefik 3.7.17, Docker 29.9.3 |
| Proxy | 80, 443, 443/udp; HTTP-01 Let's Encrypt; no `respondingTimeouts`, no buffering rule; **JSON access log on** (path with query, client address, User-Agent, Referer) |
| GitHub | App `tbatupzeitrft1tmvq7qsht7` (installation 171392417), used by 25 apps. Bot repo is private, 0 deploy keys, 0 webhooks |
| Dockerfile apps | HTTP health check every 5 s, 10 retries; limits mostly none; gzip on; rolling update; all `unless-stopped` |
| `pc.docketrun.in` | resolves to 51.21.151.81 (wildcard), no app or service claims it, answers 503 with the default certificate |

## Files (the trial code is in `study/a9-relay-trial/`)

`relay/`: `go.mod`, `go.sum`, `main.go`, `hub.go`, `auth.go`, `splice.go` (the trial's 363-line `main.go` must be split, limit 250), tests,
`Dockerfile`, `web/` (the built Mini App, embedded with `go:embed`).

```dockerfile
# relay/Dockerfile (not built as an image in this study; the Go build was run natively)
FROM golang:1.26-alpine AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /relay .
FROM alpine:3.24
RUN adduser -D -H -u 10001 relay
COPY --from=build /relay /relay
USER relay
EXPOSE 8080
ENTRYPOINT ["/relay"]
```

Alpine, because Coolify's health check runs `curl || wget` inside the container. `scratch`, distroless and `python:slim` have neither.

## Coolify calls (field names read in 4.7.13's controller; not executed)

Load `COOLIFY_API_TOKEN` as `DOCKETRUN_EC2/CLAUDE.md` says, never print it. `C=https://cloud.docketrun.in/api/v1`, and
`api(){ printf 'Authorization: Bearer %s' "$COOLIFY_API_TOKEN" | curl -sS -H @- -H 'Content-Type: application/json' "$@"; }`

```bash
api $C/projects -d '{"name":"virtual-pc"}'                                  # -> uuid P
api $C/applications/private-github-app -d '{"project_uuid":"P","server_uuid":"rwuektkcgdxt1vre1rw7zsii",
 "environment_name":"production","github_app_uuid":"tbatupzeitrft1tmvq7qsht7",
 "git_repository":"AjayIrkal23/Telegram_bot_claude_control","git_branch":"main","build_pack":"dockerfile",
 "base_directory":"/relay","dockerfile_location":"/Dockerfile","watch_paths":"relay/**","name":"pc-relay",
 "ports_exposes":"8080","domains":"https://pc.docketrun.in","health_check_enabled":true,
 "health_check_path":"/healthz","health_check_port":8080,"limits_memory":"256m","limits_cpus":"1",
 "is_gzip_enabled":false,"instant_deploy":false}'                           # -> uuid A
api $C/applications/A/envs -d '{"key":"PC_KEYS","value":"mercy:<sha256>,girni:<sha256>","is_buildtime":false}'
api $C/applications/A/envs -d '{"key":"OWNER_ID","value":"<id>","is_buildtime":false}'
api $C/applications/A/envs -d '{"key":"BOT_ID","value":"<number before the colon of the token>","is_buildtime":false}'
api -X POST "$C/deploy?uuid=A"
```

The create call first asks GitHub whether the App can read the repository. If it cannot, the answer is `Repository not found or not
accessible by the GitHub App.` and nothing is created; then the owner adds the repository at `github.com/settings/installations/171392417`.
No port mapping (`ports_mappings`): 6000-7000 and 8000-9000 are open to the internet, and a mapping also ends rolling updates.

**Proof after deploy:** `curl -s https://pc.docketrun.in/healthz` says `ok`; `curl -sI https://pc.docketrun.in/` shows the CSP and no
`X-Frame-Options`; the certificate issuer is Let's Encrypt; `curl --http1.1` with upgrade headers on `/ws/pc` without a key gives 401.
**Way back:** Coolify rollback (it keeps 2 images), or stop the app. Nothing else depends on it, and the chat bot works without it.

**Without git** (no yes for commit and push): `docker build -t localhost/pc-relay:1 relay/`, then
`docker save localhost/pc-relay:1 | gzip | ssh -i ~/CODE_FILES/DOCKETRUN_EC2/ajay.pem ubuntu@51.21.151.81 'gunzip | sudo docker load'`, then
`POST /applications/dockerimage` with `docker_registry_image_name=localhost/pc-relay`, tag `1` and the same domain, port and health fields.
Coolify 4.7.13 starts a loaded image when the pull fails (read in `pull_docker_image`). Keep the `localhost/` prefix, so no public registry
is asked. A forced Docker cleanup runs nightly there; whether it removes a loaded image that no container uses was not checked.

## Headers (tested on the trial binary)

`Content-Security-Policy: default-src 'none'; script-src 'self' https://telegram.org; style-src 'self' 'unsafe-inline'; img-src 'self'
data: blob:; media-src 'self' blob:; font-src 'self'; connect-src 'self' wss://pc.docketrun.in; worker-src 'self' blob:; base-uri 'none';
form-action 'none'; frame-ancestors https://web.telegram.org https://webk.telegram.org https://weba.telegram.org`,
plus `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff`, `Strict-Transport-Security: max-age=31536000`,
`Cache-Control: no-cache`. No `X-Frame-Options`; Traefik adds none. `unsafe-inline` styles are needed by `telegram-web-app.js`.
Files from `go:embed` carry no date, so add an ETag or hashed names.

## Relay contract

| Path | Who | Rule |
|---|---|---|
| `GET /healthz`, `GET /` | anyone | `ok`; the static app |
| `GET /ws/pc` | PC, one per PC | `Authorization: Bearer <PC secret>`. Relay sends `{"open":"<ticket>","channel":"<name>"}` |
| `GET /ws/pc/data` | PC, one per channel | same header; first message is the ticket; then it receives the phone's first message unchanged |
| `GET /ws/app` | phone, one per channel | Origin must be this host; first message `{"initData":"…","pc":"mercy","channel":"…"}` |

- Channel `presence` answers `{"pcs":{"mercy":true,"girni":false}}` and closes. This gives the two cards without ssh.
- Close codes: 4001 not allowed, 4004 PC offline, 1001 PC gone, 1012 relay restarting.
- **PC proof:** a random 32-byte secret per PC (`openssl rand -hex 32`, `RELAY_KEY` in that PC's `.env`). The relay holds only its SHA-256.
  Traefik's access log does not keep the `Authorization` header.
- **Phone gate:** Ed25519 over `<BOT_ID>:WebAppData\n` + the sorted `key=value` lines without `hash` and `signature`; Telegram's public key
  `e7bf03a2fa4602af4580703d88dda5bb59f32ed8b02a56c187fe7d34caed242d`; then owner id and `auth_date` within 24 h. No secret on the server.
  The trial used its own key pair; the builder must try it once with real initData.

## Reconnect, back pressure, limits, logs

- PC: `websockets` with `async for ws in connect(url, additional_headers=…)`. It retries network errors and 500/502/503/504 only, so put
  an outer loop around it (a 401 or 404 would end the service for good). Delays 1 s to 30 s with jitter, ping every 20 s.
- Phone: reconnect on `visibilitychange` and `online`, retry "PC offline" for 30 s before showing it, and expect its own heartbeat.
- Relay: the next message is read only after the last one is written; a write that takes 15 s closes the channel; ping 20 s, timeout 30 s.
- **The PC must pace by acknowledgements from the phone.** In the trial (loopback) the relay stayed at 14 MB, but 7 to 8 MiB sat in socket
  buffers between PC and a slow phone, which is about 30 s of picture at 2 Mbit/s. Without pacing, pings also queue behind the video and healthy
  sockets get closed. Over this path one frame per acknowledgement gives only 3 frames a second: allow about 0.5 s of frames in flight,
  and drop old frames on the PC.
- Limits: phone to PC 1 MiB a message, PC to phone 8 MiB, hello within 5 s, data socket within 10 s. To add (not in the trial): 16 open
  channels per PC, 10 refused logins a minute per `X-Forwarded-For` (Traefik sets it). Files go in 256 KiB pieces, never as one HTTP upload.
- **Never log** initData, the `Authorization` header, tickets, message content (terminal, keys, PIN, clipboard, picture, files). Log time,
  PC, channel, close code, byte count. Nothing secret in a URL, because Traefik logs path and query. Do not attach GlitchTip with payloads.

## When the server restarts or the relay is redeployed

- Docker and all containers start by themselves; the certificate is on disk; the relay keeps nothing. PCs reconnect within 30 s.
- While it is down the Mini App does not load. The chat bot is unaffected: it polls Telegram directly from the PC (`lead.py`).
- Open channels end. Terminals must live in tmux on the PC. The 60-second revert of a network change must be a timer on the PC.
- A redeploy is a rolling update: for about 20 s two relays run, and a phone can reach the one without the PCs. It heals when the old one
  stops and sends 1012. Keep the rolling update, because a failed build then leaves the working one in place.

## How much video, and what it costs

2 Mbit/s for an hour is 0.9 GB from the server to the phone (also 0.9 GB of the phone's data plan). Traffic into AWS is free. Out of
Stockholm costs 0.09 USD/GB after 100 GB a month for the whole AWS account (AWS price list and AWS pages). The server's network
interface has sent 103 GB in 44 days, about 70 GB a month, so roughly 30 GB (33 hours) of the free amount may be left. After that:
0.08 USD an hour; 4 hours a day about 10 USD a month; a stream left running all month about 58 USD. So the PC stops a stream when
acknowledgements stop, and the app stops it when hidden. The relay itself is no limit (12 Gbit/s on loopback on mercy).

## Latency, and whether a direct way is worth it

Measured TCP round trip: mercy to the server 180 ms (171 to 189), girni 178 to 183 ms, mercy to girni 1.4 ms, mercy to the India host RMS
30 ms. **Computed, not measured:** a click is seen after phone-to-server + PC-to-server round trips (about 0.36 s) + capture and decode,
so about 0.4 s. A terminal echoes a key after about 0.36 s. Opening a channel takes about 1 s, so keep channels open.

| Way | Verdict |
|---|---|
| WebSocket from the app to the PC's LAN address | No: mixed content, no certificate, Chrome 147 asks for local-network permission and Telegram's frame does not pass it on |
| Own hole punching | No: a web page cannot |
| **WebRTC, signalled over a relay channel, STUN only, relay as fallback** | **Worth it as stage 2** for screen and input: a few ms on the same network. Both PCs keep the same port through NAT and have IPv6, so direct from outside is likely (not tried from a phone). Needs installs on both PCs. No WebRTC in Telegram Desktop on Linux. Chrome may later ask permission for WebRTC too |
| TURN on this server | No: UDP 443 does not answer and the notes list open TCP ports only, so it needs an AWS security group change. The relay is the fallback instead |
| Relay in India (RMS or a Mumbai instance) | About 0.1 to 0.15 s (computed) with no extra code. RMS is a production host of another system: owner's decision |

## What works where

| | mercy | girni |
|---|---|---|
| Reaches the server over HTTPS | yes, 180 ms | yes, 180 ms |
| NAT port kept (3 STUN servers), IPv6 internet | yes, yes | yes, yes |
| `gi` in `/usr/bin/python3` (not in the bot's venv) | yes | yes |
| `websockets` for `/usr/bin/python3` | **no** (apt 15.0.1) | yes, 16.0 in `~/.local` |
| WebRTC: `webrtcbin`, `libnice` plugin | **no, no** | yes, **no** |

| Client | Framed app | Notes |
|---|---|---|
| Telegram Web A and K | yes, iframe | pointer lock and fullscreen allowed; no keyboard lock, so Ctrl+W, Ctrl+T, Alt+Tab stay with the browser |
| Telegram Desktop, Linux | native webview | WebKitGTK 2.52: WebRTC off by default (read on mercy), and Telegram Desktop's webview code does not switch it on |
| Telegram Desktop on Windows/macOS, Android, iOS | native webview | not tested; WebRTC is expected there |

## Proof (commands and shortened output)

```text
curl -w '%{time_connect}' https://cloud.docketrun.in/api/health   mercy: ok=20 failed=0 min=171 mean=180 max=189 ms (one earlier try failed)
python3 a9-relay-trial/probe.py h2     alpn h2, no ENABLE_CONNECT_PROTOCOL: every WebSocket gets its own TCP connection
python3 a9-relay-trial/probe.py quic   UDP 443: no answer (the same probe is answered by google.com and cloudflare-quic.com)
python3 a9-relay-trial/probe.py nat    same public address True, same public port True, equals local port True (both PCs)
curl -skI https://pc.docketrun.in/     503, certificate CN=TRAEFIK DEFAULT CERT
CGO_ENABLED=0 go build -o relay.bin . && go test -v                (go vet clean; binary 6.5 MB)
  wrong PC secret: 401 · foreign Origin: 403 · other user, old or changed initData: 4001 · PC not connected: 4004
  presence {"pcs":{"girni":false,"mercy":true}} · echo 54 µs · PC gone: 1001 · SIGTERM: 1012
  195 MiB to a fast phone: relay 9.5 -> 13.6 MB; slow phone: relay flat, 6.9 MiB underway
busybox wget -q -O- http://localhost:PORT/healthz                  ok, exit 0
```

## What the other parts must know

- **Bot:** open the app with an inline `web_app` button or the menu button. The bot's present menu is a reply keyboard, and an app opened
  from one gets no initData.
- **Security:** initData is a 24-hour bearer value and the relay sees it. The PC verifies it with the bot token AND asks for a proof bound
  to a fresh challenge (device key kept by the app, or PIN). End-to-end encryption can ride inside a channel without changing the relay,
  but it cannot help if the server serves changed app code: server root, the Coolify login and token, and push to the repository are
  as powerful as sudo on both PCs.
- **PC service:** runs on both PCs all the time, whoever listens to Telegram. Python under `/usr/bin/python3` (for `gi`), one control
  socket plus one socket per channel.
- **App:** all files under `relay/web/`, no inline script, no eval, no CDN except `telegram.org` (bundle the terminal library).
- **Screen and input:** pace by acknowledgements, draw the pointer on the client, one channel per monitor.

## To install, and open points

- mercy: `python3-websockets`. For stage 2: mercy `gstreamer1.0-plugins-bad gstreamer1.0-nice gir1.2-gst-plugins-bad-1.0`; girni
  `gstreamer1.0-nice gir1.2-gst-plugins-bad-1.0`. Nothing on the server.
- Not checked: whether the GitHub App sees the bot repository (the create call tells); the image build; a long idle socket through Traefik
  (Go clears deadlines on upgraded connections and the notes report 110 s; test 5 minutes after deploy); the phone's own path.
