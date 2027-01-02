"""The actions of contracts 10.3, one module per area; each holds ACTIONS, a list of the entries of 10.1.

`before` and `after` are a text, or {"shared": text for a PC that others use, "*": any other PC}. Every entry has every key, so that no user
of the registry needs a default; only `level_shared` is there just where a shared PC has another level."""


def action(action_id: str, level_by: str, title: str, panel: str, args: dict | None = None, words: str = "",
           guard: str = "", ask: str = "", ask_if: dict | None = None, before: str | dict = "",
           after: str = "Done.", needs: tuple = (), log: bool = True, job: bool = False,
           shared: str | None = None) -> dict:
    level, by = level_by.split("/")
    entry = {"id": action_id, "level": level, "by": by, "guard": guard, "ask": ask, "ask_if": ask_if or {},
             "args": dict(args or {}), "title": title, "words": words, "panel": panel, "needs": list(needs),
             "before": before, "after": "" if job else after, "log": log, "job": job}
    if shared:
        entry["level_shared"] = shared
    return entry
