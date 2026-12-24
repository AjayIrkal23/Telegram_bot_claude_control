"""Processes, services, containers, packages, power and users."""
from ..protect_rules import DESKTOP_SHARED
from . import action as a

_PID = {"pid": "int", "start": "int"}
_SIG = _PID | {"sig": "enum(term|kill)"}
_UNIT = {"unit": "str(200)", "op": "enum(start|stop|restart|enable|disable|mask|unmask)"}
_BOX = {"id": "str(64)", "op": "enum(start|stop|restart)"}
_DELAY = {"delay_min": "enum(0|1|5|15|60)"}
_NAME = {"name": "str(32)"}
_ON = {"on": "bool"}
_END = "End {name} (pid {pid}) on {pc}?"
_STOP = {"op": ["stop", "disable"]}
_LOGOUT = ("Log out? Apps close and the PC waits at the login screen. From here you reach its screen, windows and "
           "desktop settings again only when somebody logs in at the PC or it is restarted.")
_SHARED = {"shared": True}
_UPDATES = "Turn automatic updates {on} on {pc}?"
_DESKTOP = ("desktop",)

ACTIONS = [
    a("proc.signal", "U/A", "End a program", "processes", _SIG, "kill process task", ask="tap", before=_END,
      after="Signal sent."),
    a("proc.signal_any", "R/R", "End any program", "processes", _SIG, "kill process task root", ask="tap",
      before=_END, after="Signal sent."),
    a("proc.protected", "D/R", "End a protected program", "processes", _SIG, "kill process task", ask="hold",
      before="End {name} on {pc}? {why}", after="Signal sent."),
    a("proc.nice", "U/A", "Change priority", "processes", _PID | {"nice": "int(-20..19)"}, "nice slower"),
    a("proc.nice_any", "R/R", "Change any priority", "processes", _PID | {"nice": "int(-20..19)"}, "nice root"),
    a("proc.ionice", "U/A", "Change disk priority", "processes", _PID | {"class": "enum(idle|best)"}, "ionice"),
    a("svc.user", "U/A", "Start or stop a user service", "services",
      {"unit": "str(200)", "op": "enum(start|stop|restart|enable|disable)"}, "systemd unit daemon", ask="tap",
      ask_if=_STOP, before="{op} {unit} on {pc}?"),
    a("svc.system", "R/R", "Start or stop a system service", "services", _UNIT, "systemd unit daemon", ask="tap",
      before="{op} {unit} on {pc}?"),
    a("svc.protected", "D/R", "Change a protected service", "services", _UNIT, "systemd unit daemon", ask="hold",
      before="{op} {unit}? {why}"),
    a("container.op", "R/R", "Start or stop a container", "containers", _BOX, "docker compose", ask="tap",
      ask_if={"op": ["stop"]}, before="{op} {name} on {pc}?", needs=("docker",)),
    a("container.protected", "D/R", "Change a protected container", "containers", _BOX, "docker compose",
      ask="hold", before="{op} {name}? {why}", needs=("docker",)),
    a("pm2.op", "U/A", "Start or stop a PM2 app", "services",
      {"id": "int(0..9999)", "name": "str(100)", "op": "enum(start|stop|restart)"}, "node process manager",
      ask="tap", ask_if={"op": ["stop", "restart"]}, needs=("pm2",), shared="D",
      before={"mercy": "{op} {name} on {pc}?",
              "girni": "{op} {name}? Colleagues use it: counting or uploads wait until it runs again.",
              "*": "{op} {name} on {pc}?"}),
    a("pkg.simulate", "L/A", "See what a package change does", "updates",
      {"op": "enum(upgrade|install|remove)", "names": "list(str,200)?"}, "apt dry run", log=False),
    a("pkg.apt.refresh", "R/R", "Check for updates", "updates", words="apt update refresh", job=True),
    a("pkg.apt.upgrade", "D/R", "Upgrade packages", "updates", {"names": "list(str,500)?"}, "apt update upgrade",
      ask="hold", before="Upgrade {n} packages on {pc}? {warning}", job=True),
    a("pkg.apt.install", "D/R", "Install packages", "updates", {"names": "list(str,50)"}, "apt program software",
      ask="hold", before="Install {list}?", job=True),
    a("pkg.apt.remove", "D/R", "Remove packages", "updates", {"names": "list(str,50)"}, "apt uninstall software",
      ask="hold", before="Remove {list}?", job=True),
    a("pkg.snap.refresh", "R/R", "Update snaps", "updates", {"name": "str(60)?"}, "snap refresh", ask="tap",
      before="Update snaps on {pc}?{note}", job=True, shared="D"),
    a("pkg.snap.install", "D/R", "Install a snap", "updates", {"name": "str(60)", "classic": "bool?"},
      "snap program software", ask="hold", before="Install the snap {name} on {pc}?", job=True),
    a("pkg.snap.remove", "D/R", "Remove a snap", "updates", {"name": "str(60)"}, "snap uninstall", ask="hold",
      before="Remove the snap {name} from {pc}?", job=True),
    a("pkg.firmware.update", "D/R", "Update firmware", "updates", {"device": "str(64)"}, "bios uefi fwupd",
      ask="hold", before="Update firmware? Do not switch {pc} off while it runs.", job=True),
    a("power.lock", "U/A", "Lock the screen", "power", words="lock desktop", needs=_DESKTOP, ask="tap",
      ask_if=_SHARED, before="Lock the screen of {pc}?{note}", after="Screen locked."),
    a("power.unlock", "D/A", "Unlock the desktop", "power", words="unlock screen", ask="hold", needs=_DESKTOP,
      before="Unlock {pc}'s desktop? Anybody at the screen can use it."),
    a("power.screen_off", "U/A", "Screens off", "power", words="blank monitor sleep", needs=_DESKTOP, ask="tap",
      ask_if=_SHARED, before="Switch the screens of {pc} off?{note}"),
    a("power.screen_on", "U/A", "Screens on", "power", words="wake monitor", needs=_DESKTOP),
    a("power.profile", "U/A", "Power mode", "power", {"name": "enum(performance|balanced|power-saver)"},
      "battery speed fan"),
    a("power.impact", "U/A", "What stops with the PC", "power", words="running users", log=False),
    a("power.logout", "D/A", "Log out", "power", words="sign out session", ask="hold", needs=_DESKTOP,
      before={"mercy": _LOGOUT, "*": _LOGOUT, "girni": _LOGOUT + DESKTOP_SHARED}),
    a("power.reboot", "D/R", "Restart", "power", _DELAY, "reboot", guard="count", ask="hold",
      before={"mercy": "Restart mercy? It waits for the disk password at its own keyboard. You cannot bring it back "
                       "from here.",
              "girni": "Restart girni? These programs stop: {list}. The two in terminal windows do not start again "
                       "by themselves.",
              "*": "Restart {pc}?"}),
    a("power.off", "D/R", "Switch off", "power", _DELAY, "shut down poweroff halt", guard="count", ask="hold",
      before={"mercy": "Switch mercy off? It cannot be switched on from here.",
              "girni": "Switch girni off? The signal from mercy that should switch it on again has never been tried, "
                       "so it may stay off until somebody presses its button.",
              "*": "Switch {pc} off?"}),
    a("power.cancel", "U/R", "Cancel the restart or switch-off", "power", words="abort shutdown",
      after="Cancelled."),
    a("power.wake", "U/A", "Switch another PC on", "power", {"name": "str(20)"}, "wake on lan magic packet",
      ask="tap", needs=("wake",), after="Signal sent.",
      before="Switch {name} on? {pc} sends it a signal over the local network. This has never been tried: if {name} "
             "does not answer after 3 minutes, somebody has to press its button."),
    a("user.add", "D/R", "Add a user", "users", _NAME | {"full": "str(64)?", "admin": "bool"}, "account new",
      ask="hold", before="Add the user {name} to {pc}?{note}"),
    a("user.delete", "D/R", "Delete a user", "users", _NAME | {"remove_files": "bool"}, "account remove",
      ask="hold", before="Delete the user {name} from {pc}? Deleting their files is {remove_files}."),
    a("user.admin", "D/R", "Change administrator rights", "users", _NAME | _ON, "sudo account", ask="hold",
      before="Turn administrator rights of {name} {on} on {pc}?"),
    a("user.password", "D/R", "Change a password", "users", _NAME, "account secret", ask="hold",
      before="Change the password of {name} on {pc}?"),
    a("sys.autologin", "D/R", "Automatic login", "users", _ON, "password boot", ask="hold",
      before="Turn automatic login {on} on {pc}? While it is off, there is no desktop after a restart until "
             "somebody logs in."),
    a("sys.ntp", "R/R", "Automatic clock", "datetime", _ON, "time network ntp", ask="tap",
      before="Turn the automatic clock {on} on {pc}?"),
    a("sys.time", "D/R", "Set the clock", "datetime", {"iso": "str(25)"}, "date time", ask="hold",
      before="Set the clock of {pc} to {iso}?"),
    a("sys.timezone", "D/R", "Set the time zone", "datetime", {"zone": "str(64)"}, "region clock", ask="hold",
      before="Set the time zone of {pc} to {zone}?"),
    a("sys.hostname", "R/R", "Rename this PC", "sharing", {"pretty": "str(64)"}, "host name display"),
    a("sys.ssh", "D/R", "SSH access", "sharing", _ON, "remote login secure shell", ask="hold",
      before="Turn SSH {on} on {pc}?"),
    a("sys.auto_updates", "R/R", "Automatic updates", "updates", _ON, "unattended upgrades", ask="tap", shared="D",
      before={"mercy": _UPDATES, "*": _UPDATES,
              "girni": "Turn automatic updates {on} on girni? While they are on, girni installs security updates by "
                       "itself, under the running work of colleagues."}),
    a("sys.report_problems", "R/R", "Problem reports", "privacy", {"value": "enum(never|ask|auto)"},
      "apport whoopsie crash"),
    a("sys.connectivity_check", "R/R", "Connectivity check", "privacy", _ON, "captive portal network"),
]
