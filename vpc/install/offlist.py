"""Whether this PC was taken off the list of its bot since it was set up (contracts 26.5, 27.8). It stays installed,
the chat tells him to run "sudo vpc setup", and such a run writes a new `at` in setup.json (steps/system.py), which is
what brings it back. The update of the package never does."""


def taken_off(state: dict) -> bool:
    """`state`: the facts of this PC as facts() answers them. `off_at` is the mark in the book of the bot."""
    installed = state.get("installed") or {}
    return bool(installed) and int(state.get("off_at") or 0) > int(installed.get("at") or 0)
