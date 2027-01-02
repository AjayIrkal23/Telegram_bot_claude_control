"""The working copy in a machine, put there as install.md 1 would but without the setup program, and the snapshot
`app-<12 of the SHA-256 of what was installed>` on top of `ready` that holds it, so that a case that breaks the machine
costs seconds. `install_deb` is the other way: the real release file and the real setup."""
import asyncio
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from vpc.tests.machines import image, told
from vpc.tests.machines.machine import USER, Machine
from vpc.tests.machines.places import HOME

REPO = Path(__file__).resolve().parents[3]
WEB = ("src", "public", "tg", "index.html", "package.json", "package-lock.json", "vite.config.ts",
       "scripts/compress.mjs")
PYTHON = {"22.04": "310", "24.04": "312", "26.04": "314", "26.10": "314"}
LOCKED = ("requirements-app.txt", "requirements-bot.txt")
FAKES, FAKED = REPO / "vpc/tests/data/claude/bin", ("claude", "gh")  # no machine can log in to Claude or GitHub
RELEASE: Path | None = None          # run.py --release: the folder with the files of vpc/release.sh, in place of the tree
KEPT = 2 * 3600                      # seconds in which a snapshot of an older state stays in any case


def digest(root: Path, parts) -> str:
    total = hashlib.sha256()
    for part in parts:
        top = root / part
        for path in sorted([top] if top.is_file() else top.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                total.update(f"{path.relative_to(root)}\0".encode() + hashlib.sha256(path.read_bytes()).digest())
    return total.hexdigest()


def _build(kind: str, key: str, make) -> Path:
    """What `make(folder)` builds, once for each state of its sources."""
    home = HOME / "build"
    home.mkdir(parents=True, exist_ok=True)
    done = home / f"{kind}-{key[:16]}"
    with open(home / f".{kind}", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not done.exists():
            part = Path(tempfile.mkdtemp(prefix=".part-", dir=home))
            try:
                make(part)
                for old in home.glob(f"{kind}-*"):
                    shutil.rmtree(old, ignore_errors=True)
                part.rename(done)
            finally:
                shutil.rmtree(part, ignore_errors=True)
    return done


def _call(words: list[str], cwd: Path, **env: str) -> None:
    done = subprocess.run(["nice", "-n", "10", *words], cwd=cwd, capture_output=True, text=True, timeout=600,
                          env={**os.environ, **env})
    if done.returncode:
        raise RuntimeError(f"{' '.join(words[:3])} in {cwd}:\n{(done.stdout + done.stderr)[-3000:]}")


def web() -> Path:
    """The page as release.sh builds it, without the type check and without drawing icons into the tree."""
    source = REPO / "vpc/web"

    def make(to: Path) -> None:
        # --bypass-lock: vite refuses a second build of one project, and somebody else's may run; ours has its own folder
        _call(["node_modules/.bin/vite", "build", "--outDir", str(to), "--emptyOutDir", "--logLevel", "error",
               "--bypass-lock"], source)
        _call(["node", "scripts/compress.mjs", str(to)], source)
    return _build("web", digest(source, WEB), make)


def door() -> Path:
    source = REPO / "vpc/door"
    made = _build("door", digest(source, sorted(p.name for p in source.glob("*.go")) + ["go.mod", "go.sum"]),
                  lambda to: _call(["go", "build", "-p", "2", "-trimpath", "-buildvcs=false", "-o",
                                    str(to / "vpc-door"), "."], source, CGO_ENABLED="0"))
    return made / "vpc-door"


def built_deb(folder: Path) -> Path:
    """The release file that vpc/release.sh wrote into `folder`."""
    deb = next(iter(sorted(folder.glob("*.deb"))), None)
    if deb is None:
        raise RuntimeError(f"no .deb of vpc/release.sh lies in {folder}")
    return deb


def package(to: Path) -> tuple[Path, str]:
    """The release folder (contracts 28.1) of the tree, or of RELEASE, made at `to`, and the name of its snapshot."""
    if RELEASE:
        _call(["dpkg-deb", "-x", str(built_deb(RELEASE)), str(to)], REPO)
        to = to / "usr/lib/docketrun-assist"
    else:
        from vpc import release
        release.assemble(REPO, web(), door(), to, [])
    here = Path(__file__).parent
    how = (to / "release.json").read_bytes() + (here / "tree.py").read_bytes() + (here / "told.py").read_bytes()
    return to, hashlib.sha256(how + digest(FAKES, FAKED).encode()).hexdigest()[:12]


def wheels(ubuntu: str, release: Path = REPO / "vpc") -> Path:
    """A mirror of the wheels of both requirement files in `release` for this Python, made once for each state."""
    version = PYTHON[ubuntu]
    files = [release / name for name in LOCKED]
    key = digest(release, LOCKED)

    def make(to: Path) -> None:
        # pip runs under that very Python: it takes the markers of a requirement file from the one that runs it.
        # No configuration of this PC: another index of it must not be asked.
        python = f"{version[0]}.{version[1:]}"
        for requirements in files:
            _call(["uv", "run", "--no-project", "--python", python, "--with", "pip", "python", "-m", "pip",
                   "download", "--quiet", "--only-binary=:all:", "--require-hashes", "--retries", "5",
                   "--index-url", "https://pypi.org/simple", "-r", str(requirements), "-d", str(to)],
                  REPO / "vpc", PIP_CONFIG_FILE="/dev/null")
    return _build(f"wheels{version}", key, make)


async def _do(m: Machine, script: str, timeout: float = 120, user: str = "root") -> str:
    rc, out, error = await m.run(f"set -e\n{script}", user=user, timeout=timeout)
    if rc:
        raise RuntimeError(f"in the machine ({user}): {script.splitlines()[0][:120]} ... ended with {rc}\n"
                           f"{(out + error)[-3000:]}")
    return out


async def extension(m: Machine, found: str) -> None:
    """install.md 1, step 8, by the setup's own call for the user: on Wayland the windows and the clipboard are only
    there with our GNOME extension, which GNOME loads at its next start. `found`: the folder of the release for it."""
    from vpc.install.steps.desktop import NAME
    if not found:
        raise RuntimeError("no extension of the release names the GNOME of this machine")
    asked = {"home": f"/home/{USER}", "name": "extension",
             "args": {"name": NAME, "on": True, "from": f"/opt/vpc/vpc/extension/{found}"}}
    said = await _do(m, f"echo '{json.dumps(asked)}' | /usr/bin/python3 -I -B /opt/vpc/install/calls_user.py", user=USER)
    if "ok" not in json.loads(said):
        raise RuntimeError(f"the GNOME extension was not added: {said.strip()}")


async def install(m: Machine, app: bool = True) -> None:
    from vpc.install import releasefile
    from vpc.install.steps import desktop, packages
    ubuntu = m.data["ubuntu"]
    wayland = app and m.data["session"] == "wayland"
    wanted = packages.names(app, {"desktop": "gnome" if m.data["desktop"] else None, "ubuntu": ubuntu})
    await _do(m, "export DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1\n"
              f"apt-get install -y -q --no-upgrade -o DPkg::Lock::Timeout=300 {' '.join(wanted)} >/dev/null", 900)
    with tempfile.TemporaryDirectory(prefix="vpcm-") as scratch:
        folder, _ = package(Path(scratch) / "release")
        release = releasefile.release(folder)
        found = desktop.folder(release, (await _do(m, "gnome-shell --version")).split()[-1]) if wayland else ""
        await m.put(folder / "opt", "/opt/vpc")
        await m.put(folder / "install", "/opt/vpc/install")
        for name in (*LOCKED, "release.json"):
            await m.put(folder / name, f"/opt/vpc/{name}")
        for number, (path, (text, mode, owner)) in enumerate(told.settings(app, release).items()):
            local = Path(scratch) / f"file{number}"
            local.write_text(text)
            await m.put(local, path)
            await _do(m, f"chmod {mode:o} '{path}'; chown {owner}:{owner} '{path}'")
        await m.put(wheels(ubuntu, folder), "/var/tmp/vpc-wheels")
    for name, target in zip(FAKED, (f"/home/{USER}/.local/bin/claude", "/usr/local/bin/gh")):
        await m.put(FAKES / name, target)
        await _do(m, f"chmod 755 {target}")
    who = image.identity()
    needs = LOCKED[0] if app else LOCKED[1]
    await _do(m, "chmod -R u=rwX,go=rX /opt/vpc /var/tmp/vpc-wheels; chmod 755 /opt/vpc/door/vpc-door\n"
              f"install -d -o {USER} -g {USER} /home/{USER}/projects /home/{USER}/projects/demo\n"
              f"install -d -o {USER} -g {USER} -m 700 /home/{USER}/.local /home/{USER}/.local/share "
              f"/home/{USER}/.local/share/vpc /home/{USER}/.config/vpc /home/{USER}/.config/claude-rc-bot\n"
              f"chown -R {USER}:{USER} /home/{USER}/.config /home/{USER}/.local\n"
              f"loginctl enable-linger {USER}")
    if wayland:
        await extension(m, found)
    await _do(m, "python3 -m venv ~/.local/share/vpc/venv\n"
              "~/.local/share/vpc/venv/bin/pip install -q --no-index --find-links /var/tmp/vpc-wheels "
              f"--only-binary :all: --require-hashes -r /opt/vpc/{needs}", 600, USER)
    if app:
        await _do(m, "systemctl daemon-reload; systemctl enable -q --now vpc-root\n"
                  "for i in $(seq 60); do [ -S /run/vpc/root.sock ] && break; sleep 0.5; done\n"
                  "cd /tmp && /usr/bin/python3 -I -B -c 'import sys; sys.path.insert(0, \"/opt/vpc\")\n"
                  f"from vpc.root import cli; cli.admin(\"pin\", new_pin=\"{who['pin']}\")'")
        await _do(m, "systemctl --user daemon-reload; systemctl --user enable -q --now vpc-agent || "
                  "{ journalctl --user -u vpc-agent -n 30 --no-pager; exit 1; }", 150, USER)
    await _do(m, "systemctl daemon-reload; systemctl enable -q --now claude-rc-bot")


async def install_deb(m: Machine, answers: dict) -> None:
    """The release file of vpc/release.sh, opened with apt, and its setup with these answers (contracts 28.2)."""
    with tempfile.TemporaryDirectory(prefix="vpcm-") as scratch:
        if not RELEASE:
            _call(["bash", str(REPO / "vpc/release.sh"), "--out", scratch], REPO)
        deb = built_deb(RELEASE or Path(scratch))
        given = Path(scratch) / "answers.json"
        given.write_text(json.dumps(answers))
        askpass = Path(scratch) / "askpass"
        askpass.write_text(f"#!/bin/sh\necho {image.password()}\n")
        await m.put(deb, f"/root/{deb.name}")
        await m.put(given, f"/home/{USER}/.vpc-answers.json")
        await m.put(askpass, f"/home/{USER}/.vpc-askpass")
    await _do(m, f"DEBIAN_FRONTEND=noninteractive apt-get install -y -q /root/{deb.name} >/dev/null\n"
              f"chown {USER}:{USER} /home/{USER}/.vpc-answers.json /home/{USER}/.vpc-askpass\n"
              f"chmod 600 /home/{USER}/.vpc-answers.json; chmod 700 /home/{USER}/.vpc-askpass", 600)
    await _do(m, "SUDO_ASKPASS=$HOME/.vpc-askpass /usr/bin/python3 -I -B /usr/lib/docketrun-assist/install/main.py "
              "--answers $HOME/.vpc-answers.json", 1800, USER)


def forget(column: str, keep: Path) -> None:
    """The snapshots of older states of the tree. Not one that a machine of some run stands on (it opens the file again
    after a power cut), nor a young one (another run may just have chosen it)."""
    used = {note.read_text() for note in (HOME / "run").glob("*-*/base")}
    for old in keep.parent.glob("app-*.qcow2"):
        if old != keep and old.name.endswith("-bot.qcow2") == keep.name.endswith("-bot.qcow2") \
                and str(old) not in used and time.time() - old.stat().st_mtime > KEPT:
            old.unlink(missing_ok=True)


async def snapshot(column: str, app: bool = True) -> Path:
    """The image with this state of the tree installed, made by the first that needs it."""
    with tempfile.TemporaryDirectory(prefix="vpcm-") as scratch:
        _, sha = package(Path(scratch) / "release")
    path = image.image(column, f"app-{sha}" if app else f"app-{sha}-bot")
    if not image.image(column).is_file():
        raise RuntimeError(f"no image of {column}: python vpc/tests/machines/image.py rebuild {column}")
    with open(path.parent / ".making", "w") as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                await asyncio.sleep(2)
        if not path.is_file():
            print(f"machines: making {column}/{path.name}", file=sys.stderr, flush=True)
            async with Machine(column) as m:
                await install(m, app)
                await m.shutdown()
                os.replace(m.disk, path)
            forget(column, path)
    return path
