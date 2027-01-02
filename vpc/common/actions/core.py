"""Core actions: unlocking, devices, changes and jobs."""
from ..protocol import APP_NAME
from . import action as a

_ID = {"id": "str(24)"}

ACTIONS = [
    a("auth.lock", "L/R", "Lock", "app", words="sign out", after="Locked."),
    a("auth.signout", "L/R", "Sign out", "app", {"everywhere": "bool?"}, "log out leave password browser",
      ask="tap", before="Sign out of {pc} on this device?", after="Signed out."),
    a("auth.pin.set", "L/R", "Set the PIN", "app", words="password code"),
    a("auth.pin.change", "D/R", "Change the PIN", "app", words="password code", ask="hold",
      before="Change the PIN of {pc}?"),
    a("auth.bio.remove", "U/R", "Stop unlocking with fingerprint", "app", words="biometric face finger", ask="tap",
      before="Stop unlocking {pc} with fingerprint on this device?"),
    a("vpc.devices.rename", "U/R", "Rename a paired device", "paired", {"device": "str(16)", "label": "str(40)"},
      words="phone browser name"),
    a("vpc.devices.remove", "U/R", "Remove a paired device", "paired", {"device": "str(16)"},
      words="phone browser revoke", ask="tap", before="Remove {label} from {pc}? It has to be let in again."),
    a("vpc.devices.remove_browsers", "U/R", "Remove every browser", "paired", words="revoke web sign out",
      ask="tap", before="Remove every browser from {pc}?"),
    a("vpc.pair.code", "D/R", "Pair one more device", "paired", words="connect phone browser code qr", ask="hold",
      before="Show a code that lets one more device control {pc}?"),
    a("vpc.web.approve", "D/R", "Connect a browser by its number", "paired", {"number": "str(9)"},
      words="pair browser allow", ask="hold", before="Let the browser showing {number} control {pc}?",
      after="Browser connected."),
    a("vpc.web.door", "U/R", "Open or close the browser door", "paired", {"open": "bool"},
      words="web access block"),
    a("vpc.lock_all", "L/R", "Lock everything", "app", words="panic sign out screens terminals", ask="tap",
      before="Lock everything? Screens and terminal views end; terminals keep running.", after="Locked."),
    a("vpc.off", "U/R", f"Turn off {APP_NAME}", "app", words="disable stop remote access virtual pc", ask="hold",
      before=f"Turn {APP_NAME} off on {{pc}}? The app no longer reaches {{pc}}; its terminals and programs go on "
             "running. Only sudo vpc on at the PC turns it on again.{note}"),
    a("vpc.audit", "U/R", "Activity", "activity", {"before": "int?", "limit": "int(1..200)"},
      words="history log who did", log=False),
    a("vpc.prefs.set", "U/A", "Save an app preference", "app", {"key": "str(40)", "value": "str(4000)"},
      words="pins order haptics", log=False),
    a("change.keep", "U/A", "Keep a change", "app", _ID, log=False),
    a("change.undo", "U/A", "Undo a change", "app", _ID, log=False),
    a("change.keep_root", "R/R", "Keep a change", "app", _ID, log=False),
    a("change.undo_root", "R/R", "Undo a change", "app", _ID, log=False),
    a("job.cancel", "U/A", "Stop a job", "app", _ID, ask="tap", before="Stop {title} on {pc}?"),
    a("job.cancel_root", "R/R", "Stop a job", "app", _ID, ask="tap", before="Stop {title} on {pc}?"),
]
