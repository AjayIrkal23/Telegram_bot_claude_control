# r8: speed test and use of the network (23 December 2026)

Nothing was changed or installed. **(ran)** = a command on a PC tonight, **(read)** = a source only, **(mine)** = my conclusion.

## 1. Recommended way

1. **Speed test:** an own engine in the long-lived PC agent, `httpx` from the existing venvs (0.28.1 mercy, 0.29.0 girni) against `speed.cloudflare.com`: parallel streams, fixed time, latency and loss. No install. No Ookla, no fast.com.
2. **Live figures:** read `/proc` and `/sys` directly, NVIDIA through NVML with `ctypes`. No psutil, no `nvidia-smi` per sample.
3. **Use by program:** `ss -tinHOe` without root (TCP), containers from `/proc/PID/net/dev`, and `bpftrace` behind the PIN for TCP plus UDP.
4. **History:** `vnstat` (install). **Limits:** an own `nftables` table that matches the program's cgroup. **Charts:** uPlot.

## 2. Speed test: the choices

| Choice | Licence and terms | Verdict (mine) |
|---|---|---|
| Cloudflare `__down`/`__up` | Engine `@cloudflare/speedtest` 1.17.0 (2026-11-09) is MIT and defaults to these URLs. No page I read grants or forbids use by another program. Website terms (2025-08-01) forbid exceeding or circumventing limits. `robots.txt` disallows `/__down`, `/__up` to crawlers. A token-based Network Quality API is in private beta (docs 2026-11-30) | Use it, low volume; it may be closed to anonymous clients one day. Server here: MAA (Chennai) |
| Ookla CLI 1.3.0 (2026-11-11) | Its own notice: "only ... for personal, non-commercial use, through a command line interface on a personal computer". Publishes a result URL | Not for girni (office server); a Mini App is not a command line. apt index for jammy, none for noble or resolute (404, ran) |
| LibreSpeed CLI 1.0.15 (2026-11-17), LGPL-3.0; apt on 26.04: 1.0.12 | Open | 23 public servers, **none in India** (in Asia only Tokyo) (ran). Only worth it with an own backend |
| fast.com | No public API. Netflix terms 1.8(iv) (2026-04-10) bar "automated means" | Do not use |
| iperf3 | Needs install on both | LAN test mercy to girni only |

## 3. Speed test: exact calls

```
GET  https://speed.cloudflare.com/__down?bytes=N     200 up to 99999999; 100000000 and above -> 403 (ran, mercy)
POST https://speed.cloudflare.com/__up               body of N bytes (engine source; study a4 ran 4 x 4 MB, I did not)
GET  https://speed.cloudflare.com/cdn-cgi/trace      colo=MAA, loc=IN (ran). /meta answers 403
```

Send an own `User-Agent` such as `vpc-speedtest/1`: Python-urllib's default gets 403, a custom one 200 (ran).
The results are not posted anywhere (the official engine posts them to `/__results`; we do not).

### Engine (mine)
- One test per PC, **never both PCs at once** (same public IPv4 and gateway, ran), not while a screen stream runs.
- Before: interface, link (`iw dev IF link` for band, signal, bitrate; `/sys/class/net/IF/speed` for cable), IPv4 or IPv6 (both default to IPv6), colo.
- Idle delay: 20 x `bytes=0` on one kept-alive connection. Delay = time to first byte **minus** the `cfSpeed*`/`cfReqDur` milliseconds in `Server-Timing`. Median; jitter = mean absolute difference of neighbours.
  Ran: TTFB 46.6 ms, server time 27.5 ms, difference 21.2 ms; ping to the same host 18.0 ms.
- Download: 6 streams, each loops `GET bytes=25000000`, read with `iter_raw(1 << 18)`; 10 s, first 2 s not counted.
- Upload: 4 streams loop `POST` of 5 MB; body = async generator of 64 KiB pieces with `Content-Length` set (an explicit header wins over chunked, httpx source); 11 s, first 3 s not counted; count bytes handed over.
- Mbit/s = bytes counted x 8 / counted seconds. HTTP/1.1 (separate TCP connections), connections opened before the clock starts.
- Stop at 1.5 GB per direction. On 429 wait `Retry-After` (engine: 3 tries, 5 s default). On 403 stop and say so.
- LibreSpeed's defaults for comparison: 6/3 streams, 1.5/3 s grace, at most 15 s (`speedtest_worker.js`).
- Progress every 250 ms: `{phase, t, mbps, bytes}`. Result kept on the PC:
  `{time, pc, iface, link, family, colo, idle_ms, jitter_ms, loss_pct, down_mbps, up_mbps, loaded_down_ms, loaded_up_ms, bytes_down, bytes_up}`.
- Python cost (ran): one stream 25 MB at 73 Mbit/s, 5.2 CPU-seconds per GB, the same as curl. That is about 0.65 of a core at 1 Gbit/s.

### How much data
| Line, Mbit/s | 10 s in one direction | Cloudflare's own size ladder, down / up |
|---|---|---|
| 50 | 62 MB | 69 / 47 MB |
| 100 | 125 MB | 169 / 147 MB |
| 300 | 375 MB | 469 / 297 MB |
| 1000 | 1.25 GB | 969 / 297 MB |

Computed. Study a4 measured tonight: mercy 72 down / 50 up, girni 293 / 66 Mbit/s, so one run costs about **160 MB on mercy and 460 MB on girni**. Show the estimate on the start button and the real figure in the result.

### Between the two PCs (read; iperf3 is not installed)
```
girni: timeout 60 iperf3 -s -1 -p 5201                         # 3.9 has no --idle-timeout
mercy: iperf3 -c 192.168.29.133 -J -t 10 -O 2 -P 4             # mercy -> girni; add -R for the other way
mercy: iperf3 -c 192.168.29.133 -J -u -b 50M -t 10             # jitter_ms, lost_percent
```
Read `end.sum_sent` / `end.sum_received.bits_per_second`. It measures mercy's Wi-Fi and the switch, not the internet. ufw is off on both.
Upstream 3.22.2 (2026-12-18) fixes a server memory bug (CVE-2026-148288); whether Ubuntu's 3.9 and 3.20 carry the fix I did not check.

## 4. Delay, jitter, loss, loaded delay
- `ping -n -i 0.2 -c 50 -W 1 1.1.1.1` needs no root (interval 2 ms or more). Parse `time=`; loss = missing replies. `mdev` is a standard deviation, not jitter.
- Ping the gateway too (`ip route show default`): mercy 1.3 ms to the router, 18 ms to Cloudflare (ran). That separates Wi-Fi trouble from line trouble.
- Loaded delay: during each phase one `bytes=0` probe every 400 ms on its own connection (the engine's default), and ping beside it.
- Grade on the worse direction, rise over idle: A+ under 5 ms, A under 30, B under 60, C under 200, D under 400, else F. Third parties quoting Waveform; its own page refused (403).
- The engine's packet loss needs an own TURN server and credentials (README). Use ping.
- The relay host (AWS eu-north-1 by Amazon's `ip-ranges.json`) answered 0 of 10 pings; TCP connect took 170 to 182 ms from mercy. Time phone to PC over the app's own channel.

## 5. Live use and use by program

**Interfaces:** `/sys/class/net/IF/statistics/{rx,tx}_bytes` once a second, only for ports that have `IF/device` (drops lo, docker0, br-*, veth*).

**Without root (ran on both):** `ss -tinHOe` every 2 s (30 ms on mercy, 58 ms on girni).
- Each line has `sk:`, `uid:` (absent means root), `cgroup:`, `bytes_acked`, `bytes_received`. `users:(("name",pid=N,..))` only for own processes (girni: 190 of 549 sockets); `cgroup:` was on every socket (543 of 543 in a later sample).
- Delta per `sk`; the first sample is only a baseline; a new `sk` later counts in full. Drop loopback peers; show LAN peers apart.
- Name: process name if present, else the cgroup: `X.service`; `docker-ID.scope` = container; `app-gnome-NAME-PID.scope` (unescape `\x2d`); `snap.NAME...`.
- "Not attributed" = interface delta minus the sum: UDP and QUIC (`ss` has **no UDP byte counters**), connections shorter than 2 s, containers' own namespaces.

**girni containers:** take `.State.Pid` and `.HostConfig.NetworkMode` from `docker inspect`, read `/proc/PID/net/dev` (all but `lo`). Readable as docketrun for 19 of 19 (ran).
`docker stats --no-stream` needs 2.1 s. Container figures include traffic between containers; host-network containers must be skipped.

**With root, TCP and UDP (ran on mercy, bpftrace 0.25, kernel 7.0):** `sudo -A bpftrace -f json net.bt`, only while the page is open, group by pid (comm is the thread's name):
```
kprobe:tcp_sendmsg,kprobe:udp_sendmsg,kprobe:udpv6_sendmsg { @tx[pid] = sum(arg2); }
kprobe:tcp_cleanup_rbuf /(int32)arg1 > 0/ { @rx[pid] = sum((int32)arg1); }
kretprobe:udp_recvmsg,kretprobe:udpv6_recvmsg /(int32)retval > 0/ { @rx[pid] = sum((int32)retval); }
interval:s:1 { print(@tx); print(@rx); clear(@tx); clear(@rx); }
```
girni has no bpftrace (candidate 0.14.0, script untested there). `nethogs -t -C` (0.8.6 / 0.8.8 candidates) is the other way; it captures every packet and needs root or four capabilities.

**systemd accounting:** `IPAccounting` is "only available for system services, not for per-user services" (man 259), is off on both PCs (ran), needs root to switch on, and resets with the unit.
So it gives services and the desktop session as a whole, never single desktop apps. Read with `systemctl show UNIT -p IPIngressBytes -p IPEgressBytes`.

## 6. History by day and month
- **vnstat** (install; candidates 2.13 mercy, 2.9 girni): `vnstat -i IF --json d 31`, `--json m 12`, `--json h 24`. Fields `traffic.day[].date{year,month,day}`, `rx`, `tx` in bytes (source `dbjson.c`).
  Defaults: 5-minute 48 h, hourly 4 days, daily 62 days, monthly 25 months. At first start it adds **every** interface: remove girni's `veth*`, `br-*`, `docker0` afterwards (`vnstat --remove -i NAME`).
- **Until then:** mercy has sysstat on, 10-minute samples, 7 days: `sadf -j /var/log/sysstat/saDD -- -n DEV` (kB = 1024 B) (ran). girni's sysstat is off: nothing is kept.
- **Without install (mine):** the agent writes the interface counters each minute to SQLite with `/proc/sys/kernel/random/boot_id`; history then starts that day.

## 7. Limits by program (root, PIN; none of this was run)
systemd has no network rate property (man 259). `nftables` (mercy 1.1.6, girni 1.0.2) can match a socket's cgroup (`socket cgroupv2 level N`, both man pages), in input and output hooks (kernel 6.8 `nft_socket.c`).
```
nft add table inet vpc_limit
nft 'add chain inet vpc_limit out { type filter hook output priority filter; }'
nft 'add chain inet vpc_limit in  { type filter hook input  priority filter; }'
nft 'add rule inet vpc_limit out socket cgroupv2 level 5 "user.slice/user-1000.slice/user@1000.service/app.slice/NAME.scope" limit rate over 2 mbytes/second drop'
nft 'add rule inet vpc_limit in  socket cgroupv2 level 5 "..." limit rate over 2 mbytes/second drop'
nft -j list table inet vpc_limit     # what is limited
nft delete table inet vpc_limit      # removes every limit
```
- `level` = number of path parts. The rule stores the cgroup's id: after the program restarts it matches nothing, so the agent must re-apply or show "ended".
- The download limit drops packets after they crossed the link (policing). Rules are gone after a reboot.
- Refuse the bot, the agent, ssh, NetworkManager and systemd-resolved. Containers on a bridge are forwarded traffic and are not matched: do not offer it for them.

## 8. Current figures: cost of one sample (ran)
| Read | mercy (16 threads, 576 processes) | girni (64 threads, 1171 processes) |
|---|---|---|
| `/proc` stat, meminfo, net/dev, diskstats, loadavg | 0.13 ms | 7.7 ms (7.2 of it is `eth0`'s counters) |
| the same with psutil (7.1.0 / 6.0.0) | 0.30 ms | 8.2 ms |
| all processes: raw `/proc/PID/stat` | 4.3 ms | 13.5 ms |
| all processes: psutil pid, name, cpu, memory | 22 ms | 83 ms |
| the same plus user and command line | 45 ms | 170 ms |
| NVML by ctypes, 6 values per GPU | 0.46 ms (1 GPU) | 14 to 16 ms (3 GPUs; A2 power read 3.4 ms) |
| `nvidia-smi --query-gpu`, new process | 23 ms, 16 ms CPU | 52 ms, 36 ms CPU |
| AMD sysfs, one sample | 0.15 ms | no AMD |

- NVML calls that returned 0 on every GPU: `UtilizationRates`, `MemoryInfo`, `Temperature`, `PowerUsage`, `FanSpeed`, `ClockInfo`. Binding, if wanted: `nvidia-ml-py` 13.620.70 (2026-12-10, install).
- AMD: pick the card with `device/vendor` = `0x1002` (here `card2`): `gpu_busy_percent`, `mem_info_vram_used/total`, `pp_dpm_sclk`, hwmon `temp1_input`, `power1_input`, `freq1_input`.
  On an APU `power1_input` is the whole chip including the CPU (kernel amdgpu docs). RAPL `energy_uj` is not readable without root (ran).
- CPU use = 1 - (idle + iowait delta) / total delta of `/proc/stat`. `agent.info` shows load average as "processor busy", which is something else.
- NVMe temperature takes 8 ms per drive: read it every 10 s or slower. psutil is not in either venv.

## 9. Charts on a phone
| Library (latest) | Licence | Minified / gzip (measured from jsDelivr) |
|---|---|---|
| **uPlot 1.6.32** (2025-03-14) | MIT | 51 / 22 KB, canvas 2D |
| Smoothie 1.36.1 (2022-07-18) | MIT | 48 KB not minified / 13 KB; runs its own animation-frame loop |
| lightweight-charts 5.4.0 (2026-12-09) | Apache-2.0 | 200 / 63 KB |
| Chart.js 4.6.3 (2026-12-06) | MIT | 222 / 75 KB |
| ECharts 6.1.0 (2026-05-19) | Apache-2.0 | 1122 / 368 KB |

Battery (mine): `u.setData()` once per new sample (1 Hz), 120 points, no animations, one chart per visible card, bundled (no CDN). Stop asking for samples on Telegram `deactivated` / `isActive == false` (Bot API 8.0) and on `visibilitychange`.

## 10. What works where
| Function | mercy | girni |
|---|---|---|
| Speed test, delay, loss | yes; the ceiling is 2.4 GHz Wi-Fi (144 Mbit/s link, -44 dBm) | yes; 1 Gbit/s port |
| Interface rates | `wlp13s0`, `enp12s0` | `eth0` and spare ports |
| Per program, TCP, no root | yes | yes; names only for own processes, cgroup for all |
| Per program, TCP + UDP, root | yes, bpftrace present | install bpftrace |
| Per container | not tried | yes, 19 |
| Day and month | 7 days now; vnstat for more | only after vnstat |
| Limits (root) | not tried | not tried; not for containers |

## 11. Traps
1. The official engine's default ladder asks for 100 MB and 250 MB; here these get 403. Keep each request under 100 MB.
2. Python's default User-Agent gets 403. 3. HTTP delay without the `Server-Timing` subtraction is about 27 ms too high.
4. A test on mercy measures the Wi-Fi link: show band and link rate beside the result. 5. Both PCs share one line.
6. In bpftrace, `int` arguments need `(int32)`: without it my first run reported 111 GB received in 3 s.
7. `ss` misses UDP, short and closed connections, and counts loopback. 8. vnstat picks up every veth at first start.
9. The iperf3 server on girni waits for ever without `timeout`. 10. A cgroup limit goes silent when the program restarts.

## 12. Cannot be done
- Per-program UDP or QUIC without root. Exact per-app totals by day without an always-on root recorder, which neither PC has.
- History from before a recorder, apart from mercy's 7 days. A line measurement above what mercy's Wi-Fi carries.
- Packet loss the engine's way without an own TURN server. A cgroup limit on a bridge container. CPU watts alone on mercy without root.

## 13. To install (nothing for the core)
`vnstat` on both (history); `iperf3` on both (optional LAN test); `bpftrace` on girni (optional, UDP per program); uPlot in the web build.

## 14. For the other parts
- **Agent / collector (a7):** speed test, `ss` sampler and history are tasks of the long-lived agent, not one-shot `agent.py` calls.
- **Network (a4):** agrees on Cloudflare. New here: the 100 MB refusal, `Server-Timing`, streams and time, and `ss` needs no sudo when grouped by cgroup.
- **Security:** speed test is `look` but spends data and fills the office line: add a confirm tap on girni. bpftrace and nft are root and PIN.
- **Screen:** block a speed test while a stream runs. **Chat panel:** last result and today's traffic fit in one line.

## 15. Not confirmed
- Upload not run by me. Whether the 403 at 100 MB depends on the address (issue #138 saw 200 from other networks).
- Ookla's EULA page (fetch refused); the quoted words come from `speedtest.md` inside the 1.3.0 download.
- nft rules, `IPAccounting`, iperf3 and vnstat were not tried. A hook blocked `nft --version` on girni; `apt-cache policy` shows 1.0.2-1ubuntu3 installed. Nothing is left to run there.

## Sources (read 23 December 2026)
- https://registry.npmjs.org/@cloudflare/speedtest (1.17.0 package: README and `dist/speedtest.js`), https://github.com/cloudflare/speedtest/issues/138
- https://developers.cloudflare.com/network-quality/reference/measurement-endpoints/ and https://developers.cloudflare.com/network-quality/
- https://www.cloudflare.com/website-terms/ , https://speed.cloudflare.com/robots.txt
- https://install.speedtest.net/app/cli/ookla-speedtest-1.3.0-linux-x86_64.tgz , https://packagecloud.io/ookla/speedtest-cli
- https://github.com/librespeed/speedtest-cli/releases , https://librespeed.org/backend-servers/servers.php
- https://raw.githubusercontent.com/librespeed/speedtest/master/speedtest_worker.js , https://help.netflix.com/legal/termsofuse
- https://github.com/esnet/iperf/releases , https://manpages.ubuntu.com/manpages/jammy/man1/iperf3.1.html
- https://manpages.ubuntu.com/manpages/jammy/man8/vnstatd.8.html , https://github.com/vergoh/vnstat (v2.9 and v2.13 `cfg/vnstat.conf`)
- https://manpages.ubuntu.com/manpages/jammy/man8/nft.8.html , https://github.com/torvalds/linux/blob/v6.8/net/netfilter/nft_socket.c
- https://docs.kernel.org/gpu/amdgpu/thermal.html , https://core.telegram.org/bots/webapps , https://github.com/leeoniya/uPlot
- https://pypi.org/project/nvidia-ml-py/ , https://ip-ranges.amazonaws.com/ip-ranges.json
