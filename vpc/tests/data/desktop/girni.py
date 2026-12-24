"""What girni's GNOME 42 does not have of the keys that the rows name, recorded on 23 December from a dump of its
schemas and keys beside mercy's (study/a6-settings-inventory.md). girni runs X11 and is shared."""

_NOTHING = "org.gnome.desktop."
LACKS = {
    ("org.gnome.mutter.wayland", "xwayland-scaling-factor"), (_NOTHING + "session", "save-restore"),
    (_NOTHING + "interface", "accent-color"), ("org.gnome.shell.extensions.tiling-assistant", "enable-tiling-popup"),
    ("org.gnome.shell.extensions.tiling-assistant", "disable-tile-groups"),
    (_NOTHING + "a11y.interface", "show-status-shapes"), (_NOTHING + "calendar", "week-start-day"),
    *((_NOTHING + "screen-time-limits", key) for key in
      ("history-enabled", "daily-limit-enabled", "daily-limit-seconds", "grayscale")),
    (_NOTHING + "break-reminders", "selected-breaks"),
    *((_NOTHING + "break-reminders.movement", key) for key in
      ("interval-seconds", "duration-seconds", "play-sound")),
}
