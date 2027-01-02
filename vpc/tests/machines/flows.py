"""For the cases of the setup (adding-a-pc.md 3 to 5): the release file and a later one, a run with a file of answers, the
PC before and after, and the lines of the end page. The PC with the old bot stands in oldpc.py."""
import atexit
import json
import re
import shutil
import subprocess
import tempfile
from functools import cache
from hashlib import sha256
from pathlib import Path

from vpc.tests.machines import image, tree
from vpc.tests.machines.case import keep, sh, until
from vpc.tests.machines.machine import USER

HOME, PROGRAM = f"/home/{USER}", "/usr/lib/docketrun-assist"
RUN = f"SUDO_ASKPASS={HOME}/.vpc-askpass /usr/bin/python3 -I -B {PROGRAM}/install/main.py"
LATER = "2030-01-01.1"
OTHER_TOKEN = "1000002:a-second-made-up-token-of-the-tests-0000"
TYPIST = Path(__file__).with_name("fakes") / "typist.py"
# what the setup asks in a terminal on a PC that is set up; a rule of the caller goes before these. The words for the
# run differ from kind to kind ("Install", "Remove", "Make it public" …), so only what stays is named
ASKS = ((r"2\) [^\n]+ anyway\nChoose a number \[1\]: $", "2"),
        (r"\? y/N, or the number of a part to change it: $", "y"),
        (r"Try '[^\n]*' again\? y/N $", "n"), (r"Names to keep \(Enter: none\): $", ""))
# where something of ours could lie
PLACES = ["/etc/systemd/system", "/etc/vpc", "/etc/sudoers.d", "/etc/polkit-1", "/opt", "/usr/local", "/var/lib/vpc",
          "/var/lib/vpc-setup", "/var/log/vpc", f"{HOME}/.config/vpc", f"{HOME}/.config/claude-rc-bot",
          f"{HOME}/.config/systemd", f"{HOME}/.local/share/vpc", f"{HOME}/.local/share/gnome-shell/extensions",
          f"{HOME}/.local/share/applications", f"{HOME}/.local/state/vpc", f"{HOME}/.local/state/claude-rc-bot",
          f"{HOME}/.cache/docketrun-assist"]
# 28.6: what a removal without purge leaves
STAYS = ("/var/lib/vpc", "/var/lib/vpc-setup", "/var/log/vpc", f"{HOME}/.local/state/vpc",
         f"{HOME}/.local/state/claude-rc-bot")


def scratch() -> Path:
    made = Path(tempfile.mkdtemp(prefix="vpcm-"))
    atexit.register(shutil.rmtree, made, True)
    return made


@cache
def release() -> Path:
    """The folder with the .deb and install.sh: of `run.py --release`, else built once by vpc/release.sh."""
    if tree.RELEASE:
        return tree.RELEASE
    out = scratch()
    subprocess.run(["nice", "bash", str(tree.REPO / "vpc/release.sh"), "--out", str(out)], check=True,
                   capture_output=True, timeout=900)
    return out


@cache
def newer(broken: bool = False, build: str = LATER) -> Path:
    """The release under a later build, for an update; `broken`: its page does not start."""
    out, deb = scratch(), tree.built_deb(release())
    top = out / "unpacked"
    subprocess.run(["dpkg-deb", "-R", str(deb), str(top)], check=True)
    folder = top / PROGRAM.lstrip("/")
    told = json.loads((folder / "release.json").read_text())
    changes = folder / "opt/vpc/changes.json"
    rows = [{"build": build, "what": ["A later build of the test."]}, *json.loads(changes.read_text())]
    changes.write_text(json.dumps(rows))
    # the package's scripts hold their own build (release.py): with the old one `postinst` sees nothing to update
    old, version = told["build"], build.replace("-", ".")
    for script in (top / "DEBIAN/preinst", top / "DEBIAN/postinst"):
        script.write_text(script.read_text().replace(old, build).replace(old.replace("-", "."), version))
    told["build"] = build
    told["files"]["vpc/changes.json"] = sha256(changes.read_bytes()).hexdigest()
    if broken:
        page = folder / "opt/web/index.html"
        page.write_text("<!doctype html><p>no app</p>")
        for packed in page.parent.glob("index.html.*"):
            packed.unlink()
            told["files"].pop(f"web/{packed.name}", None)
        told["files"]["web/index.html"] = sha256(page.read_bytes()).hexdigest()
    (folder / "release.json").write_text(json.dumps(told))
    control = top / "DEBIAN/control"
    control.write_text(re.sub(r"(?m)^Version:.*$", f"Version: {version}", control.read_text()))
    made = out / f"docketrun-assist_{version}_amd64.deb"
    subprocess.run(["dpkg-deb", "-b", "--root-owner-group", str(top), str(made)], check=True, capture_output=True)
    shutil.rmtree(top)
    return made


def answers(world, app: bool = True, **more) -> dict:
    who = world.s.who
    out = {"name": who["pc"], "shared": {"who": "no"}, "bot": {"token": who["token"]}, "owner": who["owner"],
           "folders": ["~/projects"]}
    out |= {"server": world.s.line, "pin": who["pin"], "login": {"how": "later"}} if app \
        else {"server": {"no_address": True}}
    return out | more


async def apt(m, words: str) -> str:
    return await sh(m, f"DEBIAN_FRONTEND=noninteractive apt-get {words} -y -q -o DPkg::Lock::Timeout=300 2>&1",
                    timeout=900)


async def opened(world, m=None, by_apt: bool = True) -> None:
    """A PC that has the release file: the package installed with apt, else both files in ~/Downloads."""
    m, deb = m or world.m, tree.built_deb(release())
    await world.s.prepare(m)
    world.s.telegram.started.add(world.s.who["owner"])
    await sh(m, f"printf '#!/bin/sh\\necho {image.password()}\\n' > {HOME}/.vpc-askpass\n"
             f"chown {USER}:{USER} {HOME}/.vpc-askpass; chmod 700 {HOME}/.vpc-askpass\n"
             f"install -d -o {USER} -g {USER} {HOME}/projects {HOME}/projects/demo {HOME}/Downloads")
    if by_apt:
        await m.put(deb, f"/root/{deb.name}")
        await apt(m, f"install /root/{deb.name}")
    else:
        for one in (deb, release() / "install.sh"):
            await m.put(one, f"{HOME}/Downloads/{one.name}")
        await sh(m, f"chown -R {USER}:{USER} {HOME}/Downloads")
    await sh(m, "sync")             # a case may cut the power right away, and the files here are not yet on the disk


async def give(m, given: dict) -> str:
    """The file of answers in the machine, his alone; the path."""
    here, there = scratch() / "answers.json", f"{HOME}/.vpc-answers.json"
    here.write_text(json.dumps(given))
    await m.put(here, there)
    await sh(m, f"chown {USER}:{USER} {there}; chmod 600 {there}")
    return there


async def setup(world, *words: str, given: dict | None = None, m=None, code: int = 0, run: str = RUN) -> str:
    """`vpc setup …` as the user with a file of answers; what it printed."""
    m = m or world.m
    there = await give(m, given or {})
    rc, out, error = await m.run(f"{run} {' '.join(words)} --answers {there} 2>&1", user=USER, timeout=1800)
    keep(world, f"setup{''.join(words) or '-new'}.txt", out + error)
    assert rc == code, f"setup {' '.join(words)} ended with {rc}, not {code}: {(out + error)[-500:]}"
    return out


async def typed(world, command: str, *rules: tuple, codes: tuple = (0,), limit: int = 900) -> str:
    """`command` as the user in a terminal, answered as he would answer it (his password first); what it showed."""
    here = scratch() / "rules.json"
    here.write_text(json.dumps([[r"password for \w+: *$", image.password()], *rules, *ASKS]))
    await world.m.put(TYPIST, "/var/tmp/vpc-typist.py")
    await world.m.put(here, "/var/tmp/vpc-rules.json")
    await sh(world.m, "chmod 644 /var/tmp/vpc-typist.py /var/tmp/vpc-rules.json")
    rc, out, error = await world.m.run(f"mkdir -p {HOME}/Downloads && cd {HOME}/Downloads && /usr/bin/python3 -I -B "
                                       f"/var/tmp/vpc-typist.py {limit} /var/tmp/vpc-rules.json {command} 2>&1",
                                       user=USER, timeout=limit + 60)
    keep(world, f"typed-{len(list(world.out.glob('typed-*'))) + 1}.txt", f"$ {command}\n{out}{error}")
    assert rc in codes, f"{command} ended with {rc}, not {codes}: {(out + error)[-500:]}"
    return out


async def started(world, given: dict, *words: str) -> None:
    """The setup in the background, so that a case can do something to the PC in its middle."""
    there = await give(world.m, given)
    line = f"{RUN} {' '.join(words)} --answers {there} > {HOME}/setup-run.log 2>&1"
    await sh(world.m, f"runuser -u {USER} -- env HOME={HOME} setsid sh -c '{line}' >/dev/null 2>&1 &")


async def at_step(world, number: int) -> dict:
    """Waits until the run has reached this step; what state.json says then."""
    async def there():
        found = json.loads(await sh(world.m, "cat /var/lib/vpc-setup/state.json 2>/dev/null || echo '{}'") or "{}")
        return found if found.get("step", 0) >= number else None
    return await until(f"step {number} of the setup", there, 540, 1)


async def state(m) -> dict[str, set[str]]:
    """What is on the PC, asked of the system: files with mode and owner, packages, units."""
    units = "systemctl %s list-unit-files --no-legend --no-pager | sed '/\\.scope /d'"    # a scope only runs just now
    found = {
        "files": await sh(m, f"find {' '.join(PLACES)} -xdev -printf '%m %u:%g %y %p\\n' 2>/dev/null || true"),
        # our own package is asked for by name where its removal is proven
        "packages": await sh(m, "dpkg-query -W -f '${Package} ${Version}\\n' | grep -v '^docketrun-assist '"),
        "units": await sh(m, units % "") + await sh(m, units % "--user", user=USER)}
    assert all(one.strip() for one in found.values()), f"the machine told nothing: {found}"
    return {what: set(text.splitlines()) for what, text in found.items()}


def differ(before: dict, after: dict, stays: tuple = STAYS, packages: bool = False) -> list[str]:
    """What is not as before. `packages`: also those that came; without it only those that went count."""
    def words(found: dict) -> dict:     # systemctl pads every row of its list to the longest name that is in it
        return found | {"units": {" ".join(row.split()) for row in found["units"]}}
    before, after = words(before), words(after)
    out = [f"{'+' if line in after[what] else '-'} {what}: {line}" for what in ("files", "units")
           for line in sorted(before[what] ^ after[what])
           if what != "files" or not line.split(" ", 3)[3].startswith(stays)]
    lost = before["packages"] ^ after["packages"] if packages else before["packages"] - after["packages"]
    return out + [f"packages: {line}" for line in sorted(lost)]


async def alive(m) -> int:
    """The bot of the unit lives: its own sign (contracts 26.2) names the process that systemd has."""
    pid = (await sh(m, "systemctl show -p MainPID --value claude-rc-bot")).strip()
    assert pid.isdigit() and int(pid) > 0, "claude-rc-bot has no process"
    found = await sh(m, f"sleep 3; cat {HOME}/.local/state/claude-rc-bot/alive.json")
    assert re.search(rf'"pid": *{pid}\b', found), f"the sign of life is not of process {pid}: {found[:200]}"
    return int(pid)


async def works(world, app: bool = True, m=None) -> dict:
    """The lines of the end page (adding-a-pc.md 3.9), each asked of the system and not of the setup."""
    m = m or world.m
    found = {"bot": await alive(m)}
    if not app:
        return found
    found["root"] = (await sh(m, "systemctl is-active vpc-root")).strip()
    found["agent"] = (await sh(m, "systemctl --user is-active vpc-agent", user=USER)).strip()
    found["front"] = await sh(m, "for i in $(seq 30); do vpc status | grep -E 'links to the server: +[1-9]' && exit 0;"
                                 " sleep 2; done; exit 1", timeout=90)
    host = json.loads(await sh(m, f"cat {HOME}/.config/vpc/agent.json") or "{}").get("host")
    assert host, "agent.json names no address"
    found["cert"] = (await sh(m, f"curl -fsS --retry 20 --retry-delay 3 --retry-all-errors https://{host}/healthz",
                              timeout=90)).strip()
    assert found["cert"] == "ok", f"healthz says {found['cert']!r}"
    page = json.loads(await sh(m, f"curl -fsS https://{host}/config.json") or "{}")
    told = json.loads(await sh(m, "cat /etc/vpc/setup.json") or "{}")
    assert page.get("build") and page["build"] == told.get("build"), f"the page is {page.get('build')}"
    found["page"] = page["build"]
    return found


