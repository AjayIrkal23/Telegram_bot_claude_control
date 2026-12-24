"""The topic `journal`: a page of older lines, or a follow with a journalctl of its own that ends with the
subscription. The user is in the group that may read the journal, so no root. A message can be a list of bytes (colour
codes), and the command lines that sudo and cron write down are masked like any other."""
import asyncio
import json
import re

from ...common import mask
from ..context import VpcError
from ..env import end, start
from . import batch

JOURNALCTL = ["journalctl"]
LINES, LONGEST = 200, 2000
_FIELDS = "--output-fields=MESSAGE,PRIORITY,_SYSTEMD_UNIT,_SYSTEMD_USER_UNIT,SYSLOG_IDENTIFIER"
_UNIT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9:_.\\@-]{0,190}\.(?:service|socket|timer|path|scope|mount|slice|target)")
_CURSOR = re.compile(r"[A-Za-z0-9=;]{1,300}")
_PRIORITIES = (None, "err", "warning")
_ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)?|[@-Z\\-_])")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
_WRITTEN_DOWN = re.compile(r"(COMMAND=|\bCMD \()(.*)", re.S)


def clean(text: str) -> str:
    """Without colour codes and control characters."""
    return _CONTROL.sub("", _ANSI.sub("", text))


def _message(value) -> str:
    if isinstance(value, list):                             # not printable: journalctl gives the bytes
        try:
            value = bytes(value).decode("utf-8", "replace")
        except (TypeError, ValueError):
            value = ""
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
            "prio": int(priority) if priority.isdigit() else 6, "unit": unit if isinstance(unit, str) else "",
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
        or boot not in (None, 0, -1) or priority not in _PRIORITIES or not isinstance(follow, bool) \
        or (q is not None and not (isinstance(q, str) and len(q) <= 200)) \
        or (before is not None and not (isinstance(before, str) and _CURSOR.fullmatch(before)))
    if bad:
        raise VpcError("bad_args", "That is no question for the journal.")
    argv = ["-u", unit] if unit else ["--user-unit", user_unit] if user_unit else []
    argv += ["-p", priority] if priority else []
    argv += ["-b", str(boot)] if boot is not None else []
    argv += [f"--grep={re.escape(q)}", "--case-sensitive=false"] if q else []
    argv += [f"--after-cursor={before}"] if before else []
    return argv, follow and not before and boot != -1


async def _page(ctx, filters: list[str], emit) -> None:
    argv = [*JOURNALCTL, "-q", "--reverse", "-n", str(LINES), "-o", "json", "--all", _FIELDS, *filters]
    rc, out, err = await ctx.run(argv, timeout=30)
    found = [entry for line in out.splitlines() if (entry := _entry(line))]
    if rc and not found and err.strip():
        raise VpcError("failed", mask.command(err.strip().splitlines()[-1])[:200])
    found.reverse()
    await emit({"rows": [_row(e) for e in found], "skipped": 0,
                "cursor": found[0].get("__CURSOR") if found else None})


async def run(ctx, args: dict, emit) -> None:
    filters, follow = _argv(args)
    if not follow:
        await _page(ctx, filters, emit)
        return
    argv = [*JOURNALCTL, "-q", "-f", "-n", str(LINES), "-o", "json", "--all", _FIELDS, *filters]

    async def produce(push) -> None:
        pipe = asyncio.subprocess.PIPE
        proc = await start(argv, stdin=asyncio.subprocess.DEVNULL, stdout=pipe, stderr=pipe, limit=1 << 22)
        try:
            while True:
                try:
                    line = await proc.stdout.readline()
                except ValueError:                      # a single line longer than 4 MB: left out
                    continue
                if not line:
                    break
                push(line)
            if await proc.wait():
                said = (await proc.stderr.read()).decode("utf-8", "replace").strip().splitlines()
                raise VpcError("failed", mask.command(said[-1])[:200] if said else "journalctl ended.")
        finally:
            await end(proc)

    async def send(entries: list, skipped: int) -> None:
        await emit({"rows": [_row(e) for e in entries], "skipped": skipped,
                    "cursor": entries[0].get("__CURSOR") if entries else None})

    await batch.pump(produce, _entry, send)
