"""`pkg.simulate`: what a package change would do, with the very line that vpc-root then runs (contracts 10.3) and the
same refusal. Whatever apt does not say clearly counts as refused: apt on mercy ends `remove python3` with code 100 and
names nothing."""
import re

from ...common import protect
from ..context import VpcError

OPTS = ("-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold",
        "-o", "DPkg::Lock::Timeout=60")
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C", "DEBIAN_FRONTEND": "noninteractive",
       "NEEDRESTART_MODE": "l"}
_NAME = re.compile(r"([a-z0-9][a-z0-9+.-]+)(?::[a-z0-9]+)?")
_SUMMARY = re.compile(r"^\d+ upgraded, \d+ newly installed, (?:\d+ \w+, )*(\d+) to remove", re.M)
_GOES = re.compile(r"^(?:Remv|Purg) (\S+)", re.M)
INSTALL = re.compile(r"^Inst (\S+) (?:\[([^\]]*)\] )?\((\S+) ([^)]*)\)", re.M)


def simulate_argv(op: str, names: list[str]) -> list[str]:
    """op: upgrade (all when names is empty), install, remove. The line of 10.3 with a dry run in place of `-y`."""
    if op == "upgrade" and not names:
        tail = ["dist-upgrade"]
    else:
        tail = {"upgrade": ["install", "--only-upgrade"], "install": ["install"], "remove": ["remove"]}[op]
        tail = [*tail, "--", *names]
    return ["apt-get", "-s", "-o", "Debug::NoLocking=1", *OPTS, *tail]


async def _known(ctx, names: list[str]) -> None:
    """apt reads a name that it does not know as a pattern (`python3.1`), as an order (`x-` removes x) or as a file, so
    those never reach it."""
    rc, out, _ = await ctx.run(["apt-cache", "pkgnames"], env=ENV, timeout=30)
    if rc != 0:
        raise VpcError("failed", "apt could not say which packages there are.")
    listed = set(out.split())
    for name in names:
        found = _NAME.fullmatch(name)
        if not found or found[1] not in listed:
            raise VpcError("bad_args", f"There is no package {name[:60]!r}.")


def parse(text: str) -> tuple[list[tuple], list[str]]:
    """([(name, from or None, to, sources)], [removed])."""
    return INSTALL.findall(text), _GOES.findall(text)


async def simulate(ctx, args: dict) -> dict:
    op, names = args["op"], args.get("names")
    if (op != "upgrade" or names is not None) and not names:
        raise VpcError("bad_args", "Nothing is chosen.")
    if names:
        await _known(ctx, names)
    rc, out, err = await ctx.run(simulate_argv(op, names or []), env=ENV, timeout=100)
    changed, gone = parse(out)
    data = {"install": [n for n, old, _, _ in changed if not old], "remove": gone,
            "upgrade": [n for n, old, _, _ in changed if old]}
    summary = _SUMMARY.search(out)
    if rc != 0 or not summary or int(summary[1]) != len(set(gone)):
        said = next((line for line in (err + out).splitlines() if line.startswith("E: ")), "E: no clear answer")
        return data | {"refused": f"apt does not do that: {said[3:200]}"}
    for name in sorted(set(gone)):
        if verdict := protect.check("package", name, "remove", ctx.pc):
            return data | {"refused": verdict[1]}
    return data
