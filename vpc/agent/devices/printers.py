"""The topic `printers` and the `print.*` actions, with CUPS's own programs. A queue or job is looked up in what lpstat
lists before anything is done with it."""
import os
import re

from ..context import VpcError
from ..network import commands

TESTPAGE = "/usr/share/cups/data/default-testpage.pdf"
_STATE = re.compile(r"printer (\S+) (?:is (idle)|now (printing) \S+|(disabled) since)")
_DEFAULT = re.compile(r"system default destination: (\S+)")
_JOB = re.compile(r"(\S+)-(\d+)\s+(\S+)\s+(\d+)")
_FILE = re.compile(r"\S+\s+\S+\s+(\d+)\s+(.+?)\s{2,}\d+ bytes")


def queues(text: str) -> list[dict]:
    """`lpstat -p -d`: a queue per line, its reason indented below, the default at the end."""
    rows, default = [], _DEFAULT.search(text)
    for line in text.splitlines():
        if found := _STATE.match(line):
            state = "stopped" if found[4] else found[2] or found[3]
            rows.append({"name": found[1], "state": state, "reason": "", "jobs": [],
                         "default": bool(default) and default[1] == found[1]})
        elif rows and line[:1] in (" ", "\t") and line.strip():
            rows[-1]["reason"] = f"{rows[-1]['reason']} {line.strip()}".strip()
    return rows


def jobs(text: str, names: str = "") -> dict[str, list[dict]]:
    """`lpstat -o` gives id, user and size; `lpq -a` the file name of a job number."""
    files = {found[1]: found[2].strip() for line in names.splitlines() if (found := _FILE.match(line))}
    found: dict[str, list[dict]] = {}
    for line in text.splitlines():
        if job := _JOB.match(line):
            printer, number, user, size = job.groups()
            found.setdefault(printer, []).append(
                {"id": f"{printer}-{number}", "title": files.get(number) or f"{printer}-{number}", "user": user,
                 "size": int(size)})
    return found


async def _queues(ctx) -> list[dict]:
    text = await commands.out(ctx, ["lpstat", "-p", "-d"], ok=(0, 1))      # 1: this PC has no printer at all
    return queues(text)


async def read(ctx, args: dict) -> dict:
    rows = await _queues(ctx)
    waiting = jobs(await commands.maybe(ctx, ["lpstat", "-o"]), await commands.maybe(ctx, ["lpq", "-a"]))
    return {"rows": [row | {"jobs": waiting.get(row["name"], [])} for row in rows]}


async def _queue(ctx, name: str) -> str:
    if name.startswith("-") or name not in [row["name"] for row in await _queues(ctx)]:
        raise VpcError("not_found", "There is no printer of that name.")
    return name


async def pause(ctx, args: dict) -> None:
    await commands.out(ctx, ["/usr/sbin/cupsdisable", await _queue(ctx, args["printer"])])


async def resume(ctx, args: dict) -> None:
    await commands.out(ctx, ["/usr/sbin/cupsenable", await _queue(ctx, args["printer"])])


async def cancel(ctx, args: dict) -> None:
    listed = jobs(await commands.out(ctx, ["lpstat", "-o"]))
    if args["job"] not in [job["id"] for queue in listed.values() for job in queue]:
        raise VpcError("not_found", "That job is gone already.")
    await commands.out(ctx, ["cancel", args["job"]])


async def testpage(ctx, args: dict) -> None:
    name = await _queue(ctx, args["printer"])
    if not os.path.isfile(TESTPAGE):
        raise VpcError("not_supported", "This PC has no test page.")
    await commands.out(ctx, ["lp", "-d", name, "--", TESTPAGE])


async def print_file(ctx, args: dict) -> None:
    name = await _queue(ctx, args["printer"])
    if not os.path.isfile(args["path"]):
        raise VpcError("not_found", "There is no such file.")
    await commands.out(ctx, ["lp", "-d", name, "--", args["path"]], timeout=60)


async def make_default(ctx, args: dict) -> None:
    await commands.out(ctx, ["/usr/sbin/lpadmin", "-d", await _queue(ctx, args["printer"])])


async def remove(ctx, args: dict) -> None:
    await commands.out(ctx, ["/usr/sbin/lpadmin", "-x", await _queue(ctx, args["printer"])])
