"""The topic `journal`: a page of older lines, or a follow with a journalctl of its own that ends with the
subscription. The user is in the group that may read the journal, so no root. A message can be a list of bytes (colour
codes), and the command lines that sudo and cron write down are masked like any other."""
import asyncio
import json
import re
from collections import deque

from ...common import mask
from ..context import VpcError
from ..env import end, start
from . import batch

JOURNALCTL = ["journalctl"]
LINES, LONGEST = 200, 2000
AGAIN, TRIES = 1.0, 3       # a follow whose journalctl ends with an error: the pause, and the ends without a new line
_FIELDS = "--output-fields=MESSAGE,PRIORITY,_SYSTEMD_UNIT,_SYSTEMD_USER_UNIT,SYSLOG_IDENTIFIER"
_UNIT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9:_.\\@-]{0,190}\.(?:service|socket|timer|path|scope|mount|slice|target)")
_CURSOR = re.compile(r"[A-Za-z0-9=;]{1,300}")
_TEXT = re.compile(r"[^\x00\ud800-\udfff]{0,200}")          # what can be an argument of a program
_PRIORITIES = (None, "err", "warning")
_LEVELS = tuple("01234567")                                 # any program may write something else there
_NO_BOOT = re.compile(r"No such boot ID|No journal boot entry")     # systemd 249, and 255 and later
_ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)?|[@-Z\\-_])")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
_WRITTEN_DOWN = re.compile(r"(COMMAND=|\bCMD \()(.*)", re.S)


def clean(text: str) -> str:
    """Without colour codes and control characters."""
    return _CONTROL.sub("", _ANSI.sub("", text))


def _message(value) -> str:
    if isinstance(value, list):             # not printable: journalctl gives the bytes; a field given twice: its texts
        try:
            value = bytes(value).decode("utf-8", "replace")
        except (TypeError, ValueError):
            value = "\n".join(part for part in value if isinstance(part, str))
    text = clean(value if isinstance(value, str) else "")
    return _WRITTEN_DOWN.sub(lambda m: m[1] + mask.command(m[2]), text)[:LONGEST]


def _entry(line) -> dict | None:
    try:
        found = json.loads(line)
        return found if isinstance(found, dict) else None
    except ValueError:
        return None


def _row(found: dict) -> dict:
    priority = str(found.get("PRIORITY", "6"))
    unit = found.get("_SYSTEMD_USER_UNIT") or found.get("_SYSTEMD_UNIT") or found.get("SYSLOG_IDENTIFIER")
    return {"t": int(found.get("__REALTIME_TIMESTAMP") or 0) / 1e6,
            "prio": int(priority) if priority in _LEVELS else 6, "unit": unit if isinstance(unit, str) else "",
            "msg": _message(found.get("MESSAGE"))}


def row(line) -> dict | None:
    found = _entry(line)
    return _row(found) if found else None


def _argv(args: dict) -> tuple[list[str], bool]:
    """The filters for journalctl, and whether it is to follow."""
    unit, user_unit, boot = args.get("unit"), args.get("user_unit"), args.get("boot")
    priority, q, follow, before = args.get("priority"), args.get("q"), args.get("follow", False), args.get("before")
    bad = (unit and user_unit) or any(u is not None and not (isinstance(u, str) and _UNIT.fullmatch(u))
                                      for u in (unit, user_unit)) \
        or not (boot is None or type(boot) is int and boot in (0, -1)) \
        or priority not in _PRIORITIES or not isinstance(follow, bool) \
        or (q is not None and not (isinstance(q, str) and _TEXT.fullmatch(q))) \
        or (before is not None and not (isinstance(before, str) and _CURSOR.fullmatch(before)))
    if bad:
        raise VpcError("bad_args", "That is no question for the journal.")
    argv = ["-u", unit] if unit else ["--user-unit", user_unit] if user_unit else []
    argv += ["-p", priority] if priority else []
    argv += ["-b", str(boot)] if boot is not None else []
    argv += [f"--grep={re.escape(q)}", "--case-sensitive=false"] if q else []
    argv += [f"--after-cursor={before}"] if before else []
    return argv, follow and not before and boot != -1


def _command(*args: str) -> list[str]:
    return [*JOURNALCTL, "-q", *args, "-o", "json", "--all", _FIELDS]


def _after(cursor: str) -> list[str]:
    return ["-n", "all", f"--after-cursor={cursor}"]


async def _page(ctx, filters: list[str], emit) -> dict | None:
    """The newest lines that fit, oldest first; the answer is the newest of them."""
    searching = any(f.startswith("--grep=") for f in filters)     # a rare word: the whole journal is read
    rc, out, err = await ctx.run(_command("--reverse", "-n", str(LINES)) + filters, timeout=90 if searching else 30)
    found = [entry for line in out.splitlines() if (entry := _entry(line))]
    said = err.strip()
    broken = bool(rc) and "Failed to iterate through journal" in said
    if rc and _NO_BOOT.search(said):
        raise VpcError("not_found", f"{ctx.pc}'s journal holds nothing from before the last start.")
    if rc and not found and said and not broken:
        raise VpcError("failed", mask.command(said.splitlines()[-1])[:200])
    found.reverse()
    rows = [_row(e) for e in found]
    if broken:                                              # what was read stays; `t` 0 is drawn without a time
        rows.insert(0, {"t": 0, "prio": 4, "unit": "journal",
                        "msg": f"Older lines could not be read: a journal file of {ctx.pc} is damaged or was being "
                               "replaced. Open Logs again to try once more."})
    await emit({"rows": rows, "skipped": 0, "cursor": found[0].get("__CURSOR") if found else None})
    return found[-1] if found else None


async def _search_first(ctx, filters: list[str], emit) -> list[str]:
    """journalctl counts `-n` before `--grep`: a follow with a search would only look at the last lines. So the whole
    journal is searched as a page, and the follow goes on behind what that has seen. That place is asked for with the
    same filters: up to systemd 255 journalctl leaves out one line behind a cursor whose own line does not fit them."""
    same = [f for f in filters if not f.startswith(("--grep=", "--case-sensitive="))]
    rc, out, _ = await ctx.run(_command("-n", "1") + same, timeout=30)      # before the search, so nothing is lost
    newest = [entry for line in out.splitlines() if (entry := _entry(line))]
    newest += [found] if (found := await _page(ctx, filters, emit)) else []
    newest.sort(key=lambda e: int(e.get("__REALTIME_TIMESTAMP") or 0))
    cursor = newest[-1].get("__CURSOR") if newest else None
    return _after(cursor) if cursor else ["-n", "0"]


async def _once(argv: list[str], push) -> tuple[str | None, str | None]:
    """One journalctl until it ends: the place of its last whole line, and what it said if it ended with an error."""
    pipe = asyncio.subprocess.PIPE
    proc = await start(argv, stdin=asyncio.subprocess.DEVNULL, stdout=pipe, stderr=pipe, limit=1 << 22)
    errors = asyncio.ensure_future(proc.stderr.read())      # beside the lines, so a talkative one is never held up
    last: deque[bytes] = deque(maxlen=3)                    # the very last can be cut off, or the rest of one too long
    try:
        while True:
            try:
                line = await proc.stdout.readline()
            except ValueError:                              # a single line longer than 4 MB: left out
                continue
            if not line:
                break
            last.append(line)
            push(line)
        where = next((c for one in reversed(last) if (c := (_entry(one) or {}).get("__CURSOR"))), None)
        if not await proc.wait():
            return where, None
        said = (await errors).decode("utf-8", "replace").strip().splitlines()
        return where, mask.command(said[-1])[:200] if said else "journalctl ended."
    finally:
        errors.cancel()
        await end(proc)


async def run(ctx, args: dict, emit) -> None:
    filters, follow = _argv(args)
    if not follow:
        await _page(ctx, filters, emit)
        return
    since = await _search_first(ctx, filters, emit) if args.get("q") else ["-n", str(LINES)]

    async def produce(push) -> None:
        where, empty = since, 0
        while True:
            cursor, said = await _once(_command("-f", *where) + filters, push)
            if said is None:
                return
            where, empty = (_after(cursor), 0) if cursor else (where, empty + 1)
            if empty >= TRIES:
                raise VpcError("failed", said)
            await asyncio.sleep(AGAIN)                      # a journal file that was rotated away, most likely

    async def send(entries: list, skipped: int) -> None:
        await emit({"rows": [_row(e) for e in entries], "skipped": skipped,
                    "cursor": entries[0].get("__CURSOR") if entries else None})

    await batch.pump(produce, _entry, send)
