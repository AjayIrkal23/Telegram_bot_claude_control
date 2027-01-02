"""Packages (install.md 1, step 2): what is missing is installed, nothing is upgraded and nothing removed. The names
that are really new are noted in packages.txt, and only those ever go away again. apt is never ended by a time limit."""
import re

from . import fileops, state
from .ctx import AptSaysNo, Ctx, Failed

LIST = "/var/lib/vpc/packages.txt"
ENV = {"DEBIAN_FRONTEND": "noninteractive", "NEEDRESTART_SUSPEND": "1", "NEEDRESTART_MODE": "l"}
UNKNOWN = "Ubuntu's package list does not have {}. Update this PC first."
CHANGES = "Ubuntu would have to change other packages: {}. Nothing was changed. Update this PC first, then start again."


def listed(ctx: Ctx) -> dict[str, str]:
    """name -> planned | installed."""
    path = ctx.path(LIST)
    lines = path.read_text().splitlines() if path.is_file() else []
    return dict(line.split() for line in lines if len(line.split()) == 2)


def _note(ctx: Ctx, found: dict) -> None:
    text = "".join(f"{name} {how}\n" for name, how in sorted(found.items()))
    fileops.write(ctx.path(LIST), text.encode(), 0o600)
    state.write_state(ctx.root, packages=sorted(found))     # the removal page asks as the user, who cannot read the list


def there(ctx: Ctx, name: str) -> bool:
    done = ctx.sh(["dpkg-query", "-W", "-f=${Status}", name], check=False)
    return done.returncode == 0 and done.stdout.strip() == "install ok installed"


def _lists_old(ctx: Ctx) -> bool:
    stamp = ctx.path("/var/lib/apt/periodic/update-success-stamp")
    lists = stamp if stamp.exists() else ctx.path("/var/lib/apt/lists")
    return not lists.exists() or ctx.clock() - lists.stat().st_mtime > 86400


def _known(ctx: Ctx, name: str) -> bool:
    policy = ctx.sh(["apt-cache", "policy", name], check=False).stdout
    found = re.search(r"Candidate:\s*(\S+)", policy)
    return bool(found) and found[1] != "(none)"


def _repair(ctx: Ctx, names: list) -> None:
    """A run of apt that was broken off: ours are finished, others are named and left alone."""
    broken = ctx.sh(["dpkg", "--audit"], check=False).stdout.strip()
    if not broken:
        return
    ours = [name for name in names if re.search(rf"^ {re.escape(name)}\b", broken, re.M)]
    if ours:
        ctx.sh(["dpkg", "--configure", *ours], env=ENV, timeout=None)
    rest = [line.split()[0] for line in ctx.sh(["dpkg", "--audit"], check=False).stdout.splitlines()
            if line.startswith(" ") and line.split()]
    if rest:
        raise Failed(f"Ubuntu has packages that are only half installed: {', '.join(rest)}. Finish that first.")


def simulate(ctx: Ctx, names: list) -> list[str]:
    """The names that would be new. Raises when anything would be removed or upgraded."""
    out = ctx.sh(["apt-get", "-s", "install", "--no-upgrade", *names], env={"LC_ALL": "C"}, timeout=None).stdout
    bad = re.findall(r"^Remv (\S+)", out, re.M) + re.findall(r"^Inst (\S+) \[", out, re.M)
    upgraded = re.search(r"^([0-9]+) upgraded", out, re.M)
    if bad or (upgraded and int(upgraded[1])):
        raise AptSaysNo(CHANGES.format(", ".join(bad) or f"{upgraded[1]} upgrades"))
    return re.findall(r"^Inst (\S+)", out, re.M)


def apt(ctx: Ctx, args: dict) -> list[str]:
    names, optional = list(args["names"]), set(args.get("optional") or ())
    missing = [name for name in names if not there(ctx, name)]
    if not missing:
        return []
    if _lists_old(ctx) and ctx.sh(["apt-get", "update"], env=ENV, timeout=None, check=False).returncode:
        ctx.log.line("A source of packages did not answer; the lists that are there are used.")
    for name in list(missing):
        if not _known(ctx, name):
            if name not in optional:
                raise Failed(UNKNOWN.format(name))
            ctx.log.line(f"Ubuntu's package list does not have {name}; it is left out.")
            missing.remove(name)
    if not missing:
        return []
    _repair(ctx, names)
    new = simulate(ctx, missing)
    found = listed(ctx)
    _note(ctx, found | {name: found.get(name, "planned") for name in new})
    ctx.note("apt_added", sorted(set(ctx.note("apt_added") or []) | set(new)))
    ctx.sh(["apt-get", "install", "-y", "--no-upgrade", "-o", "DPkg::Lock::Timeout=600", *missing], env=ENV,
           timeout=None)
    _note(ctx, listed(ctx) | {name: "installed" for name in new})
    return new


def _takes(ctx: Ctx, names: list) -> list[str]:
    out = ctx.sh(["apt-get", "-s", "remove", *names], env={"LC_ALL": "C"}, timeout=None).stdout
    return re.findall(r"^(?:Remv|Purg) (\S+)", out, re.M)


def apt_gone(ctx: Ctx, args: dict) -> list[str]:
    """Only names of packages.txt. One whose removal would take something else with it stays, and is said."""
    found = listed(ctx)
    names = [name for name in args["names"] if name in found]
    if args.get("run"):     # the way back: what this run added, also when a way back before this took packages.txt
        names = ctx.note("apt_added") or []
    names = [name for name in names if there(ctx, name)]
    stays = []
    if names and set(_takes(ctx, names)) - set(names):
        stays = [name for name in names if set(_takes(ctx, [name])) - set(names)]
        names = [name for name in names if name not in stays]
        if names and set(_takes(ctx, names)) - set(names):
            stays, names = stays + names, []
    if names:
        ctx.sh(["apt-get", "remove", "-y", "-o", "DPkg::Lock::Timeout=600", *names], env=ENV, timeout=None)
    if stays:
        ctx.log.line(f"These stay, because other programs need them: {', '.join(stays)}.")
    if ctx.path("/var/lib/vpc").is_dir():
        _note(ctx, {name: how for name, how in listed(ctx).items() if name not in names and there(ctx, name)})
    return stays


def apt_own(ctx: Ctx, args: dict) -> None:
    if there(ctx, "docketrun-assist"):
        ctx.sh(["apt-get", "remove", "-y", "-o", "DPkg::Lock::Timeout=600", "docketrun-assist"],
               env=ENV | {"DOCKETRUN_ASSIST_REMOVING": "1"}, timeout=None)
