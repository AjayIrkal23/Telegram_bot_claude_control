"""The topic `printers` and the `print.*` actions, with CUPS's own programs. A queue or job is looked up in what lpstat
lists before anything is done with it."""
import os
import re

from .. import env as programs
from ..context import VpcError
from ..network import commands

TESTPAGE = "/usr/share/cups/data/default-testpage.pdf"
USER_OPTIONS = os.path.expanduser("~/.cups/lpoptions")
HOLDS = "It holds new jobs."
_STATE = re.compile(r"printer (\S+) (?:is (idle)|now (printing) \S+|(disabled) since|is (holding) new jobs)")
_DEFAULT = re.compile(r"system default destination: ([^\s/]+)")    # behind a slash: a set of options of that printer
_JOB = re.compile(r"(\S+)-(\d+)\s+(.+?)\s+(\d+)(?: {3}[^\s\d]|\s*$)")  # another PC's user may be called "Asha R 2"
_FILE = re.compile(r"\S+\s+\S+\s+(\d+)\s+(.+?)\s+\d+ bytes\s*$")   # one space only after a long name
_LOGIN = re.compile(r"(?<=://)[^/\s@]+@")                          # `user:password@` in a device address


def queues(text: str) -> list[dict]:
    """`lpstat -p -d`: a queue per line, its reason indented below, the default at the end."""
    rows, default = [], _DEFAULT.search(text)
    for line in text.splitlines():
        if found := _STATE.match(line):
            state = found[2] or found[3] or "stopped"
            rows.append({"name": found[1], "state": state, "reason": HOLDS if found[5] else "", "jobs": [],
                         "default": bool(default) and default[1] == found[1]})
        elif rows and line[:1] in (" ", "\t") and line.strip():
            rows[-1]["reason"] = f"{rows[-1]['reason']} {_LOGIN.sub('', line.strip())}".strip()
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
    rc, text, err = await ctx.run(["lpstat", "-p", "-d"], timeout=15, env=commands.environment())
    if rc and "No destinations added" not in err:       # 1 both for no printer at all and for a cupsd that is down
        raise VpcError("failed", "The printing system of this PC does not answer.")
    return queues(text)


async def read(ctx, args: dict) -> dict:
    rows = await _queues(ctx)
    waiting = jobs(await commands.maybe(ctx, ["lpstat", "-o"]), await commands.maybe(ctx, ["lpq", "-a"]))
    return {"rows": [row | {"jobs": waiting.get(row["name"], [])} for row in rows]}


async def _row(ctx, name: str) -> dict:
    row = next((row for row in await _queues(ctx) if row["name"] == name), None)
    if name.startswith("-") or not row:
        raise VpcError("not_found", "There is no printer of that name.")
    return row


async def _queue(ctx, name: str) -> str:
    return (await _row(ctx, name))["name"]


async def pause(ctx, args: dict) -> None:
    await commands.out(ctx, ["/usr/sbin/cupsdisable", await _queue(ctx, args["printer"])])


async def resume(ctx, args: dict) -> None:
    row = await _row(ctx, args["printer"])
    release = ["--release"] if row["reason"].startswith(HOLDS) else []      # without it the queue would go on holding
    await commands.out(ctx, ["/usr/sbin/cupsenable", *release, row["name"]])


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
    if not await programs.in_thread(os.path.isfile, args["path"]):     # it may lie on a share that hangs
        raise VpcError("not_found", "There is no such file.")
    await commands.out(ctx, ["lp", "-d", name, "--", args["path"]], timeout=60)


def _own_default() -> bool:
    try:
        with open(USER_OPTIONS, encoding="utf-8", errors="replace") as file:
            return any(line.startswith("Default ") for line in file)
    except OSError:
        return False


async def make_default(ctx, args: dict) -> None:
    name = await _queue(ctx, args["printer"])
    await commands.out(ctx, ["/usr/sbin/lpadmin", "-d", name])
    if _own_default():              # a default of his own stands above the PC's: it has to move too
        await commands.out(ctx, ["lpoptions", "-d", name])


async def remove(ctx, args: dict) -> None:
    await commands.out(ctx, ["/usr/sbin/lpadmin", "-x", await _queue(ctx, args["printer"])])
