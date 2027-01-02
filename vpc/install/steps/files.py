"""/opt/vpc and the venv: both are built beside the old ones, then both pairs trade places, each in one step,
between two marks in the journal that vpc-setup-boot reads after a power cut (28.6)."""
from ..debfile import file_name
from ..do import Do
from .want import put, want

NEW = "/opt/vpc.new"
BOOT = "/usr/local/lib/vpc-setup-boot"
BOOT_UNIT = "vpc-setup-boot.service"
COMMAND = '#!/bin/sh\nexec /usr/bin/python3 -I /opt/vpc/vpc/root/cli.py "$@"\n'     # contracts 2


def _copy(say: str, source: str, to: str, **more) -> Do:
    return Do(say, root=True, call="tree", args={"from": source, "to": to, "owner": "root", **more}, timeout=300)


def beside(w) -> list[Do]:
    """Complete in /opt/vpc.new and venv.new, while the old ones go on running."""
    gone = Do("Removing the new files", root=True, call="gone", args={"path": NEW})
    todo = [Do("Making the folder for the new version", root=True, call="folder",
               args={"path": NEW, "mode": 0o755, "owner": "root"}, back=(gone,)),
            _copy("Copying the programs", f"{w.rel}/opt", NEW),
            _copy("Copying the setup program", f"{w.rel}/install", f"{NEW}/install")]
    for name in ("requirements-app.txt", "requirements-bot.txt", "release.json"):
        todo.append(_copy(f"Copying {name}", f"{w.rel}/{name}", f"{NEW}/{name}"))
    if w.updating and w.app:
        todo.append(_copy("Keeping the parts of the page that is open", "/opt/vpc/web", f"{NEW}/web",
                          keep_assets="/opt/vpc/release.json"))
    todo.append(Do("Making the installer for your next PC", root=True, call="deb",
                   args={"from": w.rel, "to": f"{NEW}/release/{file_name(w.build)}"}, timeout=600))
    needs = "requirements-app.txt" if w.app else "requirements-bot.txt"
    ours = w.venv.rsplit("/", 1)[0]
    todo.append(Do(f"Making {ours}", call="folder", args={"path": ours, "mode": 0o700, "owner": "user"},
                   back=put(ours, False)))
    todo.append(Do("Making the Python environment", call="venv",
                   args={"path": f"{w.venv}.new", "requirements": f"{w.rel}/{needs}"}, timeout=0,
                   back=(Do("Removing the new environment", call="gone", args={"path": f"{w.venv}.new"}),)))
    return todo


def boot(w, release) -> list[Do]:
    """The start-up check, in place before the exchange; its program lies outside /opt/vpc."""
    program = release.path("systemd/vpc-setup-boot.py").read_text("utf-8")
    unit = release.path("systemd/" + BOOT_UNIT).read_text("utf-8").replace("@uid@", str(w.uid))
    off = (Do("Not starting it any more", root=True, call="service",
              args={"name": "vpc-setup-boot", "do": "disable"}),)
    return [Do("Writing the start-up check", root=True, write=(BOOT, 0o755, program), back=put(BOOT)),
            Do("Setting up the start-up check", root=True, call="unit", args={"name": BOOT_UNIT, "text": unit},
               back=put(f"/etc/systemd/system/{BOOT_UNIT}")),
            Do("Starting it with the PC", root=True, call="service", args={"name": "vpc-setup-boot", "do": "enable"},
               back=off if w.kind == "new" else ())]


def _announce(what: str, folder: str, back: tuple = ()) -> Do:
    """vpc-root sends an alarm when its code is another one at a start, unless this hash was announced (27.6)."""
    return Do(f"Telling the root service {what}", root=True, call="admin", soft=True, back=back,
              args={"cmd": "setup", "args": {"on": True, "code_of": folder}})


def exchange(w) -> list[Do]:
    pairs = ["/opt/vpc", w.venv]
    how = {"with": "before"} if w.kind == "back" else {}

    def mark(at: str) -> Do:
        return Do("Marking the exchange", root=True, call="boot_mark", args={"at": at, "pairs": pairs})

    def swap(say: str, path: str, root: bool) -> Do:
        return Do(say, root=root, call="swap", args={"path": path, **how},
                  back=(Do("Changing back", root=root, call="swap_back", args={"path": path, **how}),))

    return [mark("exchange"), swap("Putting the programs in their place", "/opt/vpc", True),
            swap("Putting the Python environment in its place", w.venv, False), mark("done")]


def do(answers: dict, facts: dict, release) -> list[Do]:
    w = want(answers, facts, release)
    todo = [] if w.kind == "back" else beside(w)
    todo += boot(w, release)
    if w.updating and w.app:
        todo.append(_announce("what comes", NEW if w.kind != "back" else "/opt/vpc.before",
                              (_announce("what is back", "/opt/vpc"),)))     # runs when the old pair is in place again
    todo += exchange(w)
    todo.append(Do("Writing the command vpc", root=True, write=("/usr/local/bin/vpc", 0o755, COMMAND),
                   back=put("/usr/local/bin/vpc")))
    return todo
