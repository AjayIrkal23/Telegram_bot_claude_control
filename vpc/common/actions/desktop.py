"""Desktop settings, displays, apps, windows, clipboard, notifications, Face Guard, sharing."""
from . import action as a

_APP = {"id": "str(200)"}
_WINDOW = {"id": "int"}
_D = ("desktop",)

ACTIONS = [
    a("settings.list", "U/A", "Show settings", "appearance", {"panel": "str(40)"}, "options", log=False),
    a("settings.index", "U/A", "Search settings", "appearance", words="options find", log=False),
    # each settings row says itself whether it has a way back (`rev`) or asks first (`tap`)
    # his own shortcuts go as one value: 40 entries, each with a command of 500 characters
    a("settings.set", "U/A", "Change a setting", "appearance", {"id": "str(80)", "value": "str(40000)"},
      "option toggle", guard="rev-a", before="Change {label} on {pc}?{note}"),
    a("settings.reset", "U/A", "Reset a setting", "appearance", {"id": "str(80)"}, "default", ask="tap",
      before="Reset {label} on {pc} to the default?"),
    a("display.apply", "U/A", "Apply display settings", "displays", {"layout": "str(4000)"},
      "monitor resolution scale rotate", guard="rev-a", ask="tap", needs=_D,
      before="Apply the new display settings to {pc}? They go back in 60 s unless you keep them."),
    a("apps.icons", "U/A", "App icons", "apps", {"ids": "list(str,100)"}, log=False),
    a("apps.launch", "U/A", "Start an app", "apps", _APP | {"paths": "list(path,20)?"}, "open program run",
      needs=_D),
    a("apps.open", "U/A", "Open a link or file on the PC", "apps", {"target": "str(2000)"}, "url browser",
      needs=_D),
    a("apps.autostart", "U/A", "Start at login", "apps", _APP | {"on": "bool"}, "autostart", ask="tap",
      before="Turn {on} starting {name} at login on {pc}?"),
    a("apps.default", "U/A", "Default apps", "apps", {"type": "str(100)", "id": "str(200)"},
      "browser mail music video photos"),
    a("apps.permissions", "U/A", "App permissions", "apps", _APP, "portal snap", log=False),
    a("apps.permission", "U/A", "Change an app permission", "apps",
      {"app": "str(200)", "table": "enum(background|screenshot|wallpaper|gnome|devices|location)", "id": "str(40)",
       "allow": "bool"}, "portal camera location", ask="tap",
      before="Turn {allow} the permission {id} of {app} on {pc}?"),
    a("apps.snap_connect", "R/R", "Change a snap connection", "apps",
      {"snap": "str(60)", "plug": "str(120)", "on": "bool"}, "permission plug", ask="tap",
      before="Turn {on} {plug} of {snap} on {pc}?"),
    a("windows.activate", "U/A", "Show a window", "windows", _WINDOW, "focus switch", needs=_D, log=False),
    a("windows.minimize", "U/A", "Minimise a window", "windows", _WINDOW, "hide", needs=_D, log=False),
    a("windows.close", "U/A", "Close a window", "windows", _WINDOW, "quit", needs=_D),
    a("windows.force_quit", "U/A", "Force quit", "windows", _WINDOW, "kill frozen", ask="hold", needs=_D,
      before="Force quit {title} on {pc}? Unsaved work is lost."),
    a("clip.get", "U/A", "Copy from the PC", "clipboard", words="clipboard paste", needs=_D, log=False),
    a("clip.set", "U/A", "Copy to the PC", "clipboard", {"text": "str(100000)"}, "clipboard paste", needs=_D,
      after="Copied to {pc}.", log=False),
    a("notify.send", "U/A", "Send a notification to the PC", "notifications",
      {"title": "str(120)", "text": "str(1000)"}, "message", needs=_D),
    a("notify.forward", "U/A", "Notifications to the chat", "notifications", {"on": "bool"}, "forward telegram",
      ask="tap", ask_if={"on": True}, needs=("own", "gnome"), before="Forward {pc}'s notifications to your chat?"),
    a("guard.lock", "U/A", "Lock with Face Guard", "guard", words="face camera", needs=("face_guard",)),
    a("guard.unlock", "D/A", "Unlock Face Guard", "guard", words="face camera", ask="hold", needs=("face_guard",),
      before="Unlock Face Guard on {pc}? The screen shows the desktop to anyone in the room."),
    a("color.set", "U/A", "Colour profile", "color",
      {"device": "str(200)", "profile": "str(200)?", "enabled": "bool?"}, "icc color"),
    a("sys.sharing", "D/A", "Desktop and file sharing", "sharing", {"service": "enum(rdp|vnc|rygel)", "on": "bool"},
      "remote desktop media", ask="hold",
      before="Turn {on} {service} on {pc}? While it is on, others can use this desktop or its files through it."),
]
