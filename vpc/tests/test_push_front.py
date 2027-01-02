"""A script and a subshell are commands too, although tmux names bash for them (vpc/agent/push/front.py). A real bash in
a real tmux of the test's own."""

import asyncio
import subprocess
import time

import pytest

from vpc.agent.push import front
from vpc.tests.data.push.watched import watched

LONG_NAME = "build-and-deploy.sh"  # more than the system keeps of a name


class Shell:
    def __init__(self, tmux, folder):
        (self.argv, env), self.folder = tmux, folder
        # without a history: bash would write it while the fixture takes its folder away, and the folder would stay
        self.env = {**env, "HISTFILE": ""}
        for name in ("build.sh", LONG_NAME):
            (folder / name).write_text("#!/bin/bash\nsleep 300\ntrue\n")
            (folder / name).chmod(0o755)
        self.tmux("new-session", "-d", "-s", "t", "-c", str(folder), "/bin/bash", "--norc", "--noprofile", "-i")
        self.pid = self.tmux("display-message", "-p", "-t", "t:", "#{pane_pid}")
        self.until(lambda: front._stat(self.pid)[5] == front._stat(self.pid)[2])

    def tmux(self, *args) -> str:
        done = subprocess.run([*self.argv, *args], env=self.env, capture_output=True, text=True, check=True, timeout=10)
        return done.stdout.strip()

    def type(self, *keys):
        self.tmux("send-keys", "-t", "t:", *keys)

    def elsewhere(self) -> bool:
        """Another group than the shell's own has the terminal."""
        stat = front._stat(self.pid)
        return stat[5] != stat[2]

    def runs(self) -> str:
        return front.in_front(self.pid, "bash")

    def until(self, passed):
        for _ in range(250):
            if passed():
                return
            time.sleep(0.02)
        raise AssertionError(f"it did not happen in time; in front: {self.runs()!r}")


@pytest.fixture
def shell(tmux, tmp_path):
    return Shell(tmux, tmp_path)


def test_scripts_and_subshells_are_commands_and_a_shell_at_its_prompt_is_none(shell):
    assert shell.runs() == ""
    for line, name in (
        ("./build.sh", "build.sh"),
        ("bash build.sh", "bash"),
        ("(sleep 300; true)", "bash"),
        (f"./{LONG_NAME}", LONG_NAME),
        ("sleep 300", "sleep"),
    ):
        shell.type(line, "Enter")
        shell.until(lambda: shell.runs() == name)
        time.sleep(0.3)
        assert shell.runs() == name, line  # also once the programs have started, not only while the shell forks them
        shell.type("C-c")
        shell.until(lambda: not shell.elsewhere())
    shell.type("bash --norc", "Enter")  # a shell inside the shell, waiting
    shell.until(lambda: shell.elsewhere() and shell.runs() == "")
    shell.type("./build.sh", "Enter")
    shell.until(lambda: shell.runs() == "build.sh")


def test_a_pipeline_whose_first_program_has_ended_goes_by_what_tmux_names(shell):
    shell.type("true | sleep 300", "Enter")
    shell.until(lambda: shell.elsewhere() and not front._stat(front._stat(shell.pid)[5]))  # `true` is gone
    assert shell.runs() == "bash"


def test_the_watcher_tells_of_a_script_that_has_ended(shell, monkeypatch):
    # a test starts no scope, so the shell of the test stands for the scope of the terminal t1
    monkeypatch.setattr(front, "_members", lambda term: [shell.pid] if term == "t1" else [])

    @watched
    async def scenario(w):
        w.terms = [{"id": "t1", "title": "web", "command": "bash", "dead": False, "viewers": 0}]
        shell.type("./build.sh", "Enter")
        await asyncio.to_thread(shell.until, lambda: shell.runs() == "build.sh")
        await w.step(10)
        await w.step(61)
        assert w.told() == []  # it still runs
        shell.type("C-c")
        await asyncio.to_thread(shell.until, lambda: not shell.elsewhere())
        await w.step(10, 3)
        assert w.told() == [("job", "build.sh in web has ended.", "terminal", "term:t1", False)]

    scenario()


@pytest.mark.parametrize("place", [0, 1])  # a terminal of root, one of the user
def test_the_shell_is_found_in_the_scope_of_its_terminal(shell, monkeypatch, tmp_path, place):
    shell.type("./build.sh", "Enter")
    shell.until(lambda: shell.runs() == "build.sh")
    lists = [tmp_path / "system.slice", tmp_path / "app.slice"]
    (lists[place] / "vpcterm-t1a2b3c4d.scope").mkdir(parents=True)
    # everything that runs in it: the shell, the script, and what the script started
    script = front._stat(shell.pid)[5]
    (lists[place] / "vpcterm-t1a2b3c4d.scope" / "cgroup.procs").write_text(f"{script}\n999999999\n{shell.pid}\n")
    monkeypatch.setattr(front, "SLICES", tuple(map(str, lists)))
    named = {"t1a2b3c4d": "sleep", "t00000000": "npm"}
    assert front.holders(named) == {"t1a2b3c4d": "build.sh"}
