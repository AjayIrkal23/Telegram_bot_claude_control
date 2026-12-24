"""Rows of the panel `accessibility` (contracts 10.5)."""
from .row import choices, make

a = make("accessibility", "accessibility")


def _t(row_id, label, key, words="", **more):
    return a(row_id, label, "toggle", key, words, **more)


def _s(row_id, label, key, lo, hi, step, unit="", words="", **more):
    return a(row_id, label, "slider", key, words, lo=lo, hi=hi, step=step, unit=unit, **more)


_TRACK = choices(("none", "Does not move"), ("centered", "Keeps it centred"), ("proportional", "Moves along"),
                 ("push", "Pushes the view"))

ROWS = [
    _t("a.menu", "Accessibility menu in the top bar", "ax:always-show-universal-access-status"),
    _t("a.reader", "Screen reader", "axa:screen-reader-enabled", "speech voice orca"),
    _t("a.contrast", "High contrast", "axi:high-contrast", "visibility"),
    _t("a.shapes", "Shapes on switches", "axi:show-status-shapes", "on off signs"),
    _t("a.motion", "Animations", "di:enable-animations", "reduce motion effects"),
    a("a.text", "Text size", "number", "di:text-scaling-factor", "large text font zoom", lo=0.5, hi=3.0, step=0.05,
      rev=True),
    a("a.cursor", "Pointer size", "choice", "di:cursor-size", "cursor big mouse",
      options=choices((24, "Default"), (32, "Medium"), (48, "Large"), (64, "Larger"), (96, "Largest"))),
    _t("a.soundkeys", "Sound for Caps and Num Lock", "axk:togglekeys-enable", "beep lock keys"),
    _t("a.scrollbars", "Always show scrollbars", "di:overlay-scrolling", invert=True),
    _t("a.loud", "Volume above 100 %", "snd:allow-volume-above-100-percent", "louder over amplification"),
    _t("a.bell", "Flash instead of a beep", "wm:visual-bell", "visual alert deaf"),
    a("a.bell_type", "What flashes", "choice", "wm:visual-bell-type", "visual alert",
      options=choices(("fullscreen-flash", "The whole screen"), ("frame-flash", "The window frame"))),
    _t("a.osk", "On-screen keyboard", "axa:screen-keyboard-enabled", "virtual touch keyboard"),
    _t("a.keys_enable", "Turn these on from the keyboard", "axk:enable", "shortcut keys"),
    _t("a.blink", "Cursor blinks", "di:cursor-blink", "text cursor"),
    _s("a.blink_time", "Blink time", "di:cursor-blink-time", 100, 2500, 100, "ms", "cursor blink speed"),
    _t("a.sticky", "Sticky keys", "axk:stickykeys-enable", "modifier hold shortcut", tap=True),
    _t("a.sticky_off", "Off when two keys are pressed", "axk:stickykeys-two-key-off", "sticky keys", tap=True),
    _t("a.sticky_beep", "Beep for a held modifier", "axk:stickykeys-modifier-beep", "sticky keys", tap=True),
    _t("a.slow", "Slow keys", "axk:slowkeys-enable", "delay press", tap=True),
    _s("a.slow_delay", "Slow keys: how long to hold", "axk:slowkeys-delay", 0, 900, 50, "ms", "slow keys", tap=True),
    _t("a.slow_press", "Slow keys: beep on press", "axk:slowkeys-beep-press", "slow keys", tap=True),
    _t("a.slow_accept", "Slow keys: beep when taken", "axk:slowkeys-beep-accept", "slow keys", tap=True),
    _t("a.slow_reject", "Slow keys: beep when refused", "axk:slowkeys-beep-reject", "slow keys", tap=True),
    _t("a.bounce", "Bounce keys", "axk:bouncekeys-enable", "double press ignore", tap=True),
    _s("a.bounce_delay", "Bounce keys: time to ignore", "axk:bouncekeys-delay", 0, 900, 50, "ms", "bounce", tap=True),
    _t("a.bounce_beep", "Bounce keys: beep when refused", "axk:bouncekeys-beep-reject", "bounce", tap=True),
    _t("a.mousekeys", "Mouse keys", "axk:mousekeys-enable", "move pointer with number pad"),
    _t("a.locate", "Find the pointer with Ctrl", "di:locate-pointer", "where is my mouse"),
    a("a.hover_focus", "A window gets the keys", "choice", "wm:focus-mode", "hover focus point activate",
      options=choices(("click", "After a click"), ("sloppy", "By pointing at it"))),
    _t("a.secondary", "Hold the button for a right-click", "axm:secondary-click-enabled", "secondary click"),
    _s("a.secondary_time", "Right-click: how long to hold", "axm:secondary-click-time", 0.5, 3.0, 0.1, "s"),
    _t("a.dwell", "Click by pointing", "axm:dwell-click-enabled", "hover click dwell", rev=True),
    _s("a.dwell_time", "Click by pointing: time", "axm:dwell-time", 0.2, 3.0, 0.1, "s", "dwell", rev=True),
    _s("a.dwell_threshold", "Click by pointing: movement allowed", "axm:dwell-threshold", 0, 30, 1, "px", "dwell",
       rev=True),
    _t("a.zoom", "Magnifier", "axa:screen-magnifier-enabled", "zoom enlarge", rev=True),
    a("a.zoom_factor", "Magnification", "number", "axz:mag-factor", "magnifier zoom factor", lo=0.1, hi=32, step=0.25,
      rev=True),
    a("a.lens.position", "Magnified part", "choice", "axz:screen-position", "magnifier",
      options=choices(("none", "A lens"), ("full-screen", "Full screen"), ("top-half", "Top half"),
                      ("bottom-half", "Bottom half"), ("left-half", "Left half"), ("right-half", "Right half"))),
    _t("a.lens.mode", "Magnifier follows as a lens", "axz:lens-mode", "magnifier"),
    a("a.lens.mouse", "Magnifier and the pointer", "choice", "axz:mouse-tracking", "magnifier follow",
      options=_TRACK),
    a("a.lens.focus", "Magnifier and the focus", "choice", "axz:focus-tracking", "magnifier follow", options=_TRACK),
    _t("a.lens.edges", "Magnifier goes past the edges", "axz:scroll-at-edges", "magnifier"),
    _t("a.cross.show", "Crosshairs", "axz:show-cross-hairs", "magnifier lines"),
    _t("a.cross.clip", "Crosshairs leave the middle free", "axz:cross-hairs-clip", "magnifier"),
    _s("a.cross.thickness", "Crosshairs thickness", "axz:cross-hairs-thickness", 1, 50, 1, "px", "magnifier"),
    _s("a.cross.length", "Crosshairs length", "axz:cross-hairs-length", 20, 4096, 20, "px", "magnifier"),
    a("a.cross.color", "Crosshairs colour", "text", "axz:cross-hairs-color", "magnifier", via="colour"),
    _s("a.cross.opacity", "Crosshairs opacity", "axz:cross-hairs-opacity", 0, 1, 0.05, "", "magnifier"),
    _t("a.filter.invert", "Invert lightness", "axz:invert-lightness", "magnifier colour filter"),
    *(_s(f"a.filter.{what}_{colour}", f"{word} of {colour}", f"axz:{what}-{colour}", -0.75, 0.75, 0.05, "",
         "magnifier colour filter") for what, word in (("brightness", "Brightness"), ("contrast", "Contrast"))
      for colour in ("red", "green", "blue")),
    _s("a.filter.saturation", "Colour saturation", "axz:color-saturation", 0, 1, 0.05, "", "magnifier grey"),
]
