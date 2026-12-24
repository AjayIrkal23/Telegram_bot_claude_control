# Docketrun Assist for Windows: what the owner ordered

Input for the Windows specification (workflow `spec`), which starts when Ubuntu is live. Facts about Windows: `../research/r11-windows-and-installers.md`.
His words stand complete in `../00-USER-PROMPT.md`.

## Fixed

1. A Windows PC is controlled like mercy and girni, from the same app, at the same address, in Telegram, the browser and the installed app.
2. The setup is an `.exe`.
3. **PowerShell, not "terminal"** (23 December): the page, the button and the tab are called PowerShell, and PowerShell is what opens. "As administrator" takes the
   place of "As root". Reading: PowerShell 7 when it is installed, otherwise the Windows PowerShell 5.1 that every Windows 11 has; the page says which one runs.
4. **Every function is Windows' own, nothing Ubuntu-like** (23 December). No page, word, command, path or key of Ubuntu may appear on a Windows PC.
5. Every function is tested in detail, with the same table as on Ubuntu, in a virtual machine first and at the end on one real Windows PC.
6. **The setup asks for the token of the Telegram bot** (23 December). Two ways, both have to work: the same bot on several PCs, or a bot of its own for a PC. "Make sure you handle the Telegram token duplicacy and request
   duplicacy etc. properly": one listener for each token, every tap and message carried out once and on the right PC, nothing lost when the listening PC goes off. The same question in the Ubuntu installer (`.deb`).
7. **The setup asks for everything that is needed** (23 December): public URL of the dashboard, bot token, username and password of the web login, name of the PC, PIN. Each is checked while he types it.
8. **The web asks for username and password first**, then shows all his PCs. The account is made during the installation. (In the app of mercy and girni already, not only on Windows.)
9. **The bot and its Mini App are set up through Telegram's API** as far as Telegram allows it; what only BotFather can do is said with the exact step.
10. **The public URL is optional** (23 December), because others who install this may own no server. Without it only the Telegram bot and its functions are installed; web, installed app, notifications of the app and the
    Mini App (Telegram wants a public HTTPS address for it) stay off. The setup asks for the server URL and says clearly before he goes on without it what will not work. It can be added later.

## What takes the place of what (starting point for the specification, to be checked there)

| On Ubuntu | On Windows |
|---|---|
| terminal, bash or zsh, root | PowerShell, as administrator |
| apt and snap updates | Windows Update, winget and the Microsoft Store |
| systemd services, timers | Windows services, Task Scheduler |
| GNOME settings | the pages of Windows Settings |
| NetworkManager, firewall | Windows network settings, Windows Defender Firewall |
| journal | Event Viewer |
| processes | the processes of Task Manager, with programs at start-up |
| `/`, home folder, mounts, trash | drives `C:`, `D:`, user folders, Recycle Bin |
| Super key, Ctrl+Alt+T | Windows key, Win+R, Win+E, Ctrl+Alt+Del |
| users and sudo | Windows accounts, administrators, UAC |
| lock screen cannot be seen | lock, login and UAC screens can be seen and used |

What Windows does not offer is absent or grey with the reason. The list of what is known so far stands in the research report.

## His decisions before or during that work

- Do clicks on a UAC question need the PIN? (Recommended: yes.)
- A certificate against the "unknown publisher" warning costs about 309 dollars a year; not needed to start.
- One real Windows PC for the last test. His laptop stays out until he says otherwise.
