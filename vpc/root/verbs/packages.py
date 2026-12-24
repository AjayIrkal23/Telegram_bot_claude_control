"""pkg.*: apt, snap and fwupd as jobs, with the lines of contracts 10.3. apt_argv is the one line that the sheet shows
(pkg.simulate of the agent) and that then runs.

Before every apt change its simulation says what would go. Whatever it does not say clearly counts as a refusal: apt on
mercy ends `remove python3` with code 100 and names nothing."""
import re

from vpc.common import protect
from vpc.common.protocol import VpcError

from .common import may, out

ENV = {"LC_ALL": "C", "DEBIAN_FRONTEND": "noninteractive", "NEEDRESTART_MODE": "l"}
OPTS = ("-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold",
        "-o", "DPkg::Lock::Timeout=60")
_NAME = re.compile(r"([a-z0-9][a-z0-9+.-]+)(?::[a-z0-9]+)?")
SNAP = re.compile(r"(?=.*[a-z])[a-z0-9]+(?:-[a-z0-9]+)*(?:_[a-z0-9]{1,10})?")
_DEVICE = re.compile(r"[0-9a-f]{40}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_SUMMARY = re.compile(r"^\d+ upgraded, \d+ newly installed, (?:\d+ \w+, )*(\d+) to remove", re.M)
_GOES = re.compile(r"^(?:Remv|Purg) (\S+)", re.M)


def apt_argv(op: str, names: list[str]) -> list[str]:
    """op: upgrade (all when names is empty), install, remove."""
    if op == "upgrade" and not names:
        tail = ["dist-upgrade"]
    else:
        tail = {"upgrade": ["install", "--only-upgrade"], "install": ["install"], "remove": ["remove"]}[op]
        tail = [*tail, "--", *names]
    return ["apt-get", "-y", *OPTS, *tail]


async def _known(rctx, names: list[str]) -> None:
    """apt takes a name that it knows as it stands. Any other it reads as a pattern (`python3.1`), as an order (`x-`
    removes x) or as a file, so those never reach it."""
    listed = set((await out(rctx, ["apt-cache", "pkgnames"])).split())
    for name in names:
        found = _NAME.fullmatch(name)
        if not found or found[1] not in listed:
            raise VpcError("bad_args", f"There is no package {name[:60]!r}.")


async def _simulate(rctx, argv: list[str]) -> None:
    """Refuses when something protected would go, or when that cannot be told."""
    rc, text, err = await rctx.run([argv[0], "-s", "-o", "Debug::NoLocking=1", *argv[2:]], env=ENV)
    summary, gone = _SUMMARY.search(text), set(_GOES.findall(text))
    if rc != 0 or not summary or int(summary[1]) != len(gone):
        said = next((line for line in (err + text).splitlines() if line.startswith("E: ")), "E: no clear answer")
        raise VpcError("refused", f"apt does not do that: {said[3:200]}")
    for name in sorted(gone):
        may(rctx, protect.check("package", name, "remove", rctx.config.pc), "", {})


async def _start(rctx, title: str, argv: list[str], env: dict | None = None) -> dict:
    return {"job": (await rctx.job(title, argv, env))["id"]}


async def apt(rctx, args: dict, secret: dict) -> dict:
    op, names = rctx.act.removeprefix("pkg.apt."), args.get("names")
    if names is not None:
        if not names:                               # an upgrade without names is one of everything
            raise VpcError("bad_args", "Nothing is chosen.")
        await _known(rctx, names)
    argv = apt_argv(op, names or [])
    await _simulate(rctx, argv)
    return await _start(rctx, f"{op.capitalize()} {', '.join(names) if names else 'all packages'}", argv, ENV)


async def refresh(rctx, args: dict, secret: dict) -> dict:
    return await _start(rctx, "Check for updates", ["apt-get", "update"], ENV)


async def snap(rctx, args: dict, secret: dict) -> dict:
    op, name = rctx.act.removeprefix("pkg.snap."), args.get("name")
    if name is not None and not SNAP.fullmatch(name):
        raise VpcError("bad_args", "That is no name of a snap.")
    argv = ["snap", op, *(["--classic"] if args.get("classic") else []), *(["--", name] if name else [])]
    return await _start(rctx, f"{op.capitalize()} {name or 'all snaps'}", argv)


async def firmware(rctx, args: dict, secret: dict) -> dict:
    if not _DEVICE.fullmatch(args["device"]):
        raise VpcError("bad_args", "That is no device of fwupd.")
    return await _start(rctx, "Update firmware", ["fwupdmgr", "update", args["device"], "-y", "--no-reboot-check",
                                                  "--no-unreported-check", "--no-metadata-check"])
