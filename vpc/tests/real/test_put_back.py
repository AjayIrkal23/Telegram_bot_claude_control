"""Changes that are taken back (tests.md 3), those that no colleague notices: a scratch folder through every file action,
a service and a `sleep` of the test's own, a terminal, the display layout that is only checked. What is noticed stands
in test_put_back_alone.py, the screen in test_put_back_screen.py, everything of root in root_run.py.

`files.trash_empty` never runs on a real PC: it would empty his trash. Upload and download need a browser; the rows of
run.py do them in a test machine."""
import asyncio
import base64
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from vpc.agent.areas import terminal
from vpc.agent.context import VpcError
from vpc.agent.desktop import displays, layout
from vpc.agent.system.signals import started
from vpc.tests.real import book
from vpc.tests.real.hands import Browser, do, done, put_back

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAX+XDrQAAAABJRU5E"
                       "rkJggg==")


@pytest.fixture
def scratch():
    folder = tempfile.mkdtemp(prefix="vpc-selftest-", dir="/var/tmp")
    with put_back(f"the folder {folder}", lambda: shutil.rmtree(folder)):
        yield folder


def names(pc, folder: str) -> list[str]:
    return [entry["name"] for entry in do(pc, "files.list", path=folder, hidden=False, sort="name", desc=False,
                                          page=0)["entries"]]


def test_a_scratch_folder_goes_through_every_file_action(pc, scratch):
    a, b = f"{scratch}/a", f"{scratch}/b"
    do(pc, "files.mkdir", path=a)
    do(pc, "files.mkdir", path=b)
    Path(a, "note.txt").write_text("vpc selftest\n")
    Path(a, "dot.png").write_bytes(PNG)
    assert do(pc, "files.stat", path=f"{a}/note.txt")["size"] == 13
    assert names(pc, a) == ["dot.png", "note.txt"]
    assert do(pc, "files.read", path=f"{a}/note.txt", offset=0, limit=100, tail=False)["text"] == "vpc selftest\n"
    assert do(pc, "files.preview", path=f"{a}/dot.png")["data_url"].startswith("data:image/png")
    assert do(pc, "files.places")
    do(pc, "files.rename", path=f"{a}/note.txt", name="kept.txt")
    do(pc, "files.chmod", items=[f"{a}/kept.txt"], mode="0600", recursive=False)
    assert os.stat(f"{a}/kept.txt").st_mode & 0o777 == 0o600
    done(pc, do(pc, "files.copy", items=[f"{a}/kept.txt"], dest=b, overwrite=False))
    assert names(pc, b) == ["kept.txt"]
    done(pc, do(pc, "files.move", items=[f"{a}/dot.png"], dest=b, overwrite=False))
    assert names(pc, a) == ["kept.txt"] and names(pc, b) == ["dot.png", "kept.txt"]
    found = done(pc, do(pc, "files.search", root=scratch, q="kept", content=False))["rows"]
    assert len(found) == 2
    done(pc, do(pc, "files.du", path=scratch))
    do(pc, "files.delete", items=[f"{a}/kept.txt"])
    assert names(pc, a) == []


def test_a_file_of_the_test_goes_into_the_trash_and_comes_back(pc):
    """In the home folder, because nothing can be thrown away from /var/tmp. Only this one file is ever restored."""
    folder = tempfile.mkdtemp(prefix="vpc-selftest-", dir=os.path.expanduser("~"))
    with put_back(f"the folder {folder}", lambda: shutil.rmtree(folder)):
        item = Path(folder, f"{Path(folder).name}.txt")
        item.write_text("vpc selftest\n")

        def bring_back():
            if not item.exists():
                rows = do(pc, "files.trash_list")["rows"]
                do(pc, "files.restore", uris=[row["uri"] for row in rows if row["path"] == str(item)])
            assert item.exists(), f"{item.name} still lies in the trash"
        with put_back(f"{item.name} in the trash", bring_back):
            do(pc, "files.trash", items=[str(item)])
            assert not item.exists()


def test_a_service_of_the_users_own_takes_every_operation(pc):
    unit = Path(f"/run/user/{os.getuid()}/systemd/user/vpc-selftest.service")
    env = pc.run(pc.ctx.env())

    def systemctl(*words: str) -> str:
        return pc.run(pc.ctx.run(["systemctl", "--user", *words], env=env))[1].strip()
    if systemctl("show", "-p", "LoadState", "--value", unit.name) != "not-found":
        pytest.fail(f"there is a {unit.name} on this PC already; this test did not make it")

    def gone():
        systemctl("disable", "--now", unit.name)
        unit.unlink()
        systemctl("daemon-reload")
        systemctl("reset-failed", unit.name)
        assert systemctl("show", "-p", "LoadState", "--value", unit.name) == "not-found"
    unit.parent.mkdir(parents=True, exist_ok=True)
    unit.write_text("[Unit]\nDescription=vpc self test\n\n[Service]\nExecStart=/bin/sleep 600\n\n"
                    "[Install]\nWantedBy=default.target\n")
    with put_back(unit.name, gone):
        systemctl("daemon-reload")
        for op, ask, want in (("start", "is-active", "active"), ("restart", "is-active", "active"),
                              ("stop", "is-active", "inactive"), ("enable", "is-enabled", "enabled"),
                              ("disable", "is-enabled", "linked-runtime")):
            do(pc, "svc.user", unit=unit.name, op=op)
            got = systemctl(ask, unit.name)
            assert got == want or (op == "disable" and got != "enabled"), f"after {op}: {got}"


def test_a_sleep_of_the_users_own_is_slowed_and_ended(pc):
    child = subprocess.Popen(["sleep", "600"])
    with put_back("the sleep", lambda: (child.kill(), child.wait(5))):
        args = {"pid": child.pid, "start": started(child.pid)}
        do(pc, "proc.nice", **args, nice=10)
        assert os.getpriority(os.PRIO_PROCESS, child.pid) == 10
        do(pc, "proc.ionice", **args, **{"class": "idle"})
        do(pc, "proc.signal", **args, sig="term")
        assert child.wait(5) == -15


async def type_and_resize(pc, term: str) -> str:
    """As a browser on the terminal socket: Enter, then another size. The width that tmux has then."""
    browser = Browser()
    viewing = asyncio.ensure_future(pc.areas.sockets["term"](pc.ctx, browser, {"id": term, "cols": 80, "rows": 24}))
    await asyncio.sleep(1)
    browser.says(b"\r")
    browser.says('{"t":"resize","cols":100,"rows":30}')
    await asyncio.sleep(1.5)
    width = (await terminal.of(pc.ctx.app).tmux.run("display-message", "-p", "-t", f"={term}:", "#{window_width}"))[1]
    browser.leaves()
    await viewing
    return width.strip()


def test_a_terminal_is_made_written_resized_read_and_closed_with_its_scope(pc, scratch):
    kept = terminal.of(pc.ctx.app)
    kept.scoped = True                  # its own socket, but scopes as the installed agent makes them
    term = do(pc, "term.new", folder=scratch, cols=80, rows=24)["id"]

    def close():
        if any(row["id"] == term for row in pc.run(kept.rows())):
            do(pc, "term.close", id=term, everything=True)
        pc.run(kept.tmux.run("kill-server"))
    with put_back(f"the terminal {term}", close):
        do(pc, "term.paste", id=term, text="id -u; echo done-$((20+22))")
        assert pc.run(type_and_resize(pc, term), 30) == "100"

        async def printed() -> str:
            while "done-42\n" not in (text := (await pc.areas.handlers["term.history"](
                    pc.ctx, {"id": term, "lines": 100}))["text"] + "\n"):
                await asyncio.sleep(0.3)
            return text
        assert f"\n{os.getuid()}\n" in pc.run(printed(), 20)
        book.note("term.history")
        do(pc, "term.rename", id=term, title="vpc selftest")
        do(pc, "term.close", id=term, everything=True)
        with pytest.raises(VpcError):
            pc.run(kept.find(term))
        state = pc.run(pc.ctx.run(["systemctl", "--user", "is-active", f"vpcterm-{term}.scope"],
                                  env=pc.run(pc.ctx.env())))[1].strip()
        assert state != "active", "something of the terminal still runs"


def test_the_display_layout_that_is_on_passes_mutters_check_and_nothing_moves(pc):
    env = pc.run(pc.ctx.env())
    data = pc.run(displays.state(pc.ctx, env))
    if data is None:
        pytest.skip("this desktop has no Mutter, or nobody is logged in")
    now = displays.current(data)
    pc.run(displays.configure(pc.ctx, env, data[0], displays.VERIFY, layout.fitted(data, now)))
    assert displays.current(pc.run(displays.state(pc.ctx, env))) == now


def test_what_an_upgrade_would_change_is_only_simulated(pc):
    try:
        found = do(pc, "pkg.simulate", op="upgrade")
    except VpcError as error:
        if error.code != "not_supported":
            raise
        pytest.skip(str(error))
    assert set(found) >= {"install", "remove", "upgrade"}
    book.said.append(f"an upgrade would change {len(found['upgrade'])} and remove {len(found['remove'])} packages")
