"""Writers of the rows: from a checked value to the GSettings operations, or to the one command that does it. A writer
of a row that goes back by itself (`rev`) only answers operations, so that the way back is the same for all of them."""
import os
import tempfile
from pathlib import Path

from ..context import VpcError
from . import custom, gs, probe, themes
from .read import ok
from .read_system import ACCOUNTS, COLOR, user_path
from .row import Row

EMPTY_HISTORY = ('<?xml version="1.0" encoding="UTF-8"?>\n<xbel version="1.0"\n'
                 '      xmlns:bookmark="http://www.freedesktop.org/standards/desktop-bookmarks"\n'
                 '      xmlns:mime="http://www.freedesktop.org/standards/shared-mime-info"\n></xbel>\n')


class Job:
    """One row to change: its value, what GSettings holds for it now and the environment of the desktop."""

    def __init__(self, ctx, env: dict, row: Row, value, got: list):
        self.ctx, self.env, self.row, self.value, self.got = ctx, env, row, value, got

    def writes(self, value, *keys) -> list:
        """The same value into each of these keys that this PC has (all of the row's when none is named)."""
        keys = keys or [one for one, found in zip(self.row.keys, self.got) if found["ok"]]
        return [gs.op("write", one, value=value) for one in keys]


async def _run(job: Job, argv: list[str], env: dict | None = None, timeout: float = 20) -> None:
    rc, _, err = await job.ctx.run(argv, env=env, timeout=timeout)
    if rc != 0:
        line = err.strip().splitlines()[-1][:200] if err.strip() else f"{argv[0]} did not do it."
        raise VpcError("failed", line)


async def plain(job: Job) -> list:
    return job.writes(not job.value if job.row.invert else job.value)


async def xwayland(job: Job) -> list:
    return job.writes(0.0 if job.value else 1.0)


async def frac(job: Job) -> list:
    name = "x11-randr-fractional-scaling"
    others = [one for one in ok(job.got)[0]["value"] if one != name]
    return job.writes([*others, name] if job.value else others)


def _themes(job: Job, variant: str | None, dark: bool, keys: list) -> list:
    """Writes the Yaru theme of this colour into the theme keys that hold a Yaru theme now; another theme stays."""
    ops = []
    for key_, found in keys:
        if not found["ok"]:
            continue
        mine = themes.variant_of(found["value"])
        if key_[1] == "gtk-theme" and found["value"].removesuffix("-dark") == "Adwaita":     # its icons have no -dark
            ops.append(gs.op("write", key_, value="Adwaita-dark" if dark else "Adwaita"))
        elif mine is not None:
            wanted = variant if variant is not None else mine
            if wanted in themes.variants():
                ops.append(gs.op("write", key_, value=themes.theme_name(wanted, dark)))
    return ops


async def style(job: Job) -> list:
    dark = job.value == "prefer-dark"
    scheme, theme = job.row.keys
    ops = [gs.op("write", scheme, value=job.value)] if job.got[0]["ok"] else []
    return ops + _themes(job, None, dark, [(theme, job.got[1])])


async def accent(job: Job) -> list:
    colour, theme, icons = job.row.keys
    dark = str(job.got[1].get("value", "")).endswith("-dark")
    return [gs.op("write", colour, value=job.value)] + _themes(job, themes.ACCENT.get(job.value), dark,
                                                               [(theme, job.got[1]), (icons, job.got[2])])


async def accent_g(job: Job) -> list:
    theme, icons, _ = job.row.keys
    if job.value not in themes.variants():
        return []                               # the theme of another maker that is set already: nothing to do
    now = str(job.got[0].get("value", ""))
    ops = [gs.op("write", one, value=themes.theme_name(job.value, now.endswith("-dark"))) for one in (theme, icons)]
    # Beside Ubuntu's theme, icons of another maker are his own choice and stay.
    own = themes.variant_of(now) is not None and themes.variant_of(str(job.got[1].get("value", ""))) is None
    return ops[:1] if own else ops


async def wallpaper(job: Job) -> list:
    # A picture's path; what he had before may be no file ("" or an address of GNOME's own) and stays as it is.
    return job.writes(Path(job.value).as_uri() if job.value.startswith("/") else job.value)


async def screens(job: Job) -> list:
    everywhere, one = job.row.keys
    if job.value == "all":
        return job.writes(True, everywhere)
    return job.writes(False, everywhere) + job.writes(job.value, one)


async def sources(job: Job) -> list:
    return job.writes([one.split(":", 1) if ":" in one else ["xkb", one] for one in job.value])


async def clock24(job: Job) -> list:
    return job.writes("24h" if job.value else "12h")


async def custom_(job: Job) -> list:
    return await custom.writes(job.ctx, job.env, job.row.keys, job.value, job.got)


async def formats(job: Job) -> list:
    await _run(job, ["busctl", "--system", "call", ACCOUNTS[0], user_path(job.ctx), ACCOUNTS[1], "SetFormatsLocale",
                     "s", job.value])
    return job.writes(job.value)


async def language(job: Job) -> list:
    await _run(job, ["busctl", "--system", "call", ACCOUNTS[0], user_path(job.ctx), ACCOUNTS[1], "SetLanguage", "s",
                     job.value])
    return []


async def night_pause(job: Job) -> list:
    await _run(job, ["busctl", "--user", "set-property", *COLOR, "DisabledUntilTomorrow", "b",
                     "true" if job.value else "false"], job.env)
    return []


async def extension(job: Job) -> list:
    what = "enable" if job.value else "disable"
    await _run(job, ["gnome-extensions", what, job.row.arg], job.env)
    return []


async def insights(job: Job) -> list:
    await _run(job, ["ubuntu-insights", "consent", "-s", "true" if job.value else "false"], job.env)
    return []


async def housekeeping(job: Job) -> list:
    where = "org.gnome.SettingsDaemon.Housekeeping", "/org/gnome/SettingsDaemon/Housekeeping"
    await _run(job, ["busctl", "--user", "call", *where, where[0], job.row.arg], job.env, 60)
    return []


def _empty_history(env: dict) -> None:
    folder = Path(env.get("XDG_DATA_HOME") or Path(env.get("HOME") or os.path.expanduser("~"), ".local/share"))
    path = folder / "recently-used.xbel"
    if not path.exists():
        return
    fd, beside = tempfile.mkstemp(dir=folder, prefix=".recently-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(EMPTY_HISTORY)
        os.replace(beside, path)
    except BaseException:
        os.unlink(beside)
        raise


async def history(job: Job) -> list:
    try:
        _empty_history(job.env)
    except OSError:
        raise VpcError("failed", "The history cannot be written. Is the disk full?") from None
    return []


WRITERS = {"xwayland": xwayland, "frac": frac, "style": style, "accent": accent, "accent_g": accent_g,
           "wallpaper": wallpaper, "screens": screens, "sources": sources, "clock24": clock24, "custom": custom_,
           "formats": formats, "language": language, "night_pause": night_pause, "extension": extension,
           "insights": insights, "housekeeping": housekeeping, "history": history}


async def defaults(ctx, env: dict, row: Row, got: list) -> list:
    """What puts the row back to its default. The name of a theme holds the style and the colour, so that a plain reset
    of one would take the other with it; these rows are written as if he had chosen the default."""
    value = got[0].get("default") if got else None
    if row.via == "accent_g":
        value = themes.variant_of(value)
    if row.via in ("style", "accent", "accent_g") and value is not None:
        return await WRITERS[row.via](Job(ctx, env, row, value, got))
    if row.via == "formats" and ok(got)[0]["user"]:     # the account has a copy of his choice for the next sign-in
        like = await probe.bus(ctx, ACCOUNTS[0], user_path(ctx), ACCOUNTS[1], "Language")
        if like and "_" not in like:        # Ubuntu keeps `de` or `en`, and the copy takes only a locale
            like = (await probe.output(ctx, ["/usr/share/language-tools/language2locale", like]) or "").strip()
        like = like or env.get("LANG")
        if like:
            await formats(Job(ctx, env, row, like, got))
    return [gs.op("reset", one) for one, found in zip(row.keys, got) if found["ok"]]


def backup(row: Row, got: list) -> list:
    """What puts the keys back as they are now: the value that he had set, or the default when he had set none."""
    return [gs.op("write", one, value=found["value"]) if found["user"] else gs.op("reset", one)
            for one, found in zip(row.keys, got) if found["ok"]]


async def restore(ctx, saved: list) -> None:
    """The way back of a `rev` row; also after a restart of the agent, when only this function's name is left."""
    await apply(ctx, await ctx.env(), saved)


async def apply(ctx, env: dict, ops: list) -> None:
    """Writes, and reads back what was written, so that a value that did not take is said and never shown as set."""
    results = await gs.batch(ctx, ops + [op_ | {"op": "read"} for op_ in ops], env)
    refused = next((one for one in results[:len(ops)] if not one["ok"]), None)
    if refused:
        raise VpcError("failed", f"{ctx.pc} did not take the value ({refused['why']}).")
    if not all(found["ok"] and (found["value"] == op_["value"] if op_["op"] == "write" else not found["user"])
               for found, op_ in zip(results[len(ops):], ops)):
        raise VpcError("failed", f"{ctx.pc} did not keep the value.")
