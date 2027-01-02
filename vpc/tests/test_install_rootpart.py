"""The root part and its socket, and the window's end of it (contracts 28.2)."""
import importlib
import io
import json
import os
import pwd
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import pytest

from installfakes import PASSWORD, PIN, PROGRAM, TOKEN, Bench, answers
from vpc.install import remote, rootpart, serve, state

runner = importlib.import_module("vpc.install.run")
ME = pwd.getpwuid(os.getuid())
FRONT, TICKET = {"host": "pc.example", "key": "front-key-secret"}, "7a" * 32


class Killed(BaseException):
    pass


@pytest.fixture
def bench(monkeypatch):
    folder = Path(tempfile.mkdtemp(prefix="vr"))                   # short: a socket path holds 107 bytes
    made = Bench(folder, monkeypatch)
    home = ME.pw_dir.lstrip("/")                                    # the root part asks the system for the home
    for path in (".config/systemd/user", ".local/share/gnome-shell/extensions", ".local/state"):
        (made.root / home / path).mkdir(parents=True)
    (made.state / "home").write_text(home)
    monkeypatch.setenv("SUDO_USER", "")
    yield made
    shutil.rmtree(folder, ignore_errors=True)


def _line(kind: str = "new", **more) -> str:
    told = answers(folders=[f"{ME.pw_dir}/CODE"])
    given = {"front": FRONT, "ticket": TICKET} | more
    return json.dumps({"kind": kind, "user": ME.pw_name, "answers": told} | given) + "\n"


class Part:
    """rootpart.main in a thread, as the unit runs it."""

    def __init__(self, bench: Bench, line: str):
        self.bench, self.out, self.code, self.died = bench, io.StringIO(), None, False
        self.thread = threading.Thread(target=self._run, args=(line,), daemon=True)
        self.thread.start()

    def _run(self, line):
        try:
            self.code = rootpart.main(io.StringIO(line), self.out, self.bench.root, self.bench.path(PROGRAM),
                                      self.bench.wire)
        except Killed:
            self.died = True

    def first(self) -> dict:
        until = time.monotonic() + 20
        while not self.out.getvalue() and time.monotonic() < until:
            time.sleep(0.02)
        return json.loads(self.out.getvalue().splitlines()[0])

    def window(self) -> remote.Remote:
        return remote.Remote(str(self.bench.root / "run/vpc-setup/sock"), patience=5, ticket=TICKET)

    def ended(self, window=None) -> dict:
        window, seen = window or self.window(), 0
        while True:
            found = window.progress(seen, 5)
            seen = found["seen"]
            if found["ended"] or "asks" in found:
                return found

    def close(self):
        self.window().end()
        self.thread.join(20)
        assert not self.thread.is_alive()


@pytest.mark.parametrize("line", [
    "not json", "{}", '{"kind": "shell", "user": "u"}', '{"kind": "new", "user": "u", "steps": []}',
    '{"kind": "new", "user": 5}', '{"kind": "new", "user": "u", "answers": "x"}',
    '{"kind": "new", "user": "u", "front": {"host": "a", "path": "/"}}',
])
def test_an_unknown_kind_field_or_type_is_refused(line):
    with pytest.raises(rootpart.Refused, match="not a request of the setup"):
        rootpart.parse(line)


def test_it_serves_the_user_of_this_pc_only(tmp_path):
    with pytest.raises(rootpart.Refused, match="own user"):
        rootpart.context(tmp_path, "root")
    with pytest.raises(rootpart.Refused, match="no user"):
        rootpart.context(tmp_path, "nobody-of-that-name")
    (tmp_path / "etc/vpc").mkdir(parents=True)
    (tmp_path / "etc/vpc/setup.json").write_text('{"user": "somebody"}')
    with pytest.raises(rootpart.Refused, match="belongs to somebody"):
        rootpart.context(tmp_path, ME.pw_name)


def test_one_build_number_with_other_files_is_refused_before_anything_is_done(bench):
    there = {"build": bench.release.build, "files": {"bot.py": "0" * 64}}
    bench.put("/opt/vpc/release.json", json.dumps(there))
    before = bench.tree()
    part = Part(bench, _line("update", foreground=True))
    part.thread.join(30)
    assert part.first() == {"ok": False, "msg": "Write what is new into vpc/changes.json first."} and part.code == 2
    assert bench.tree() == before


def test_a_setup_runs_to_its_end_without_a_window(bench):
    part = Part(bench, _line())
    assert part.first() == {"ok": True}
    until = time.monotonic() + 60
    while (state.read_state(bench.root) or {}).get("state") != "done" and time.monotonic() < until:
        time.sleep(0.1)
    window = part.window()
    assert window.state()["at"] == "done", window.log()[-2000:]
    rows = window.progress()["rows"]
    assert rows and {row["state"] for row in rows} == {"done"}
    for secret in (TOKEN, PIN, PASSWORD):
        assert secret not in window.log() and secret not in json.dumps(rows)
    assert not (state.folder(bench.root) / "run.json").exists()
    with pytest.raises(remote.Refused, match="does not know that"):
        window._ask("run", steps=[])
    part.close()
    assert part.code == 0 and not (bench.root / "run/vpc-setup/sock").exists()


def test_stop_from_the_window_puts_back(bench, monkeypatch):
    real, gate = runner.perform, threading.Event()

    def held(ctx, do, say=lambda line: None):
        if do.call == "venv":
            gate.wait(20)
        real(ctx, do, say)

    monkeypatch.setattr(runner, "perform", held)
    before = bench.tree()
    part = Part(bench, _line())
    assert part.first() == {"ok": True}
    window = part.window()
    with pytest.raises(remote.Refused, match="still running"):
        window.end()
    window.stop()
    gate.set()
    found = part.ended(window)
    assert found["ended"] == "stopped" and found["error"] == runner.STOPPED
    assert bench.tree() == before
    part.close()
    assert part.code == 3


def test_a_setup_that_was_cut_off_goes_on_and_asks_for_the_pin_again(bench, monkeypatch):
    real = runner.perform

    def cut(ctx, do, say=lambda line: None):
        if do.call == "venv":
            raise Killed
        real(ctx, do, say)

    monkeypatch.setattr(runner, "perform", cut)
    dead = Part(bench, _line(foreground=True))
    dead.thread.join(60)
    assert dead.died
    kept = (state.folder(bench.root) / "run.json")
    assert kept.stat().st_mode & 0o777 == 0o600
    text = kept.read_text() + (state.folder(bench.root) / "journal").read_text()
    assert PIN not in text and PASSWORD not in text
    monkeypatch.setattr(runner, "perform", real)

    again = Part(bench, _line())
    assert again.first() == {"ok": False, "msg": "A setup was broken off. At this PC: sudo vpc setup, then choose Go "
                                                 "on or Put everything back."}       # it names the way on
    again.thread.join(20)

    part = Part(bench, json.dumps({"kind": "resume", "user": ME.pw_name, "ticket": TICKET}) + "\n")
    assert part.first() == {"ok": True}
    window = part.window()
    given = {"pin": PIN, "password": PASSWORD}
    for _ in range(3):
        found = part.ended(window)
        if "asks" not in found:
            break
        window.secret(found["asks"], given.pop(found["asks"]))
        time.sleep(0.2)
    assert found["ended"] == "ok" and not given, (found, window.log()[-2000:])
    assert PIN not in window.log() and PASSWORD not in window.log()
    part.close()


def test_a_second_user_gets_no_answer(tmp_path):
    class Nothing:
        uid, log = 0, None

    path = tempfile.mktemp(prefix="vs")
    sock = socket.socket(socket.AF_UNIX)
    sock.bind(path)
    sock.listen(1)
    running = serve.Running("new", Nothing(), {}, {}, [])
    thread = threading.Thread(target=serve.serve, args=(running, sock, {os.getuid() + 1}, 1), daemon=True)
    thread.start()
    try:
        with pytest.raises(remote.Refused, match="Only the user who started"):
            remote.Remote(path, patience=2).state()
    finally:
        running.closed.set()
        thread.join(5)
        sock.close()
        os.unlink(path)


def test_what_asks_for_the_password():
    assert remote.asker({}, True, True) == []
    assert remote.asker({"SUDO_ASKPASS": "/x"}, False, False) == ["sudo", "-A"]
    assert remote.asker({}, True, False) == ["sudo"] and remote.asker({}, False, False) == ["pkexec"]


def test_the_password_is_asked_once_and_the_answers_go_on_stdin(bench, monkeypatch):
    monkeypatch.setenv("PATH", f"{bench.bin}:{os.environ['PATH']}")
    monkeypatch.setenv("SUDO_ASKPASS", "/nowhere")
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    window = remote.launch("new", "u", answers(), FRONT, False, False, run=subprocess)
    assert isinstance(window, remote.Remote)
    told = json.loads((bench.fakes / "asked.json").read_text())
    assert told["answers"]["pin"] == PIN and told["kind"] == "new"
    log = (bench.fakes / "calls.log").read_text()
    assert "sudo -A systemd-run --collect --pipe --quiet --unit=vpc-setup -p TimeoutStopSec=600 " \
        "/usr/bin/python3 -I -B" in log
    assert PIN not in log and TOKEN not in log and PASSWORD not in log
    (bench.state / "wrong-password").touch()
    with pytest.raises(remote.Refused, match="Without the administrator's password nothing can be installed"):
        remote.launch("new", "u", answers(), FRONT, False, False, run=subprocess)
