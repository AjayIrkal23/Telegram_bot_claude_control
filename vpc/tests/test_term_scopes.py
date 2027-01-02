"""What holds a terminal together on the real PC: a systemd scope for the server and for each terminal. The scopes of these
tests have names of their own and are ended by them."""
import asyncio
import os
import subprocess
import uuid
from pathlib import Path

import pytest

from vpc.agent.term import terminals
from vpc.agent.term.terminals import Terminals, scope, unit, where
from vpc.tests.data.term_files.terms import desk, do, own_shell, rows, shows  # noqa: F401


def user_scopes(name: str) -> list[str]:
    out = subprocess.run(["systemctl", "--user", "list-units", "--type=scope", "--plain", "--no-legend", name],
                         capture_output=True, text=True).stdout
    return [line.split()[0] for line in out.splitlines()]


def cgroup(pid) -> str:
    return Path(f"/proc/{pid}/cgroup").read_text()


@pytest.fixture
def scoped():
    """Terminals with scopes, as on the real PC, but with a server of the test's own."""
    made: list[str] = []
    name = f"vpct-server-{uuid.uuid4().hex[:6]}"

    def give(terminals: Terminals) -> Terminals:
        terminals.scoped, terminals.server = True, name
        return terminals
    give.name, give.made = name, made
    yield give
    for one in [*made, *user_scopes(f"{name}*")]:
        subprocess.run(["systemctl", "--user", "stop", one], capture_output=True, timeout=60)


async def settled(fits, seconds: float = 8):
    for _ in range(int(seconds / 0.1)):
        if fits():
            return
        await asyncio.sleep(0.1)
    raise AssertionError("it never came true")


def test_each_has_a_scope_and_closing_with_everything_leaves_nothing(tmp_path, scoped):
    async def run():
        async with desk() as w:
            terms = scoped(w.terms)
            for everything in (False, True):
                term = await terms.new(str(tmp_path), None, 80, 24, {})
                scoped.made.append(unit(term))
                await shows(w, term, "$")
                row, = await terms.rows()
                assert unit(term) in cgroup(row["pid"]) and await terms.alone(row)
                server = (await terms.tmux("display-message", "-p", "#{pid}")).strip()
                assert f"{scoped.name}.scope" in cgroup(server)            # not that of the agent, here the test's
                pid_file = tmp_path / f"pid-{everything}"
                line = f"setsid sh -c 'echo $$ > {pid_file}; exec sleep 300' &"
                await do(w, "term.paste", id=term, text=line)
                await terms.tmux("send-keys", "-t", f"={term}:", "Enter")
                await settled(lambda: pid_file.exists() and pid_file.read_text().strip())
                assert not await terms.alone(row)
                left = pid_file.read_text().strip()
                await do(w, "term.close", id=term, everything=everything)
                assert await rows(w) == []
                if everything:
                    await settled(lambda: not user_scopes(unit(term)))
                    assert not os.path.exists(f"/proc/{left}")
                else:
                    await asyncio.sleep(0.5)
                    assert os.path.exists(f"/proc/{left}")                  # it was not asked to end
    asyncio.run(run())


def test_a_scope_is_empty_before_systemd_is_asked_to_stop_it(tmp_path, scoped, monkeypatch):
    """Where the file watches of the PC are used up, systemd never hears that a scope has emptied and waits out its whole time.
    What does not listen to TERM is ended too."""
    full, run_it = [], terminals.run

    async def watched(argv, **more):
        if argv[2:3] == ["stop"]:
            _, group, _ = await run_it(["systemctl", "--user", "show", argv[3], "-p", "ControlGroup", "--value"], env=more["env"])
            events = Path(f"/sys/fs/cgroup{group.strip()}/cgroup.events")
            full.append(bool(group.strip()) and events.exists() and "populated 1" in events.read_text())
        return await run_it(argv, **more)
    monkeypatch.setattr(terminals, "run", watched)
    monkeypatch.setattr(terminals, "STOP", 1)

    async def run():
        async with desk() as w:
            terms = scoped(w.terms)
            for word in ("", "trap \"\" TERM; "):
                term = await terms.new(str(tmp_path), None, 80, 24, {})
                scoped.made.append(unit(term))
                await shows(w, term, "$")
                pid_file = tmp_path / f"pid-{len(full)}"
                await do(w, "term.paste", id=term, text=f"setsid sh -c '{word}echo $$ > {pid_file}; exec sleep 300' &")
                await terms.tmux("send-keys", "-t", f"={term}:", "Enter")
                await settled(lambda: pid_file.exists() and pid_file.read_text().strip())
                await do(w, "term.close", id=term, everything=True)
                assert not os.path.exists(f"/proc/{pid_file.read_text().strip()}")
    asyncio.run(run())
    assert full == [False, False]


def test_a_scope_of_that_name_that_something_still_holds(tmp_path, scoped):
    async def run():
        async with desk() as w:
            terms = scoped(w.terms)
            held = subprocess.Popen([*scope(scoped.name, 0), "sleep", "300"])
            try:
                await settled(lambda: user_scopes(f"{scoped.name}.scope"))
                term = await terms.new(str(tmp_path), None, 80, 24, {})
                scoped.made.append(unit(term))
                assert len(await terms.rows()) == 1
            finally:
                held.kill()
                held.wait()
    asyncio.run(run())


def test_the_line_of_a_scope():
    line = ["/usr/bin/systemd-run", "--user", "--scope", "--collect", "--quiet", "--unit=vpcterm-t1.scope"]
    assert scope("vpcterm-t1.scope", 249) == [*line, "--"]                  # girni: scopes do not know OOMPolicy there
    assert scope("vpcterm-t1.scope", 259, "-p", "x=1") == [*line, "-p", "x=1", "-p", "OOMPolicy=continue", "--"]


def test_the_folder_as_an_argument_of_tmux():
    """Only its end matters: `env` goes there, and tmux, which reads # in its own ways, never gets it as a folder."""
    assert where("/") == "/" and where("/a/") == "/a/" and where("/a #(x);") == "/a #(x);/"


def test_only_the_real_state_folder_means_the_real_server(tmp_path):
    real = Terminals(os.path.expanduser("~/.local/state/vpc"))
    assert real.tmux.argv[:4] == ["/usr/bin/tmux", "-u", "-L", "vpc-term"] and real.scoped
    other = Terminals(str(tmp_path))
    assert other.tmux.argv[:4] == ["/usr/bin/tmux", "-u", "-S", f"{tmp_path}/term.sock"] and not other.scoped
