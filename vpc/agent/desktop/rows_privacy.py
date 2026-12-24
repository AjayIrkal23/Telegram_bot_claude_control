"""Rows of the panels `privacy`, `notifications` and `search` (contracts 10.5). The rows of each program's notifications
stand in dynamic.py."""
from .row import choices, make

p = make("privacy", "privacy security")
n = make("notifications", "notifications")
s = make("search", "search")

_PORTAL = "Binds only apps that ask the portal."

ROWS = [
    p("lock", "Lock the screen by itself", "toggle", "sv:lock-enabled", "automatic screen lock password", tap=True),
    p("lock_delay", "Lock this long after it goes off", "choice", "sv:lock-delay", "screen lock delay",
      options=choices((0, "At once"), (30, "30 seconds"), (60, "1 minute"), (120, "2 minutes"), (300, "5 minutes"),
                      (1800, "30 minutes"), (3600, "1 hour"))),
    p("lock_suspend", "Lock when suspended", "toggle", "sv:ubuntu-lock-on-suspend", "sleep screen lock"),
    p("location", "Location", "toggle", "loc:enabled", "gps where am i", tap=True),
    p("camera", "Camera", "toggle", "pr:disable-camera", "webcam access", invert=True, tap=True, hint=_PORTAL),
    p("mic", "Microphone", "toggle", "pr:disable-microphone", "audio record access", invert=True, tap=True,
      hint=_PORTAL),
    p("history", "Remember recent files", "toggle", "pr:remember-recent-files", "file history recent"),
    p("history_days", "Keep the history for", "choice", "pr:recent-files-max-age", "file history",
      options=choices((1, "1 day"), (7, "7 days"), (30, "30 days"), (90, "90 days"), (-1, "Forever"))),
    p("history.clear", "Clear the recent files", "action", words="history delete", via="history", tap=True),
    p("auto_trash", "Empty the trash by itself", "toggle", "pr:remove-old-trash-files", "bin delete old", tap=True),
    p("auto_temp", "Delete temporary files by itself", "toggle", "pr:remove-old-temp-files", "cache old", tap=True),
    p("age", "Delete them after", "choice", "pr:old-files-age", "trash temporary age", tap=True,
      options=choices((0, "0 days"), (1, "1 day"), (2, "2 days"), (3, "3 days"), (7, "7 days"), (14, "14 days"),
                      (30, "30 days"))),
    p("trash.empty", "Empty the trash now", "action", words="bin delete", via="housekeeping", arg="EmptyTrash",
      tap=True),
    p("temp.delete", "Delete temporary files now", "action", words="cache clean", via="housekeeping",
      arg="RemoveTempFiles", tap=True),
    p("report", "Send error reports", "choice", words="crash whoopsie problem", via="report",
      options=choices(("never", "Never"), ("ask", "Ask first"), ("auto", "By itself")),
      act={"id": "sys.report_problems", "arg": "value"}),
    p("insights", "Send system reports", "toggle", words="ubuntu insights telemetry usage", via="insights", tap=True),
    p("connectivity", "Check for internet", "toggle", words="connectivity captive portal", via="connectivity",
      act={"id": "sys.connectivity_check", "arg": "on"}),
    p("screentime.history", "Record screen time", "toggle", "screentime:history-enabled", "wellbeing usage"),
    p("screentime.limit", "Daily screen time limit", "toggle", "screentime:daily-limit-enabled", "wellbeing"),
    p("screentime.seconds", "Limit per day", "choice", "screentime:daily-limit-seconds", "screen time wellbeing",
      options=choices((3600, "1 hour"), (7200, "2 hours"), (14400, "4 hours"), (21600, "6 hours"), (28800, "8 hours"),
                      (36000, "10 hours"), (43200, "12 hours"))),
    p("screentime.grayscale", "Grey screen past the limit", "toggle", "screentime:grayscale", "wellbeing"),
    p("breaks.selected", "Break reminders", "list", "breaks:selected-breaks", "eyesight movement rest",
      options=choices(("eyesight", "Rest the eyes"), ("movement", "Move about"))),
    p("breaks.interval", "A movement break every", "choice", "movement:interval-seconds", "rest reminder",
      options=choices((1800, "30 minutes"), (2700, "45 minutes"), (3600, "1 hour"), (5400, "90 minutes"))),
    p("breaks.duration", "A movement break lasts", "choice", "movement:duration-seconds", "rest reminder",
      options=choices((180, "3 minutes"), (300, "5 minutes"), (600, "10 minutes"))),
    p("breaks.sound", "Sound at the end of a break", "toggle", "movement:play-sound", "rest reminder"),
    p("security", "Device security", "info", words="firmware hsi secure boot", via="security"),

    n("dnd", "Do not disturb", "toggle", "nt:show-banners", "quiet silence mute popups focus", invert=True),
    n("lockscreen", "Show on the lock screen", "toggle", "nt:show-in-lock-screen", "lock screen"),
    n("sounds", "System sounds", "toggle", "snd:event-sounds", "alert sound beep"),
    n("forward", "Send notifications to your chat", "toggle", words="forward telegram phone", via="forward",
      act={"id": "notify.forward", "arg": "on"}),

    s("search.apps", "Results from apps", "toggle", "sp:disable-external", "providers", invert=True),
    s("search.disabled", "Apps left out of search", "list", "sp:disabled", "hide providers", via="apps_list"),
    s("search.order", "Order of results", "list", "sp:sort-order", "providers priority", via="apps_list"),
    s("search.folders", "Folders that are searched", "list", "tracker:index-recursive-directories",
      "file index locations tracker"),
]
