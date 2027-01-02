"""For cases/settings.py on the test machines: the other value that a row is set to, what the system itself says of a
row with another tool than the app, and what the buttons clear."""
from vpc.agent.desktop.row import Row

# the rows that only say something: what the system says, and whether the app's words agree with it
INFO = {
    "about.os": ". /etc/os-release; echo $PRETTY_NAME", "about.gnome": "gnome-shell --version",
    "about.session": "echo $XDG_SESSION_TYPE", "about.kernel": "uname -r", "about.cpu": "lscpu",
    "about.memory": "grep MemTotal /proc/meminfo", "about.gpu": "lspci | grep -iE 'vga|3d|display'",
    "about.model": "cat /sys/class/dmi/id/sys_vendor /sys/class/dmi/id/product_name",
    "about.firmware": "cat /sys/class/dmi/id/bios_version /sys/class/dmi/id/bios_date | tr '\\n' ' '",
    "login_layout": "localectl status",
    "touchpad": "grep -i 'name=.*touchpad' /proc/bus/input/devices || echo no touchpad",
    "brightness": "command -v ddcutil || echo no ddcutil",
    "accounts": "busctl --user call org.gnome.OnlineAccounts /org/gnome/OnlineAccounts "
                "org.freedesktop.DBus.ObjectManager GetManagedObjects",
    "accounts.add": "true", "color.calibrate": "true",
}
AGREES = {
    "about.session": lambda value, said: value.lower() == said.strip(),
    "about.kernel": lambda value, said: value == said.strip(),
    "about.memory": lambda value, said: value == f"{int(said.split()[1]) / 1024 ** 2:.0f} GB",
    "about.gpu": lambda value, said: any(word in said for word in value.split()),
    "about.model": lambda value, said: value == " ".join(said.split("\n")).strip(),
    "about.gnome": lambda value, said: value in said,
    "login_layout": lambda value, said: value in said,
    "touchpad": lambda value, said: "has no touchpad" in value and "no touchpad" in said,
    "brightness": lambda value, said: "ddcutil" in value and "no ddcutil" in said,
    "accounts": lambda value, said: value == "None" and "goa.Account " not in said,
    "accounts.add": lambda value, said: bool(value), "color.calibrate": lambda value, said: bool(value),
}

_OLD = "~/.local/share/recently-used.xbel"
HOUSEKEEPING = ("busctl --user call org.gnome.SettingsDaemon.Housekeeping /org/gnome/SettingsDaemon/Housekeeping "
                "org.gnome.SettingsDaemon.Housekeeping ")
# button -> (what makes something to clear, how many of it are there)
BUTTONS = {
    "history.clear": (f"printf '<xbel version=\"1.0\"><bookmark href=\"file:///vpc-old\"/></xbel>' > {_OLD}",
                      f"grep -c vpc-old {_OLD}; true"),
    "trash.empty": ("touch ~/vpc-trashed && gio trash ~/vpc-trashed", "gio list trash:/// | grep -c vpc; true"),
    "temp.delete": ("gsettings set org.gnome.desktop.privacy old-files-age 0; touch -d '40 days ago' /tmp/vpc-old-temp",
                    "ls /tmp/vpc-old-temp 2>/dev/null | grep -c vpc; true"),
}

_BUS = "busctl --system get-property org.freedesktop.{0} /org/freedesktop/{1} org.freedesktop.{2} {3}"
_COLOR = ("busctl --user get-property org.gnome.SettingsDaemon.Color /org/gnome/SettingsDaemon/Color "
          "org.gnome.SettingsDaemon.Color DisabledUntilTomorrow")
_ENABLED = "gnome-extensions list --enabled"
_WHOOPSIE = "busctl --system get-property com.ubuntu.WhoopsiePreferences /com/ubuntu/WhoopsiePreferences " \
            "com.ubuntu.WhoopsiePreferences {0}"
_DOCS = "gio mime {0} | head -1"               # the lines below it change their order with every choice

# rows that no GSettings key holds, or not alone
SAYS = {
    "night.pause": _COLOR, "dock": _ENABLED, "icons": _ENABLED, "tiling": _ENABLED,
    "power.mode": "powerprofilesctl get",
    "report": f"{_WHOOPSIE.format('ReportCrashes')}; {_WHOOPSIE.format('AutomaticallyReportCrashes')}",
    "connectivity": _BUS.format("NetworkManager", "NetworkManager", "NetworkManager", "ConnectivityCheckEnabled"),
    "language": _BUS.format("Accounts", "Accounts/User$(id -u)", "Accounts.User", "Language"),
    "default.browser": _DOCS.format("x-scheme-handler/https"),
    "default.mail": _DOCS.format("x-scheme-handler/mailto"), "default.calendar": _DOCS.format("text/calendar"),
    "default.music": _DOCS.format("audio/mpeg"), "default.video": _DOCS.format("video/mp4"),
    "default.photos": _DOCS.format("image/jpeg"), "forward":
        "pgrep -f '[b]usctl --user monitor' >/dev/null && echo watching || echo quiet",
    "ntp": "timedatectl show -p NTP", "time": "date +%Y-%m-%dT%H:%M", "timezone": "timedatectl show -p Timezone",
    # AccountsService writes `True`, the image wrote `true`: the same to gdm
    "autologin": "grep -i '^AutomaticLogin' /etc/gdm3/custom.conf | tr A-Z a-z; true",
    "name": 'p=$(hostnamectl --pretty); echo "${p:-$(hostnamectl --static)}"',     # the row shows the one or the other
    "rdp": "gsettings get org.gnome.desktop.remote-desktop.rdp enable",
    "vnc": "gsettings get org.gnome.desktop.remote-desktop.vnc enable",
    "rygel": "systemctl --user is-enabled rygel.service; true",
    "ssh": "systemctl is-enabled ssh.service ssh.socket 2>&1; true",
    "custom": "gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings; "
              "dconf dump /org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/",
}
# rows whose absence is not told by a missing key: these print `lacks` when the PC really lacks them
LACKS = {
    "tiling": "gnome-extensions list | grep -q tiling-assistant || echo lacks",
    "insights": "command -v ubuntu-insights >/dev/null || echo lacks",
    "security": "busctl --system get-property org.freedesktop.fwupd / org.freedesktop.fwupd HostSecurityId "
                "| grep -qE 'HSI:[0-9]' || echo lacks",
    "accent.g": "gsettings writable org.gnome.desktop.interface accent-color >/dev/null 2>&1 && echo lacks",
    "vnc": "[ \"$XDG_SESSION_TYPE\" = x11 ] || echo lacks",
}


def says(row: Row) -> str:
    """The command whose words change when the row changes."""
    if row.id in SAYS:
        return f"{{ {SAYS[row.id]}; }} 2>&1; true"
    return "; ".join(f"gsettings get {schema}{':' + path if path else ''} {key} 2>&1"
                     for schema, key, path in row.keys) + "; true"


def lacks(row: Row) -> str:
    if row.id in LACKS:
        return LACKS[row.id]
    return "; ".join(f"gsettings writable {schema}{':' + path if path else ''} {key} >/dev/null 2>&1 || echo lacks"
                     for schema, key, path in row.keys) or "echo the PC has it"


def _toggled(value: list, one: str) -> list:
    return [item for item in value if item != one] if one in value else [*value, one]


def _shorter(view: dict) -> list:
    return view["value"][:-1] if view["value"] else [view["options"][0]["v"]]


_LISTS = {
    "xkb": lambda v: _toggled(v["value"], "compose:ralt"), "sources": lambda v: _toggled(v["value"], "de"),
    "pinned": _shorter, "search.disabled": _shorter, "search.order": _shorter,
    "search.folders": lambda v: v["value"][:-1] or ["&DOCUMENTS"],
    "custom": lambda v: [*v["value"], {"name": "vpc test", "command": "true", "binding": "<Super><Shift>F11"}],
}
# a screen that goes black or locks after a minute would fail the cases that follow
_CHOICES = {"blank": lambda values: max(values), "formats": lambda values: "C.utf8",
            "language": lambda values: "C.utf8"}


def other(view: dict) -> object:
    """A value of this row's kind, within its limits, that is not the one it has."""
    name, value, kind = view["id"], view["value"], view["kind"]
    if name in _LISTS or name.startswith("autorun."):
        return _LISTS.get(name, lambda v: _toggled(v["value"], "x-content/audio-cdda"))(view)
    if name == "timezone":
        return "Europe/London" if value != "Europe/London" else "Asia/Kolkata"
    if name == "name":
        return "vpc test pc"
    if kind == "toggle":
        return not value
    if kind == "choice":
        values = [option["v"] for option in view["options"] if option["v"] != value]
        if name.startswith("default.") and "vpc-default.desktop" in values:
            return "vpc-default.desktop"
        return _CHOICES.get(name, lambda found: found[0])(values)
    if kind in ("slider", "number"):
        step = view.get("step") or 1
        up = round(value + step, 4)
        return up if up <= view.get("max", up) else round(value - step, 4)
    return "#00ff00" if value != "#00ff00" else "#ff0000"
