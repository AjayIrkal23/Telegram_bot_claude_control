"""Rows of the panels `apps`, `region` (also the clock of Date and time), `users`, `accounts`, `color`, `sharing` and
`about` (contracts 10.5)."""
from .row import make

ap = make("apps", "apps programs default")
r = make("region", "region language time date")
u = make("users", "users")
ac = make("accounts", "online accounts google microsoft")
co = make("color", "colour color profile icc")
sh = make("sharing", "sharing remote")
ab = make("about", "about system information")

# The MIME types that stand for each kind of default app; `apps.default` writes all of them.
MIME = {
    "browser": ("x-scheme-handler/http", "x-scheme-handler/https", "text/html"),
    "mail": ("x-scheme-handler/mailto",),
    "calendar": ("text/calendar",),
    "music": ("audio/mpeg", "audio/flac", "audio/ogg", "audio/x-wav", "audio/mp4"),
    "video": ("video/mp4", "video/x-matroska", "video/webm", "video/x-msvideo", "video/quicktime"),
    "photos": ("image/jpeg", "image/png", "image/gif", "image/webp", "image/tiff"),
}


def _default(kind: str, label: str):
    return ap(f"default.{kind}", label, "choice", words=f"default {kind} open with", via="default_app", arg=kind,
              act={"id": "apps.default", "arg": "id", "args": {"type": kind}})


def _sharing(row_id: str, service: str, label: str, words: str):
    return sh(row_id, label, "toggle", words=words, via="sharing", arg=service,
              act={"id": "sys.sharing", "arg": "on", "args": {"service": service}})


def _about(row_id: str, label: str, words: str = ""):
    return ab(row_id, label, "info", words=words, via="about", arg=row_id.removeprefix("about."))


ROWS = [
    _default("browser", "Web browser"), _default("mail", "Mail"), _default("calendar", "Calendar"),
    _default("music", "Music"), _default("video", "Video"), _default("photos", "Photos"),
    ap("autorun", "Never open a drive by itself", "toggle", "mh:autorun-never", "usb cd autostart"),
    ap("autorun.start", "Start an app for", "list", "mh:autorun-x-content-start-app", "drive cd media"),
    ap("autorun.ignore", "Do nothing for", "list", "mh:autorun-x-content-ignore", "drive cd media"),
    ap("autorun.open", "Open the folder for", "list", "mh:autorun-x-content-open-folder", "drive cd media"),

    r("formats", "Formats", "choice", "locale:region", "dates numbers currency units", via="formats"),
    r("language", "Language", "choice", words="translation", via="language", tap=True, hint="From the next sign-in."),
    r("clock24", "24-hour clock", "toggle", ("di:clock-format", "gtk:clock-format"), "am pm time format",
      via="clock24"),
    r("weekday", "Weekday in the top bar", "toggle", "di:clock-show-weekday", "clock day"),
    r("date", "Date in the top bar", "toggle", "di:clock-show-date", "clock"),
    r("seconds", "Seconds in the top bar", "toggle", "di:clock-show-seconds", "clock"),
    r("weekstart", "The week starts on", "choice", "cal:week-start-day", "monday sunday calendar"),
    r("weeknumbers", "Week numbers in the calendar", "toggle", "cal:show-weekdate", "calendar"),
    r("ntp", "Set the clock by itself", "toggle", words="automatic time network ntp", via="ntp",
      act={"id": "sys.ntp", "arg": "on"}),
    r("time", "Date and time", "text", words="set clock", via="time", act={"id": "sys.time", "arg": "iso"},
      hint="Type it as 2026-12-23T10:00."),
    r("timezone", "Time zone", "text", words="city zone", via="timezone",
      act={"id": "sys.timezone", "arg": "zone"}, hint="As Asia/Kolkata"),
    r("autotz", "Time zone by itself", "toggle", "dt:automatic-timezone", "automatic location", via="autotz"),

    u("autologin", "Automatic login", "toggle", words="sign in without password boot", via="autologin",
      act={"id": "sys.autologin", "arg": "on"}, hint="While it is off, there is no desktop after a restart."),

    ac("accounts", "Accounts", "info", words="google microsoft nextcloud", via="accounts"),
    ac("accounts.add", "Add an account", "info", words="sign in", via="fixed",
       arg="Only a window on the PC can do this: use the live screen."),
    co("color.calibrate", "Calibrate or import a profile", "info", words="monitor colours icc", via="fixed",
       arg="Only a window on the PC can do this: use the live screen."),

    sh("name", "Name of this PC", "text", words="hostname device name", via="hostname",
       act={"id": "sys.hostname", "arg": "pretty"}),
    _sharing("rdp", "rdp", "Remote desktop", "rdp screen sharing windows connect"),
    _sharing("vnc", "vnc", "Screen sharing (VNC)", "vnc remote viewer"),
    _sharing("rygel", "rygel", "Media sharing", "dlna media server tv"),
    sh("rdp.view", "Remote viewers may only look", "toggle", "rdp:view-only", "remote desktop control", tap=True),
    sh("ssh", "Secure shell (SSH)", "toggle", words="ssh remote login", via="ssh", act={"id": "sys.ssh", "arg": "on"}),

    _about("about.os", "Operating system", "ubuntu version"),
    _about("about.gnome", "GNOME", "version desktop"),
    _about("about.session", "Window system", "wayland x11"),
    _about("about.kernel", "Kernel", "linux version"),
    _about("about.cpu", "Processor", "cpu"),
    _about("about.memory", "Memory", "ram"),
    _about("about.gpu", "Graphics", "gpu video card nvidia"),
    _about("about.model", "Model", "hardware computer"),
    _about("about.firmware", "Firmware", "bios uefi"),
]
