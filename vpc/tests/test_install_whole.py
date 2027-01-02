"""The setup put together (tests.md 1.3): every argument of `vpc setup` once on a made-up PC, with the real questions,
facts, server line, Telegram calls, plan and steps, so that the two halves of the setup meet each other and not
stand-ins. Nothing is left of it afterwards, and the package that it builds for the next PC is the released one."""
import importlib
import io
import json
import sys
import threading

import pytest
from installfakes import PASSWORD, PIN, PROGRAM, Bench
from test_install_world import ME, TOKEN, Front, Programs, fake, invitation, server_line  # noqa: F401 - fixture

import vpc.common
import vpc.install
from vpc.common import code_hash, page
from vpc.install import debfile, facts, line, main, reach, remote, rootpart, state, telegram
from vpc.install.setup import Setup

runner = importlib.import_module("vpc.install.run")
HOME = ME.pw_dir
REAL = ((vpc.install, facts), (vpc.install, line), (vpc.install, telegram), (vpc.common, page),
        (vpc.common, code_hash))


class Killed(BaseException):
    pass


class Ran:
    """What the window sees of a run that has ended already."""

    def __init__(self, code, said):
        self.code, self.said = code, said

    def state(self):
        return {"at": "ended"}

    def progress(self, after=0, wait=0):
        return {"rows": [], "seen": after + 1, "ended": "ok" if self.code == 0 else "failed", "error": self.said}

    def end(self):
        pass


class Pc:
    def __init__(self, tmp_path, monkeypatch, telegram_):
        self.folder, self.telegram = tmp_path, telegram_
        self.bench = Bench(tmp_path / "bench", monkeypatch)
        for package, module in REAL:                     # the bench puts stand-ins where these belong
            monkeypatch.setitem(sys.modules, module.__name__, module)
            monkeypatch.setattr(package, module.__name__.rpartition(".")[2], module)
        self._files()
        # the bot of before is on and runs (`_files`), and systemctl says so to the facts
        self.front, self.programs = Front(tmp_path), Programs(**{
            "systemctl is-enabled claude-rc-bot": "enabled", "systemctl is-active claude-rc-bot": "active"})
        monkeypatch.setattr(facts, "_who", lambda root: (ME.pw_name, ME.pw_uid, ME.pw_gid, HOME, "/bin/sh"))
        monkeypatch.setattr(facts, "facts", lambda root, run=None, real=facts.facts: real(root, self.programs))
        monkeypatch.setattr(reach, "CONNECT", self.front.connect)
        monkeypatch.setattr(reach, "online", lambda *_: True)
        monkeypatch.setattr(reach, "config_of", lambda *a, **k: None)
        monkeypatch.setattr(remote, "SOCK", str(tmp_path / "no.sock"))
        monkeypatch.setenv("SUDO_USER", "")

    def _files(self):
        bench, home = self.bench, HOME.lstrip("/")
        for path in (".config/systemd/user", ".local/share/gnome-shell/extensions", ".local/state", "Documents"):
            (bench.root / home / path).mkdir(parents=True)
        (bench.state / "home").write_text(home)
        bench.put("/etc/os-release", 'ID=ubuntu\nVERSION_ID="22.04"\nPRETTY_NAME="Ubuntu 22.04.5 LTS"\n')
        bench.put("/etc/hostname", "girni\n")
        bench.put("/etc/machine-id", "0123456789abcdef\n")
        bench.put("/etc/passwd", f"{ME.pw_name}:x:{ME.pw_uid}:{ME.pw_gid}::{HOME}:/bin/sh\n")
        bench.put("/usr/bin/gnome-shell", "")
        bench.put("/sys/class/net/eno1/type", "1\n")
        bench.put("/sys/class/net/eno1/address", "aa:bb:cc:dd:ee:ff\n")
        (bench.root / "run/systemd/system").mkdir(parents=True)
        # the bot that runs on this PC already
        bench.put("/etc/systemd/system/claude-rc-bot.service",
                  f"[Service]\nWorkingDirectory={HOME}/old-bot\nEnvironmentFile={HOME}/old-bot/.env\n")
        bench.put(f"{HOME}/old-bot/.env", f"TELEGRAM_BOT_TOKEN={TOKEN}\nALLOWED_USER_IDS=7\nPC_NAME=girni\n", 0o600)
        (bench.state / "active/claude-rc-bot").touch()
        (bench.state / "enabled/claude-rc-bot").touch()

    def launch(self, kind, user, answers, front, staging, purge, sock=None):
        msg = {"kind": kind, "user": user, "answers": answers, "front": front, "staging": staging, "purge": purge,
               "foreground": True}
        out, got = io.StringIO(), []

        def work():                                       # a thread: the root part takes SIGTERM for itself
            try:
                got.append(rootpart.main(io.StringIO(json.dumps(msg) + "\n"), out, self.bench.root,
                                         self.bench.path(PROGRAM), self.bench.wire))
            except Killed:
                got.append(None)

        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        thread.join(120)
        assert got, f"the run of {kind} did not end: {out.getvalue()}"
        return Ran(got[0], out.getvalue())

    def vpc_setup(self, *args, **answers) -> int:
        given = self.folder / "answers.json"
        given.write_text(json.dumps(answers))
        given.chmod(0o600)

        def make(release, staging):
            return Setup(release, root=self.bench.root, run=self.programs, launch=self.launch, sock=remote.SOCK,
                         staging=staging)

        return main.main([*args, "--answers", str(given)], env={}, make=make, program=self.bench.path(PROGRAM))

    def line(self, **more) -> str:
        return server_line(self.front.sha256, **more)


@pytest.fixture
def pc(tmp_path, monkeypatch, fake):  # noqa: F811
    fake.started.add(7)
    found = Pc(tmp_path, monkeypatch, fake)
    yield found
    found.front.close()


def test_every_argument_of_vpc_setup_and_then_the_pc_is_as_before(pc, monkeypatch, capsys):
    bench, before = pc.bench, (pc.bench.tree(), pc.bench.system())

    def did(*args, **answers):
        code = pc.vpc_setup(*args, **answers)
        said = capsys.readouterr().out
        assert code == 0, f"vpc setup {' '.join(args)}: {said}"
        return said

    new = {"name": "studio", "shared": {"who": "no"}, "server": pc.line(), "bot": {"token": TOKEN}, "owner": 7,
           "folders": ["~/Documents"], "pin": PIN, "login": {"how": "new", "user": "ajay", "password": PASSWORD}}
    assert "Nothing was changed." in did("--text", "--dry-run", **new)
    assert (bench.tree(), bench.system()) == before
    did("--staging", **new)
    released = debfile.build(bench.path(PROGRAM), pc.folder / "released.deb")
    assert [one.read_bytes() for one in bench.path("/opt/vpc/release").glob("*.deb")] == [released.read_bytes()]
    did("--golive")
    did("--change", "name", name="studio-two")
    did("--change", "shared", shared={"who": "own", "view_first": True, "notice": True, "updates": "list_only"})
    did("--change", "bot", bot={"token": "4243:another-made-up-token-0123456789ab"}, owner=7)
    did("--change", "server", server=pc.line())
    assert pc.vpc_setup("--change", "address", server={"no_address": True}) == 2
    assert "remove the app and set up again" in capsys.readouterr().out
    did("--change", "address", server=pc.line(), login={"how": "later"})
    front = {"addr": "pc.example.org:443", "cert_sha256": pc.front.sha256}
    did("--change", "join", invite=invitation(front=front, bot="4243:another-made-up-token-0123456789ab"))
    did("--repair")
    bench.make_release("2026-12-26.1", "two")
    real = runner.perform

    def cut(ctx, do, say=lambda line: None):              # the power goes at the last step
        if do.call == "state":
            raise Killed
        real(ctx, do, say)

    monkeypatch.setattr(runner, "perform", cut)
    assert pc.vpc_setup("--update") == 1
    monkeypatch.setattr(runner, "perform", real)
    assert state.folder(bench.root).joinpath("journal").exists()
    did("--resume")
    did("--back")
    did("--bot-back")
    did("--remove", "--purge")

    kept = "".join(one.read_text(errors="replace") for one in state.folder(bench.root).rglob("*") if one.is_file())
    assert not [one for one in (TOKEN, PIN, PASSWORD) if one in kept]
    after = (bench.tree(), bench.system())
    after[1]["pkg"] = before[1]["pkg"]                    # 28.6: what apt brought stays without a question
    changed = sorted(path for path in {*before[0], *after[0]} if before[0].get(path) != after[0].get(path)
                     and not path.startswith(PROGRAM.lstrip("/")))       # the package itself: the test replaced it
    assert changed == []                        # test-machines.md 5: no file and no folder of ours is left
    assert after[1] == before[1]
