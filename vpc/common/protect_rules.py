"""The table of contracts 10.2 as data. A name without a unit suffix is a .service; names are fnmatch patterns."""

from .protocol import APP_NAME

APP = f"The app itself hangs on this. Use 'Turn off {APP_NAME}' under This app."
SESSION = "The desktop, every open program and this app run in it. Use Log out or Restart under Power."
LINK = "Without it nobody can reach {pc} from here."
BLIP = "The connection drops for a few seconds."
WARP = "Turn WARP off under VPN instead; that can go back by itself."
DBUS = "The running system does not survive that. Restart {pc} instead."
DESKTOP = "The desktop ends and every open program closes."
DESKTOP_SHARED = " What others run in terminal windows stops and does not start again by itself."
LOGOUT = "Use Log out under Power."
SSH = "Only somebody at {pc} could undo this."
TERMINALS = "Programs of others may run in its windows. End it under Processes."
PACKAGE = "This app and the way to {pc} need {name}."
CONTAINER = "A program in a container ends."
UNKNOWN = "{pc} cannot tell what this is."

PACKAGES = ("network-manager", "netplan.io", "wpasupplicant", "systemd-resolved", "systemd", "dbus", "python3",
            "python3-cryptography", "python3-venv", "tmux", "curl", "iw", "cloudflare-warp", "docketrun-assist")
SHARED_PACKAGES = ("openssh-server",)

_CVAT = "CVAT stops; its containers are removed."
_DATA = "Databases and sites stop."
_OFFICE = "A service of the office stops."
_REMOTE = "Colleagues lose remote access."
_WINDOWS = "The licence app and the data uploader in terminal windows stop, and nothing starts them again."

# What colleagues on a shared PC depend on. power.impact reads it too.
GIRNI_DEPENDS = {
    "service": {
        "pm2-docketrun": "Counting and uploads stop.", "cvat": _CVAT, "mariadb": _DATA, "mongod": _DATA,
        "postgresql@16-main": _DATA, "redis-server": _DATA, "apache2": _DATA,
        "ollama": "AI jobs of colleagues and code indexes fail.", "docker": "All containers stop.",
        "containerd": "All containers stop.", "docketeye": _OFFICE, "docketrun-license-management": _OFFICE,
        "playit": _OFFICE, "teamviewerd": _REMOTE, "rustdesk": _REMOTE, "x2goserver": _REMOTE},
    "container": {"cvat": _CVAT, "dva_onair_psql": _DATA},          # `cvat` is the compose project
    "process": {"anydesk": _REMOTE, "rustdesk": _REMOTE, "DOCKET-Flask_App*": _WINDOWS,
                "DOCKET-dataupload*": _WINDOWS},
}

UNITS = ("unit", "user_unit")
_APP_OPS = ("stop", "disable", "mask", "signal")
_ENDS = ("stop", "restart", "disable", "mask", "signal")
_NET = ("NetworkManager", "wpa_supplicant", "systemd-resolved", "systemd-networkd", "systemd-networkd.socket",
        "netplan-wpa-*")
_CLOCKS = ("systemd-timesyncd", "chrony", "chronyd", "ntp", "ntpsec", "openntpd")

# (names, kinds, ops or None for every op, only on a shared PC, level, why)
RULES = [
    (("claude-rc-bot", "vpc-root", "vpc-agent"), UNITS + ("process",), _APP_OPS, False, "refuse", APP),
    (("user@*", "user-runtime-dir@*"), UNITS, _ENDS, False, "refuse", SESSION),
    (_NET, UNITS, _APP_OPS, False, "refuse", LINK),
    (_NET, UNITS, ("restart",), False, "danger", BLIP),
    (("warp-svc",), UNITS, _APP_OPS, False, "refuse", WARP),
    (("dbus", "dbus.socket", "dbus-broker"), UNITS, None, False, "refuse", DBUS),
    (("gdm",), UNITS, _ENDS, False, "danger", DESKTOP),
    (("gdm*", "gnome-session*", "gnome-shell", "Xorg"), ("process",), _ENDS, False, "danger", DESKTOP),
    (("org.gnome.Shell@*", "gnome-session*"), ("user_unit",), ("stop", "restart", "disable", "mask"), False,
     "refuse", LOGOUT),
    (("gnome-session*",), ("user_unit",), ("start",), False, "refuse", LOGOUT),     # one of them restarts D-Bus
    (("ssh.service", "ssh.socket"), UNITS, _APP_OPS, True, "refuse", SSH),
    (_CLOCKS, UNITS, ("stop", "disable", "mask"), True, "refuse", SSH),     # as sys.ntp: not from afar
    (("gnome-terminal-server",), ("user_unit",), ("stop", "restart", "disable", "mask"), True, "refuse", TERMINALS),
    *(((name,), UNITS, _ENDS, True, "danger", why) for name, why in GIRNI_DEPENDS["service"].items()),
    *(((name,), ("container",), _ENDS, True, "danger", why) for name, why in GIRNI_DEPENDS["container"].items()),
    *(((name,), ("process",), _ENDS, True, "danger", why) for name, why in GIRNI_DEPENDS["process"].items()),
]
