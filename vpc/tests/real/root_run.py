"""The verbs of vpc-root on a real PC, on things that this program makes itself (tests.md 3). The lead starts it:

    sudo -A [VPC_REAL_PC=name] /usr/bin/python3 -I -B vpc/tests/real/root_run.py <case> ...

Without a name it does nothing. What it makes is named vpc-selftest and goes away again. The verbs run in a vpc-root of
its own with its folders in /var/tmp, so the running one keeps its state; only undo_timer and undo_restart use the
installed one, because they are about its timer and its start."""
import asyncio
import base64
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from vpc.common.protocol import VpcError  # noqa: E402
from vpc.root import undo  # noqa: E402
from vpc.root.runner import Runner  # noqa: E402
from vpc.root.verbs import processes, terminals  # noqa: E402
from vpc.root.wayback import WayBack  # noqa: E402
from vpc.tests.real import book  # noqa: E402
from vpc.tests.real.root_bench import Bench, NotHere, installed  # noqa: E402

UNIT = "vpc-selftest.service"


async def goes_back(bench: Bench, restart: bool) -> None:
    """A change of a scratch file that nobody keeps, with the real timer and undo.py of the installed app."""
    real = installed()
    runner = Runner(real)

    async def run(argv, input=None, timeout=60, env=None):
        return await asyncio.to_thread(runner, argv, input, timeout, env)
    way = WayBack(SimpleNamespace(config=real, run=run, runner=runner))
    path = Path(f"/run/vpc-selftest-{secrets.token_hex(4)}")
    path.write_bytes(b"before\n")
    path.chmod(0o644)
    change = SimpleNamespace(id=secrets.token_hex(6), kind="rev", what="vpc self test", seconds=60, point="", undo={
        "files": {str(path): {"b64": base64.b64encode(b"before\n").decode(), "mode": 0o644}}, "run": []})
    try:
        await way.arm(change, [], False)
        path.write_bytes(b"after\n")
        if restart:
            await way.command(["systemctl", "restart", "vpc-root"])
        for _ in range(30 if restart else 90):
            if path.read_bytes() == b"before\n":
                break
            await asyncio.sleep(1)
        assert path.read_bytes() == b"before\n", f"the change did NOT go back: {path} still has the new text"
        if restart:
            assert await bench.output("systemctl", "is-active", f"vpc-undo-{change.id}.timer") != "active"
    finally:
        with undo.lock(real.state_dir):
            undo.drop(undo.pending(real.state_dir, change.id))
        await way.quiet(["systemctl", "stop", f"vpc-undo-{change.id}.timer"])
        path.unlink(missing_ok=True)


async def undo_timer(bench: Bench) -> None:
    await goes_back(bench, restart=False)


async def undo_restart(bench: Bench) -> None:
    await goes_back(bench, restart=True)


async def selftest_unit(bench: Bench) -> None:
    unit = Path("/run/systemd/system", UNIT)
    assert await bench.output("systemctl", "show", "-p", "LoadState", "--value", UNIT) == "not-found", \
        f"there is a {UNIT} already; this program did not make it"
    unit.write_text("[Unit]\nDescription=vpc self test\n\n[Service]\nExecStart=/bin/sleep 600\n\n"
                    "[Install]\nWantedBy=multi-user.target\n")
    try:
        await bench.output("systemctl", "daemon-reload")
        for op, ask, fits in (("start", "is-active", lambda got: got == "active"),
                              ("restart", "is-active", lambda got: got == "active"),
                              ("stop", "is-active", lambda got: got == "inactive"),
                              ("enable", "is-enabled", lambda got: got == "enabled"),
                              ("disable", "is-enabled", lambda got: got != "enabled"),
                              ("mask", "is-enabled", lambda got: got.startswith("masked")),
                              ("unmask", "is-enabled", lambda got: not got.startswith("masked"))):
            await bench.verb("svc.system", unit=UNIT, op=op)
            got = await bench.output("systemctl", ask, UNIT)
            assert fits(got), f"after {op}: {got}"
    finally:
        for words in (("unmask", UNIT), ("disable", "--now", UNIT)):
            await bench.output("systemctl", *words)
        unit.unlink()
        await bench.output("systemctl", "daemon-reload")
        await bench.output("systemctl", "reset-failed", UNIT)
        left = await bench.output("systemctl", "show", "-p", "LoadState", "--value", UNIT)
        assert left == "not-found", f"{UNIT} was NOT removed: {left}"


async def root_files(bench: Bench) -> None:
    folder = Path(tempfile.mkdtemp(prefix="vpc-selftest-", dir="/var/tmp"))
    try:
        a, b = str(folder / "a"), str(folder / "b")
        await bench.verb("rfiles.mkdir", path=a)
        await bench.verb("rfiles.mkdir", path=b)
        await bench.verb("rfiles.write", path=f"{a}/note.txt", text="vpc selftest\n", sha256="")
        assert (await bench.verb("rfiles.read", path=f"{a}/note.txt"))["text"] == "vpc selftest\n"
        assert (await bench.verb("rfiles.stat", path=f"{a}/note.txt"))["owner"] == "root"
        await bench.verb("rfiles.rename", path=f"{a}/note.txt", name="kept.txt")
        await bench.verb("rfiles.chmod", items=[f"{a}/kept.txt"], mode="0600")
        await bench.verb("rfiles.chown", items=[f"{a}/kept.txt"], owner="root", group="root")
        await bench.job(await bench.verb("rfiles.copy", items=[f"{a}/kept.txt"], dest=b, overwrite=False))
        Path(a, "other.txt").write_text("x\n")
        await bench.job(await bench.verb("rfiles.move", items=[f"{a}/other.txt"], dest=b, overwrite=False))
        listed = await bench.verb("rfiles.list", path=b)
        assert [entry["name"] for entry in listed["entries"]] == ["kept.txt", "other.txt"]
        await bench.job(await bench.verb("rfiles.search", root=str(folder), q="kept", content=False))
        await bench.job(await bench.verb("rfiles.du", path=str(folder)))
        await bench.verb("rfiles.delete", items=[f"{a}/kept.txt"])
        assert not os.path.exists(f"{a}/kept.txt")
    finally:
        shutil.rmtree(folder)


async def root_terminal(bench: Bench) -> None:
    term = (await bench.verb("term.root.new", folder=str(bench.folder), cols=80, rows=24))["id"]
    try:
        await bench.verb("term.root.paste", id=term, text="id -u; echo done-$((20+22))")
        await terminals.tmux(bench.core, "send-keys", "-t", f"={term}:", "Enter")
        for _ in range(100):
            text = (await bench.verb("term.root.history", id=term, lines=100))["text"] + "\n"
            if "done-42\n" in text:
                break
            await asyncio.sleep(0.3)
        assert "\n0\ndone-42\n" in text, "the terminal did not answer as root"
        await bench.verb("term.root.close", id=term, everything=True)
        assert await bench.output("systemctl", "is-active", terminals.unit(term)) != "active", \
            "something of the terminal still runs"
    finally:
        if any(row["id"] == term for row in await terminals.rows(bench.core)):
            await terminals.end(bench.core, term)
        await bench.core.run(["tmux", "-S", bench.config.term_socket, "kill-server"])


async def proc_signal(bench: Bench) -> None:
    child = subprocess.Popen(["/usr/bin/sleep", "600"])
    try:
        await bench.verb("proc.signal_any", pid=child.pid, start=processes.started(child.pid), sig="term")
        assert child.wait(5) == -15
    finally:
        child.kill()
        child.wait()


async def nm_checkpoint(bench: Bench) -> None:
    """Made and rolled back without a change."""
    if bench.config.shared:
        raise NotHere("colleagues use this PC, and a rollback may drop its network for a moment")
    routes = json.loads(await bench.output("ip", "-j", "route", "show", "default") or "[]")
    if not routes:
        raise NotHere("this PC has no way out")
    way = WayBack(bench.core)
    point = await way._checkpoint([routes[0]["dev"]], 30, False)
    await way.command(["busctl", "call", *undo.NM, "CheckpointRollback", "o", point])
    await asyncio.sleep(5)
    assert await bench.output("ip", "-j", "route", "show", "default") != "[]", "the way out is gone"


async def or_not_here(work):
    try:
        return await work
    except VpcError as error:
        if error.code != "not_supported":
            raise
        raise NotHere(str(error)) from None


async def wifi_scan(bench: Bench) -> None:
    if bench.config.shared:
        raise NotHere("colleagues use this PC, and nothing of its network is touched")
    await or_not_here(bench.verb("net.wifi.scan"))


async def read_bmc(bench: Bench) -> None:
    assert await or_not_here(bench.core.areas.reads["bmc"](bench.core.context()))


CASES = {case.__name__: case for case in (undo_timer, undo_restart, selftest_unit, root_files, root_terminal,
                                          proc_signal, nm_checkpoint, wifi_scan, read_bmc)}


def hand_back() -> None:
    """What this wrote into the repository belongs to him, not to root."""
    if (uid := os.environ.get("SUDO_UID")) and book.OUT.exists():
        for path in (book.OUT.parent, book.OUT, *book.OUT.iterdir()):
            os.chown(path, int(uid), int(os.environ["SUDO_GID"]))


async def run(names: list[str]) -> int:
    failed = 0
    with tempfile.TemporaryDirectory(prefix="vpc-selftest-", dir="/var/tmp") as folder:
        bench = Bench(Path(folder))
        for name in names:
            try:
                await CASES[name](bench)
                print(f"{name}: works")
            except NotHere as why:
                print(f"{name}: not here, {why}")
            except Exception as error:          # the next case still runs
                failed += 1
                print(f"{name}: FAILS, {type(error).__name__}: {error}")
    hand_back()
    return 1 if failed else 0


def main(names: list[str]) -> int:
    if not names:
        print(f"root_run.py does nothing without the name of a case: {', '.join(CASES)}")
        return 0
    if unknown := [name for name in names if name not in CASES]:
        print(f"no such case: {', '.join(unknown)}; there are {', '.join(CASES)}")
        return 2
    if os.geteuid() != 0:
        print("root_run.py runs as root: sudo -A /usr/bin/python3 -I -B vpc/tests/real/root_run.py <case>")
        return 2
    return asyncio.run(run(names))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
