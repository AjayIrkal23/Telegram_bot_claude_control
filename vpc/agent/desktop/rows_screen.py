"""Rows of the panels `displays`, `power` and `multitasking` (contracts 10.5)."""
from .row import choices, make

d = make("displays", "display monitor screen")
p = make("power", "power energy")
m = make("multitasking", "multitasking")

_TIMES = choices((0, "Never"), (60, "1 minute"), (120, "2 minutes"), (180, "3 minutes"), (240, "4 minutes"),
                 (300, "5 minutes"), (600, "10 minutes"), (900, "15 minutes"))

ROWS = [
    d("night.on", "Night light", "toggle", "co:night-light-enabled", "blue light warm evening colour"),
    d("night.auto", "From sunset to sunrise", "toggle", "co:night-light-schedule-automatic", "night light schedule"),
    d("night.from", "Night light from", "number", "co:night-light-schedule-from", "night light schedule start",
      lo=0, hi=24, step=0.25, unit="h"),
    d("night.to", "Night light until", "number", "co:night-light-schedule-to", "night light schedule end",
      lo=0, hi=24, step=0.25, unit="h"),
    d("night.warmth", "Colour temperature", "slider", "co:night-light-temperature", "night light warm cold kelvin",
      lo=1700, hi=4700, step=100, unit="K", hint="Lower is warmer."),
    d("night.pause", "Pause night light until tomorrow", "toggle", words="night light off today", via="night_pause"),
    d("frac", "Fractional scaling", "toggle", "mu:experimental-features", "scale 125 150 percent size", via="frac",
      rev=True),
    d("xwayland.scale", "Sharp older apps", "toggle", "xw:xwayland-scaling-factor",
      "legacy apps xwayland blurry scaling", via="xwayland"),
    d("brightness", "Brightness", "info", words="brightness dim", via="brightness"),

    p("power.mode", "Power mode", "choice", words="performance balanced saver battery", via="power_mode",
      act={"id": "power.profile", "arg": "name"}),
    p("dim", "Dim the screen when idle", "toggle", "pw:idle-dim", "screen dimming"),
    p("blank", "Turn the screen off after", "choice", "ds:idle-delay", "screen blank timeout screensaver sleep",
      options=_TIMES),
    p("suspend.ac", "Automatic suspend", "choice", "pw:sleep-inactive-ac-type", "sleep idle hibernate standby",
      options=choices(("nothing", "Never"), ("suspend", "Suspend")), via="suspend"),
    p("button", "Power button", "choice", "pw:power-button-action", "power button press",
      options=choices(("nothing", "Do nothing"), ("interactive", "Ask what to do")), tap=True),

    m("hotcorner", "Hot corner", "toggle", "di:enable-hot-corners", "corner overview activities"),
    m("edges", "Snap windows to screen edges", "toggle", "mu:edge-tiling", "tiling drag half maximise"),
    m("restore", "Reopen windows after signing in", "toggle", "ds:save-restore", "session restore login"),
    m("ws.dynamic", "Add workspaces as needed", "toggle", "mu:dynamic-workspaces", "dynamic virtual desktops"),
    m("ws.count", "Number of workspaces", "number", "wm:num-workspaces", "virtual desktops", lo=1, hi=36),
    m("ws.primary", "Workspaces on the main display only", "toggle", "mu:workspaces-only-on-primary",
      "virtual desktops monitor"),
    m("switch.ws", "App switcher: this workspace only", "toggle",
      ("switch:current-workspace-only", "dk:isolate-workspaces"), "alt tab windows"),
    m("switch.monitor", "Dock: apps of its own monitor only", "toggle", "dk:isolate-monitors", "monitor windows"),
]
