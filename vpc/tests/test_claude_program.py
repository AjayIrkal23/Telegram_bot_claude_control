"""How the bot's own program is run for the app (contracts 21): with what, with which environment, and what of its errors
reaches the page."""
# ruff: noqa: F811 - `home` is a fixture: pytest finds it by the name of the argument
import asyncio
import errno
import json
import os
import sys
import types
from pathlib import Path

import pytest

from vpc.agent.areas import claude as area
from vpc.agent.claude import bot
from vpc.agent.context import VpcError
from vpc.agent.term.terminals import scope
from vpc.tests.data.claude.world import CMD, desk, home  # noqa: F401

SCOPED = ["/usr/bin/systemd-run", "--user", "--scope", "--collect", "--quiet"]
CONFIG = {"projects_roots": ["/home/x/one", "/home/x/two"], "bot": {"env": "/home/x/.env", "claude_cmd": CMD, "github_scopes": "workflow"}}


def ctx(**config):
    return types.SimpleNamespace(pc="mercy", config=CONFIG | config)


def call(op="running", seconds=20, config=None, **args):
    return asyncio.run(bot.call(ctx(**(config or {})), op, seconds, **args))


@pytest.fixture
def program(monkeypatch):
    """What is started, and the answer that it gives."""
    seen = types.SimpleNamespace(answer=(0, '{"ok": []}\n', ""))

    async def run(argv, stdin=None, timeout=20, env=None):
        if argv[0] == "systemctl":
            return 0, "systemd 259 (259.9)\n", ""
        seen.argv, seen.stdin, seen.timeout, seen.env = argv, stdin, timeout, env
        if isinstance(seen.answer, Exception):
            raise seen.answer
        return seen.answer
    monkeypatch.setattr(bot, "run", run)
    monkeypatch.setattr("vpc.agent.term.terminals.run", run)
    return seen


def test_only_what_may_start_tmux_gets_a_scope(program):
    own = [sys.executable, "-E", "-s", "-B", str(Path(__file__).resolve().parents[2] / "agent.py")]
    for op in ("projects", "find", "chats", "running", "session", "stop", "stop_older", "clear", "whoami", "login_code", "github", "github_result"):
        call(op)
        assert program.argv == own, op
    for op in ("open_chat", "login", "github_login"):
        call(op)
        assert program.argv[:5] == SCOPED and program.argv[program.argv.index("--") + 1:] == own, op
        assert "OOMPolicy=continue" in program.argv
    assert "OOMPolicy=continue" not in scope("x", 249)              # girni's systemd does not know it for scopes


def test_nothing_but_what_the_contract_names_is_handed_on(program, monkeypatch):
    for name in ("TELEGRAM_BOT_TOKEN", "CLAUDE_CONFIG_DIR", "PYTHONPATH", "NOTIFY_SOCKET"):
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv("CLAUDE_RC_SOCKET", "vpct-x")
    monkeypatch.delenv("VPC_TEST", raising=False)
    call()
    given = {"HOME", "USER", "LOGNAME", "SHELL", "LANG", "PATH", "XDG_RUNTIME_DIR"}
    assert set(program.env) <= given | {"PROJECTS_ROOT", "CLAUDE_CMD", "GITHUB_SCOPES"}
    assert program.env["PROJECTS_ROOT"] == "/home/x/one:/home/x/two" and program.env["CLAUDE_CMD"] == CMD
    assert program.env["GITHUB_SCOPES"] == "workflow" and program.env["HOME"] == os.environ["HOME"]
    monkeypatch.setenv("VPC_TEST", "1")                             # the socket of a test, and only there
    call()
    assert program.env["CLAUDE_RC_SOCKET"] == "vpct-x"
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)            # systemd-run finds nothing without it
    call(config={"bot": {"env": "x"}})
    assert program.env["XDG_RUNTIME_DIR"] == f"/run/user/{os.getuid()}" and "CLAUDE_CMD" not in program.env


def test_the_request_goes_in_by_stdin_only(program):
    call("login_code", 50, code="the-secret-code")
    assert json.loads(program.stdin) == {"op": "login_code", "args": {"code": "the-secret-code"}} and program.timeout == 50
    assert "the-secret-code" not in " ".join(program.argv) + json.dumps(program.env)


@pytest.mark.parametrize("answer, code, says", [
    ((0, 'a line of a library\n{"ok": 1}\n', ""), None, 1),
    ((0, '{"error": "no such\\nthing   here"}\n', ""), "failed", "no such thing here"),
    ((0, json.dumps({"error": "x" * 5000}), ""), "failed", "x" * 300),
    ((0, '{"error": ""}', ""), "failed", "It did not work, and nothing says why."),
    ((1, "", "Traceback\n  File x\nModuleNotFoundError: No module named 'chatfiles'\n"), "failed", "ModuleNotFoundError: No module named 'chatfiles'"),
    ((1, "", ""), "failed", "It did not work, and nothing says why."),
    ((0, "[1]\n", ""), "failed", "It did not work, and nothing says why."),
    (VpcError("timeout", "systemd-run did not answer within 20 s."), "timeout", "Claude on mercy did not answer within 20 s."),
])
def test_an_error_arrives_as_one_sentence(program, answer, code, says):
    program.answer = answer
    if code is None:
        assert call() == says
        return
    with pytest.raises(VpcError) as caught:
        call()
    assert (caught.value.code, caught.value.msg) == (code, says)


def test_folders_that_cannot_be_read_name_the_folder_and_keep_the_system_words_in_the_log(program, caplog):
    program.answer = (0, json.dumps({"error": "x", "folder": "/mnt/nas/code", "log": "[Errno 5] Input/output error"}), "")
    with pytest.raises(VpcError) as caught:
        call("projects")
    assert (caught.value.msg, caught.value.extra) == ("mercy could not read the folders of your projects.", {"folder": "/mnt/nas/code"})
    assert "[Errno 5]" in caplog.text


def test_a_look_for_claude_that_fails_is_made_again(home, monkeypatch):
    """No room for one more process, too many open files: one bad moment must not take Claude away until the agent starts anew."""
    real, failures = area.run, [OSError(errno.EAGAIN, "Resource temporarily unavailable")]

    async def run(*args, **kwargs):
        if failures:
            raise failures.pop()
        return await real(*args, **kwargs)
    monkeypatch.setattr(area, "run", run)

    async def look():
        async with desk(home) as w:                                 # the agent has looked once when it started
            assert not failures and w.b.ready["caps"]["claude"] is True
    asyncio.run(look())


def test_the_real_program_answers(home):
    """The bot's own agent.py, as the app starts it, in an empty home folder."""
    config = {"projects_roots": [str(home.code)]}
    assert "GO_UDP" in call("projects", config=config)["names"]
    assert call("projects", config={"projects_roots": ["/no/such/folder"]})["names"] == []   # a root that is gone has none
    with pytest.raises(VpcError) as caught:
        call("tail", config=config)                                 # without the session: the program's own words come back
    assert "session" in caught.value.msg and "\n" not in caught.value.msg
    with pytest.raises(VpcError):
        call("rm -rf")
