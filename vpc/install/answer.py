"""The answer to a value that was given (contracts 28.3): `{"ok", "level", "text", "found"}`, the same for the page and
the terminal. Nothing of `found` is a secret."""


def ok(text: str = "", **found) -> dict:
    return {"ok": True, "level": "ok", "text": text, "found": found}


def note(text: str, passed: bool = True, **found) -> dict:
    """Something to read. `passed` False: the value is not settled yet."""
    return {"ok": passed, "level": "note", "text": text, "found": found}


def error(text: str, **found) -> dict:
    return {"ok": False, "level": "error", "text": text, "found": found}
