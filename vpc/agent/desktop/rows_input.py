"""Rows of the panels `mouse` and `keyboard` (contracts 10.5). The shortcuts stand in dynamic.py."""
from .row import choices, make

m = make("mouse", "mouse pointer")
k = make("keyboard", "keyboard keys typing")

ROWS = [
    m("left", "Left-handed", "toggle", "ms:left-handed", "primary button swap", tap=True,
      hint="The main button moves to the right one."),
    m("speed", "Pointer speed", "slider", "ms:speed", "sensitivity cursor fast slow", lo=-1, hi=1, step=0.05),
    m("accel", "Acceleration", "choice", "ms:accel-profile", "mouse acceleration",
      options=choices(("default", "Default"), ("flat", "Off (flat)"), ("adaptive", "Adaptive"))),
    m("natural", "Natural scrolling", "toggle", "ms:natural-scroll", "scroll direction reverse wheel"),
    m("double", "Double-click delay", "slider", "ms:double-click", "double click speed", lo=100, hi=1000, step=50,
      unit="ms"),
    m("touchpad", "Touchpad", "info", words="touch pad", via="touchpad"),

    k("sources", "Keyboard layouts", "list", "in:sources", "language input method layout", tap=True, via="sources"),
    k("per_window", "A layout for each window", "toggle", "in:per-window", "input source"),
    k("xkb", "Extra keyboard options", "list", "in:xkb-options",
      "compose caps lock ctrl alternate characters special", via="xkb"),
    k("login_layout", "Layout at the login screen", "info", words="login keyboard", via="login_layout"),
    k("overview_key", "Key that opens the overview", "choice", "mu:overlay-key", "windows super activities",
      options=choices(("Super", "Either Super key"), ("Super_L", "Left Super key"), ("Super_R", "Right Super key"),
                      ("", "None"))),
    k("numlock", "Num Lock is on at start", "toggle", "kb:numlock-state", "number pad"),
    k("repeat", "Repeat held keys", "toggle", "kb:repeat", "key repeat"),
    k("interval", "Time between repeats", "slider", "kb:repeat-interval", "key repeat speed", lo=10, hi=110, step=5,
      unit="ms"),
    k("delay", "Delay before repeating", "slider", "kb:delay", "key repeat", lo=100, hi=2000, step=50, unit="ms"),
    k("custom", "Your own shortcuts", "list", "mk:custom-keybindings", "custom keyboard shortcut command", tap=True,
      via="custom"),
]
