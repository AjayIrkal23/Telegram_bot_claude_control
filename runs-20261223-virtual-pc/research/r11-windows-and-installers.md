# r11: the virtual PC on Windows 11, and real installers for Windows and Ubuntu

Researched on 23 December 2026. Nothing was built or installed and no PC was changed. The Ubuntu code read here is wave 1 and still growing.

Marks used: **(mine)** is my conclusion or estimate. **(recall)** is from my own knowledge and was not checked today. A date after a link is the
page's own date. Links without a date name the interface; most of them were only checked to resolve.

## Answer in short

- The web app, the front, the door, the protocol and the PIN, device and passkey logic carry over. Everything that touches the PC needs a second
  implementation.
- Recommended: keep Python for the PC side; one LocalSystem service (the place of vpc-root) that starts helpers in the desktop session; capture by
  DXGI Desktop Duplication through GStreamer; a thin `setup.exe` made on mercy with NSIS; one amd64 `.deb` for 22.04 and 26.04; unsigned at first.
- Windows allows one thing the Ubuntu side leaves out: showing and controlling the lock screen, the login screen and UAC prompts.
- Windows cannot unlock by command, and several settings have no supported interface.
- Without a real Windows PC, Wi-Fi, Bluetooth, GPU encoding and sound stay unproven.

## 1. What carries over

### Unchanged or nearly so

| Part | State | Evidence |
|---|---|---|
| Front on the server | unchanged; a change only for easy joining (section 4) | it copies bytes (contracts 3) |
| Door (Go) | **compiles for Windows today** (`GOOS=windows go build` and `go vet`, no errors; 8.2 MB stripped). Never run there | three changes: dial a named pipe instead of a Unix socket (`main.go:51`, [go-winio](https://github.com/microsoft/go-winio)), folders (`config.go:66`), and reload without `SIGHUP`, which Windows never delivers |
| Protocol, sealing, signatures, Telegram `init_data` | unchanged | `common/protocol.py` has no system calls; `root/auth/**` (1,460 lines) uses no Linux call |
| Registry format and argument check | mostly | **`registry._path` refuses every Windows path** (it demands a leading `/`); texts vary by PC name and levels by `shared`, neither by OS |
| Web app | unchanged apart from texts such as `sudo vpc pair` | it draws what `ready` and the topics say |

Rough count of the Python written so far (9,400 lines): 54 % has no Linux-only call, 14 % has one to three, 32 % needs rework. It is a pattern
search, so take it as an indication.

Two blockers in the present design:

- asyncio has no Unix sockets and no `add_signal_handler` on Windows
  ([Python docs 3.15](https://docs.python.org/3/library/asyncio-platforms.html)). Door to agent works with aiohttp's
  [`NamedPipeSite`](https://docs.aiohttp.org/en/stable/web_reference.html). Agent to root service cannot use asyncio's pipe server, because it
  creates the pipe with no security descriptor ([CPython source](https://github.com/python/cpython/blob/3.14/Lib/asyncio/windows_events.py)), and the
  default lets other users only read ([Microsoft, 15 Apr 2025](https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipe-security-and-access-rights)).
  It needs pywin32 or ctypes with an explicit DACL.
- `ptybridge.py` (pty, termios, tmux), `common/files/**` (`dir_fd`, `O_NOFOLLOW`) and `protect.py` (systemd, `/proc`) need Windows versions.

### Screen, input, clipboard

- **Session 0.** Services cannot touch the desktop
  ([Microsoft, 15 Apr 2025](https://learn.microsoft.com/en-us/windows/win32/services/interactive-services)). The working pattern, read in
  [Sunshine's service](https://github.com/SunshineStream/Sunshine/blob/HEAD/tools/sunshinesvc.cpp): the service copies its own SYSTEM token, sets the
  console session id, and starts the worker with `CreateProcessAsUser`; it starts it again when the console session changes. RustDesk launches into
  the session with the token of `winlogon.exe`.
- **Capture** must be DXGI Desktop Duplication. Only a LocalSystem process may duplicate the secure desktop; one duplication per output per
  process and at most four processes per session
  ([DuplicateOutput, 22 Feb 2024](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_2/nf-dxgi1_2-idxgioutput1-duplicateoutput)). Other
  remote tools count against the four. Windows.Graphics.Capture does not show UAC prompts (third-party reports, not Microsoft).
- **GStreamer works here too.** `d3d11screencapturesrc` uses DXGI by default
  ([docs](https://gstreamer.freedesktop.org/documentation/d3d11/d3d11screencapturesrc.html)) and calls `OpenInputDesktop` and `SetThreadDesktop`
  before duplicating ([source, main branch](https://github.com/GStreamer/gstreamer/blob/main/subprojects/gst-plugins-bad/sys/d3d11/gstd3d11dxgicapture.cpp)).
  The official Windows wheels 1.28.10 (12 to 18 Dec 2026, [PyPI](https://pypi.org/project/gstreamer-bundle/)) contain `d3d11`, `nvcodec`,
  `amfcodec`, `qsv`, `mediafoundation`, `webrtc`, `nice`, `wasapi2`, `vpx`, `openh264`, `opus` and the `GstWebRTC` typelib. The binding wheel of
  that version exists only for **CPython 3.13** on x64. So `vpc-screen` keeps its frame format, message loop and WebRTC code, with a new source,
  encoder, input and clipboard backend.
- **Input:** `SendInput`, from a thread attached to the input desktop. UIPI blocks a lower process from typing into a higher one and does not say
  that this was why ([1 Jul 2025](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput)); as SYSTEM this does not bite
  (mine). `KEYEVENTF_UNICODE` types any text, so the clipboard need not be overwritten as on Linux (recall). Ctrl+Alt+Del needs
  [`SendSAS`](https://learn.microsoft.com/en-us/windows/win32/api/sas/nf-sas-sendsas) from a service and a local policy that allows it.
- **Clipboard:** Win32 clipboard in the user's session. **Sound:** WASAPI loopback (`wasapi2src`).
- **Unlock:** Windows has no call that unlocks; `LockWorkStation` only locks. He types the password or Hello PIN on the live lock screen.
  `power.unlock` in its present form is dropped there, and "lock again when he leaves" becomes "lock if it was locked when the view started" (mine).
- **Security point to decide (mine):** input on the secure desktop can approve a UAC prompt, so `screen.open` (level U) would be a way to
  administrator. Also, on the direct path the WebRTC stack would run inside a SYSTEM process.

### Terminal

ConPTY ([`CreatePseudoConsole`](https://learn.microsoft.com/en-us/windows/console/creating-a-pseudoconsole-session), 5 Aug 2025; Windows 10 1809
and later, recall). Closing it ends every attached process, so surviving a lost connection, an agent restart or an update needs **a long-lived
holder process** that keeps the ConPTY and a screen buffer: the part tmux plays now. Two choices: our own holder, or
[psmux](https://github.com/psmux/psmux) (MIT, v3.4.0 of 13 Oct 2026), which speaks tmux commands over ConPTY with one detached server per terminal
session and a key file on loopback TCP. psmux was not tried, least of all started from a service. Python binding:
[pywinpty](https://github.com/andfoy/pywinpty) (MIT).

- As user: the user's token. A holder started outside the login session should survive log-out (mine). Before anyone has logged in this needs an
  S4U logon (no password, no network credentials,
  [Microsoft blog](https://learn.microsoft.com/en-us/archive/blogs/winsdk/logon-as-a-user-without-a-password)); not tried.
- As root: a ConPTY owned by the service, as LocalSystem (mine). An "elevated as the user" shell through the linked token is the other way, but
  [Administrator protection](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/administrator-protection/)
  (2 Dec 2026: available since KB5120998 of August, off by default, on for organisations that apply Microsoft's security baselines since October)
  elevates through a hidden separate account, so do not build on the linked token (mine).

### The rest

| Area | Windows interface | Catch or cannot |
|---|---|---|
| Services | SCM: [`EnumServicesStatusEx`](https://learn.microsoft.com/en-us/windows/win32/api/winsvc/nf-winsvc-enumservicesstatusexw), `ChangeServiceConfig`, `sc.exe` | protected services (Defender and the like) refuse even SYSTEM (recall); mask becomes "disabled" |
| Processes | Toolhelp or `psutil`, `TerminateProcess`, priority classes | six classes, not nice values; protected processes cannot be ended; disk priority has no documented call (recall) |
| Logs, timers | Event Log (`Get-WinEvent`), [Task Scheduler](https://learn.microsoft.com/en-us/windows/win32/taskschd/task-scheduler-start-page) | |
| Containers, pm2 | only when Docker Desktop or Node is installed | |
| Updates | [Windows Update Agent API](https://learn.microsoft.com/en-us/windows/win32/wua_sdk/using-the-windows-update-agent-api) | |
| Installed programs | registry Uninstall keys, `Get-AppxPackage`, winget | the winget CLI is **not supported as SYSTEM**; the `Microsoft.WinGet.Client` module works there for machine-wide apps ([20 Jul 2026](https://learn.microsoft.com/en-us/windows/package-manager/winget/troubleshooting)) |
| Wi-Fi | Native Wifi ([`wlanapi`](https://learn.microsoft.com/en-us/windows/win32/api/wlanapi/nf-wlanapi-wlanconnect)), `netsh wlan` | scanning and the current network need Location consent ([6 Jun 2025](https://learn.microsoft.com/en-us/windows/win32/nativewifi/wi-fi-access-location-changes)); how a service is treated is not said |
| IP, DNS, way back | [NetTCPIP](https://learn.microsoft.com/en-us/powershell/module/nettcpip/new-netipaddress) module | **no checkpoint like NetworkManager's**: save the state, arm a scheduled task that restores it after 60 s unless cancelled (mine) |
| Firewall | [NetSecurity](https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule) module | the web path needs no rule, because the PC only dials out; the direct screen path likely needs one inbound UDP rule (mine) |
| Bluetooth | [`Radio`](https://learn.microsoft.com/en-us/uwp/api/windows.devices.radios.radio.setstateasync) (21 Nov 2025), [`DeviceInformationCustomPairing`](https://learn.microsoft.com/en-us/uwp/api/windows.devices.enumeration.deviceinformationcustompairing), from Python through PyWinRT (MIT, Nov to Dec 2026) | no simple connect or disconnect of audio devices; [ToothTray](https://github.com/m2jean/ToothTray) does it through a driver property. No trust or block (recall) |
| Sound | Core Audio ([`IAudioEndpointVolume`](https://learn.microsoft.com/en-us/windows/win32/api/endpointvolume/nn-endpointvolume-iaudioendpointvolume)), `pycaw` (MIT) | changing the default device uses the undocumented `IPolicyConfig` (Sunshine ships `PolicyConfig.h`); moving one program to another device has no documented call (recall); no PulseAudio-style profiles or ports |
| Media keys and titles | [`GlobalSystemMediaTransportControlsSessionManager`](https://learn.microsoft.com/en-us/uwp/api/windows.media.control.globalsystemmediatransportcontrolssessionmanager) | user session |
| Displays | [`SetDisplayConfig`](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setdisplayconfig) | scale (125 %, 150 %) and night light have no documented call (recall). Brightness is easier than on Linux: [WMI](https://learn.microsoft.com/en-us/windows/win32/wmicoreprov/wmimonitorbrightnessmethods) for built-in panels, DDC/CI calls for monitors (recall) |
| Power and lock | [`InitiateSystemShutdownEx`](https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-initiatesystemshutdownexw), `powercfg`, [`LockWorkStation`](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-lockworkstation) (from the session) | a sleeping PC is unreachable; wake-on-LAN as now |
| Users | [`NetUserAdd`](https://learn.microsoft.com/en-us/windows/win32/api/lmaccess/nf-lmaccess-netuseradd) and related | Microsoft-account passwords cannot be changed locally (recall) |
| Printers, drives, camera | [PrintManagement](https://learn.microsoft.com/en-us/powershell/module/printmanagement/get-printer), Storage module, `manage-bde`, Media Foundation | |
| Temperatures, fans | no general interface | needs a kernel driver; Defender flags the common WinRing0 one ([Microsoft](https://support.microsoft.com/en-us/windows/security/threat-malware-protection/microsoft-defender-antivirus-alert-vulnerabledriver-winnt-winring0)). Leave it out; NVIDIA figures come from NVML |
| Files | Win32 files with reparse-point checks, [`IFileOperation`](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nn-shobjidl_core-ifileoperation) for the Recycle Bin | owners and modes are ACLs; "chmod" has no counterpart |
| Notifications | send: toast. Read others': [`UserNotificationListener`](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/app-notifications/notification-listener) (17 Jul 2026) | reading needs a capability, consent and a package identity, whose package **must be signed** with a certificate the PC trusts ([3 Oct 2026](https://learn.microsoft.com/en-us/windows/apps/desktop/modernize/grant-identity-to-nonpackaged-apps)) |
| Default apps | none | the call for it is "not intended for use" since Windows 8 ([SetAppAsDefault](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-iapplicationassociationregistration-setappasdefault)); open Settings on the live screen |
| GNOME settings rows | a new, much shorter list (registry, `SystemParametersInfo`) | most of the present rows have no counterpart (mine) |

## 2. The two trust levels

| Linux | Windows |
|---|---|
| `vpc-root`, root service with fixed verbs and PIN | one service running as **LocalSystem**, same fixed verbs, same PIN, audit and device code. It is also the only part that may get a user's token ([`WTSQueryUserToken`](https://learn.microsoft.com/en-us/windows/win32/api/wtsapi32/nf-wtsapi32-wtsqueryusertoken), 1 Jul 2025) |
| `vpc-agent`, user service that runs without a login | (mine) door and agent as a second service under a **virtual service account** with few rights ([service accounts](https://learn.microsoft.com/en-us/windows/win32/services/service-user-accounts)), plus helpers that the LocalSystem service starts in the session: screen (SYSTEM) and user helper (user token) for clipboard, sound, windows, apps, files and terminals. Running the agent "as the user" without a login would need his stored password |
| `SO_PEERCRED` | named pipe with a DACL that names exactly the agent's SID, then check the caller's token ([`GetNamedPipeClientProcessId`](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getnamedpipeclientprocessid), [`ImpersonateNamedPipeClient`](https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-impersonatenamedpipeclient)); set `FILE_FLAG_FIRST_PIPE_INSTANCE`. [Tailscale](https://github.com/tailscale/tailscale/blob/HEAD/safesocket/pipe_windows.go) identifies its callers by token in the same way, with a DACL that admits all local users |
| mode 0600, root-owned `/opt/vpc` | code under `C:\Program Files` (only administrators write); state under `%ProgramData%` in a folder the installer creates with its own DACL and whose owner it checks, because users may create folders there (recall). [DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) with machine scope is no barrier between local users; the DACL is |
| systemd units, restart, scopes, timers, linger | SCM with [recovery actions](https://learn.microsoft.com/en-us/windows/win32/api/winsvc/nf-winsvc-changeserviceconfig2w), job objects for process trees, Task Scheduler for the 60 s dead man's switch; services start before login by nature |
| `sudo vpc ...` | `vpc` from an elevated prompt |

A login that is an administrator can turn itself into SYSTEM, so the Linux sentence holds: the PIN guards against outsiders, not against programs
already running on the PC (mine).

## 3. Language and runtime

| | Python (the project's) | Go | .NET |
|---|---|---|---|
| Reuses | protocol, registry, auth, agent core, screen loop | door only | nothing |
| Windows interfaces | pywin32, ctypes, PyWinRT, `gi` | `x/sys/windows`, go-winio; WinRT and COM are awkward | best |
| Size | CPython 3.13 embeddable 12 MB, a few MB of libraries, GStreamer about 90 MB | 8 MB per program; the screen still needs GStreamer or new code | self-contained is tens of MB (estimate); Native AOT has no built-in COM ([3 Dec 2026](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/)) |
| False alarms | PyInstaller programs are often flagged (user reports); the python.org `python.exe` is signed by its publisher (recall) | [common](https://go.dev/doc/faq), says Go itself | rare (recall) |

**Recommendation (mine): Python**, shipped as the python.org embeddable package with the libraries copied beside it, **not** PyInstaller. Two
implementations of the PIN, seal and level code in two languages would drift, and that is the code where drift costs most. Host the service with
pywin32 or with [WinSW](https://github.com/winsw/winsw) (MIT, v2.15.0, 12 Dec 2026). The door stays Go. The payload can be assembled on Ubuntu:
`pip install --platform win_amd64 --only-binary=:all: --target` for the libraries (recall) and `GOOS=windows` for the door (tried).

A service starts without a logged-in user in every language. What needs a user (his files, clipboard, sound, windows) waits for a session, apart
from the S4U case above.

## 4. Installers

### Windows

| Tool | Builds on Ubuntu | Licence and cost | Verdict (mine) |
|---|---|---|---|
| [NSIS](https://nsis.sourceforge.io/) | yes, natively (`apt` has 3.10 on 26.04; 3.12 is newer upstream) | zlib, free | **use this** |
| [Inno Setup](https://jrsoftware.org/isinfo.php) 7.1.1 (28 Oct 2026) | under Wine only, not an official way (recall); mercy has Wine 11 | free to use; commercial users are asked to buy a licence (about EUR 145, reseller price) | nicer to write; take it if builds move to Windows |
| [WiX](https://github.com/wixtoolset/wix) 7 (MSI) | not confirmed | MS-RL plus a [maintenance fee](https://github.com/wixtoolset/issues/issues/8974) when used to earn money (from USD 10 a month; small earners exempt in v7) | no gain here |
| MSIX | no | must be signed; services need restricted capabilities | no |

Keep the installer thin and put the logic in the program (`vpc service install`, `vpc join`), so it is testable and the same on both systems:

- files to `C:\Program Files\VirtualPC`; services with recovery; firewall rule; uninstall entry in Settings;
- silent: `setup.exe /S /JOIN=<code>`;
- removal: services, helpers, scheduled tasks, rules, files; state only with `/PURGE`, as `uninstall.sh` does;
- **self-update:** the running service cannot overwrite itself. It downloads the new setup, checks **our own Ed25519 signature** and runs it
  silently; terminal holders must survive. Tailscale checks its downloads with its own signatures
  ([`clientupdate/distsign`](https://github.com/tailscale/tailscale/tree/HEAD/clientupdate/distsign)). The signing key stays on mercy. An updater
  that pulled from GitHub by itself would break the rule of install.md 1 (read before install, because girni's login can push) (mine).

### Signing

- **Unsigned:** a downloaded file gets "Windows protected your PC", then "Run anyway"
  ([SmartScreen, 17 Aug 2026](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation)). **Smart App Control**, where
  it is on, blocks unsigned executables that have no reputation, downloaded or not (same page). It can be switched off and, since an April 2026
  update, on again (third-party reports; an October update broke the switch on some PCs for a while).
- **A certificate does not remove the first warning.** Reputation builds over downloads, EV no longer skips it
  ([10 Nov 2026](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options)). With a few installs it may never build
  (mine). Signing gives a publisher name, passes Smart App Control and allows the notification package.
- **Azure Artifact Signing**, about USD 9.99 a month: individuals only in the USA and Canada; organisations in a list of countries that **does not
  include India** ([quickstart, 20 Nov 2026](https://learn.microsoft.com/en-us/azure/artifact-signing/quickstart); the list is longer than on the page
  above, and I take the newer one). Needs an Azure subscription and identity validation (1 to 30 business days for an organisation). The machines
  run India time, so expect it to be closed to him (mine).
- **A certificate authority:** [SSL.com individual validation](https://www.ssl.com/products/software-integrity/code-signing/iv/) USD 129 a year,
  government ID, 3 to 5 days; the key must sit in hardware: a token (USD 379 from them) or their
  [eSigner cloud](https://www.ssl.com/guide/esigner-pricing-for-code-signing/) (USD 180 a year for 20 signatures a month). Seen 23 Dec 2026.
  [Jsign](https://github.com/ebourg/jsign) signs with eSigner or Azure from Ubuntu.
- **Start without** (mine). It is his own software on his own PCs.

### Ubuntu `.deb`

One `Architecture: amd64` package for 22.04 and 26.04 is possible:

- **Python is the obstacle:** 3.10 against 3.14. 22.04 has `python3-aiohttp` 3.8.1 and no `python3-dbus-fast`, so Ubuntu's packages cannot serve the
  agent. Put wheels for `cp310` and `cp314` inside the package (no network in `postinst`). 24.04 would need a third set.
- `Depends`: `python3`, `python3-cryptography`, `python3-gi`, `tmux`, the three GStreamer packages of install.md 1 and what the screen uses already.
- Root service: `dh_installsystemd`. User unit:
  [`dh_installsystemduser`](https://manpages.ubuntu.com/manpages/jammy/en/man1/dh_installsystemduser.1.html) enables it **for every user**; on
  girni's shared login and on mercy limit it (`ConditionUser=`, or enable for the chosen user in `postinst`). Restart of user units on upgrade needs
  care.
- The token, owner ids and PIN do not belong in the package; `vpc join` writes them afterwards. The GNOME extension goes to
  `/usr/share/gnome-shell/extensions`.
- Updates: same self-update as Windows (signed manifest, then `apt-get install ./file.deb`), or an own apt repository. The repository is private and
  the server holds only the front, so the former is simpler (mine).
- Whether a double click installs a local `.deb` on 26.04 was not confirmed. `sudo apt install ./vpc.deb` always works.

### Joining a new PC

Today (install.md 6): edit `pcs.json`, make a key on mercy, change the server app's environment and labels and redeploy (production), reinstall every
other PC, add DNS records, pair. A few clicks need these changes (all mine, none built):

1. **Front** accepts a PC key that carries a signature by an owner key on mercy, so a new PC needs no redeploy.
2. **Traefik** matches `pc` and `pc-*` by
   [`HostSNIRegexp`](https://doc.traefik.io/traefik/reference/routing-configuration/tcp/routing/rules-and-priority/) once, never `*`.
3. **PC list** (`config.json`, `origins`, the CSP's `connect-src`) comes from mercy at run time instead of from each install.
4. In the app: "Add a PC" gives a one-time code. On the new PC: run setup, paste the code. The door gets its certificate by itself; he sets the PIN
   on the phone.
5. **Stays by hand:** the CAA and A records at BigRock (whether BigRock has an API was not checked).

Items 1 and 2 are one change to production and need his word. A new PC without the bot also needs a way to send notices: either the bot token on it,
which widens who holds it (security.md 1), or relaying through mercy (better, mine).

## 5. Testing without his laptop

**A Windows 11 VM on mercy.** Seen today: KVM, QEMU 10.2.1 and OVMF present, `swtpm` not installed (needed for the TPM 2.0 that Windows 11 asks
for), 16 threads, 29 GiB with 13 available, 116 GB free disk. Windows 11 needs 4 GB and 64 GB (recall); give it 6 GB and run no heavy build beside
it (mine).

**Licence:** [Windows 11 Enterprise evaluation](https://www.microsoft.com/en-us/evalcenter/evaluate-windows-11-enterprise), 26H2 ISO, free for 90
days, registration needed, meant for evaluation; after expiry the PC shuts down every hour.

| Can be tried in the VM | Only real hardware shows |
|---|---|
| installer, silent mode, removal, self-update; services, session 0; lock, login and UAC screens; Ctrl+Alt+Del; restarts; ConPTY and survival; SmartScreen, Smart App Control, Defender; IP change with way back (virtual card); software encoding; snapshots to go back | Wi-Fi and its location consent; Bluetooth (a cheap USB adapter passed through would cover part); NVENC, AMF, Quick Sync; real sound devices; monitor scaling and DDC; sleep and wake |

- **First thing to try:** whether Desktop Duplication works on the VM's display driver, and with several monitors. No source settled it. Fallback:
  [Virtual-Display-Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver) (MIT, 3 Dec 2026).
- **GPU passthrough:** not practical. All three monitors hang on the RTX 3050. The Ryzen's graphics is idle and in its own IOMMU groups, but passing
  it through is fragile (recall) and needs a boot change and restart.
- **GitHub Actions:** Windows runners are administrators with **UAC disabled**
  ([docs](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)); 2 cores and 8 GB for a private repository. Good for unit
  tests, ConPTY, services and silent install and removal; no UAC prompts, no restart inside a job (mine), no Wi-Fi, Bluetooth or GPU.
  [USD 0.010 a minute](https://docs.github.com/en/billing/reference/actions-runner-pricing); the free plan's USD 12 a month is about 1,200 Windows
  minutes. Whether a runner's desktop can be captured is disputed in third-party reports.

## 6. Open source

| Project | Licence, latest | Use |
|---|---|---|
| [Sunshine](https://github.com/SunshineStream/Sunshine) (the old `LizardByte` address redirects) | GPL-3.0, 15 Sep 2026 | **learn**: service, SYSTEM helper, desktop following, DXGI, audio |
| [RustDesk](https://github.com/rustdesk/rustdesk) | AGPL-3.0, 1.5.5, 8 Dec 2026 | **learn**: login screen, desktop selection, input |
| [MeshAgent](https://github.com/Ylianst/MeshAgent) / [MeshCentral](https://github.com/Ylianst/MeshCentral) | Apache-2.0 (file headers for the agent), 1.3.3 of 23 Dec 2026 | **learn or borrow**: Windows KVM |
| [Tailscale](https://github.com/tailscale/tailscale) | BSD-3, 1.106.7, 16 Dec 2026 | **borrow**: service, pipe identity, signed self-update |
| [go-winio](https://github.com/microsoft/go-winio), [WinSW](https://github.com/winsw/winsw), [psmux](https://github.com/psmux/psmux), pywinpty, PyWinRT, pycaw | MIT | **use** |
| [GStreamer](https://gstreamer.freedesktop.org/) 1.28 | LGPL; the x264 wheel is GPL | **use**; leave x264 out |

The projects whose dates were read had a release or commits in the last months. GPL and AGPL code may be read, not copied, unless this project takes
the licence (mine).

## 7. Size of the work

The Ubuntu side is 13 packages (P0 to P12). For Windows and the installers (mine, estimate):

| W | Package | Builder | Risk | Carries over |
|---|---|---|---|---|
| 0 | Shared code per OS: registry, paths, protected list, file operations | Opus | medium | format, validation |
| 1 | Service and trust: pipes, DACLs, state, session watcher, helpers; door changes | Opus | high | `root/auth`, audit logic, door |
| 2 | Agent core on Windows | Sonnet | medium | most of it |
| 3 | Screen, input, clipboard, sound capture | Opus | **highest** | frame format, WebRTC, app view |
| 4 | Terminal holder and files | Opus | high | app pages |
| 5 | Processes, services, power, updates, programs, users, logs | Opus | high | app pages |
| 6 | Network, firewall, way back, Wi-Fi | Opus | high | app pages |
| 7 | Bluetooth, sound, media, printers, drives, camera | Opus | high | app pages |
| 8 | Displays, windows, apps, notifications, Windows settings list | Sonnet | medium | app pages |
| 9 | Web differences | Sonnet | low | almost all |
| 10 | `setup.exe`, self-update, signing hook | Opus | high | |
| 11 | `.deb` and the join flow, front change | Opus | high | `install.sh` steps |
| 12 | VM, CI, end to end | Opus | medium | tests of protocol and app |

**13 packages, 10 of them Opus, roughly two thirds of the Ubuntu volume**, with more risk per line because the hardware parts cannot be proven. A
useful first slice is W0 to W4, W10 and W12: screen, terminal and files with an installer. W11 is what Ubuntu needs and does not depend on Windows.

**Cheap now, while the Ubuntu packages are still being written** (mine): put agent-to-root and door-to-agent transport behind one function; let the
path check depend on the PC's OS; add `os` to `pcs.json`; let the door reload on a line over stdin instead of `SIGHUP`.

## 8. Costs

| Item | Price (seen 23 Dec 2026) |
|---|---|
| Start: NSIS, unsigned, evaluation VM | nothing |
| Signing later from Ubuntu | SSL.com USD 129 + eSigner USD 180 = about USD 309 a year; or certificate plus USD 379 token |
| GitHub Actions Windows | free up to about 1,200 minutes a month, then USD 0.010 a minute |
| USB Bluetooth or Wi-Fi adapter for the VM (optional) | small, not priced |
| Traffic | per PC as in SPEC.md 1, from the same free 100 GB |

## 9. What cannot be had on Windows

- Unlocking by a button. He types on the live lock screen.
- Changing default apps. No supported way for display scale, night light, default sound device or moving a program's sound (recall, apart from
  `IPolicyConfig`).
- Temperatures and fans without a kernel driver.
- The GNOME settings, one for one; the tmux terminals as they are (psmux or our holder stands in).
- Stopping protected services and processes.
- Reading other programs' notifications without a signed package.
- Instant trust for a downloaded installer, at any certificate price.

## 10. Not confirmed, and what would change the answer

- Nothing was run on Windows. The door was only compiled; GStreamer's capture as SYSTEM on the secure desktop is read from source and documents.
  A one-day trial in the VM (service, helper, capture of the UAC screen) should come before W3 is planned (mine). If it fails, the screen part is
  written in C++ or Rust after Sunshine or RustDesk.
- psmux under a service, Wi-Fi consent for services, Desktop Duplication in the VM, winget listing as SYSTEM: untried.
- Which Windows PC is meant, and its edition and hardware, is unknown. A laptop raises sleep and battery; an NVIDIA card changes the encoder; a
  standard (non-administrator) login changes what "as root" means.
- If he has a company in a listed country, or is in the USA or Canada, Azure signing (about USD 120 a year) replaces SSL.com.
- If the app is ever given to others, signing, licences (GPL parts, Inno Setup, WiX fee) and the front's enrolment need a fresh look.

Checks run for this report: the Windows cross-compile and `go vet` of the door (Go's build cache only), read-only looks at mercy's hardware and
package lists, and public downloads of source files and wheel file lists into the session's scratchpad.
