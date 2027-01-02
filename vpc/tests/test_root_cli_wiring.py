"""The command `vpc` at the PC: what `status` says of the way to it, and `bot` for a new token (contracts 27.7,
install.md 2)."""
import fcntl
import functools
import json
import os
import pwd
import subprocess

import pytest

from vpc.install import probes
from vpc.root import cli, clilinks

STATUS = {"on": True, "pin_set": True, "devices": 1, "browser_door": True, "web": "set"}
ACCOUNT = "https://acme-v02.api.letsencrypt.org/acme/acct/12345"


def put(path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value))


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """A set up PC whose DNS names no certificate authority yet."""
    me = pwd.getpwuid(os.getuid())
    home = tmp_path / me.pw_dir.lstrip("/")
    put(tmp_path / "etc/vpc/setup.json", {"user": me.pw_name, "form": "app"})
    put(home / ".config/vpc/agent.json", {"host": "pc-x.docketrun.in", "front": {"addr": "pc.docketrun.in:443"}})
    put(home / ".local/state/vpc/certs/acme_account+url", ACCOUNT)
    monkeypatch.setattr(probes, "Probes", functools.partial(probes.Probes, tmp_path))
    monkeypatch.setattr(probes.socket, "gethostbyname", lambda _: "203.0.113.5")
    monkeypatch.setattr(cli, "admin", lambda cmd, **_: STATUS)
    monkeypatch.setattr(cli, "links", lambda: "6")
    # not the runs of the PC that runs the tests: a broken one there would take the DNS lines away
    monkeypatch.setattr(clilinks, "SETUP_STATE", tmp_path / "var/lib/vpc-setup")
    return tmp_path


def test_status_gives_the_two_lines_for_the_dns(pc, capsys):
    assert cli.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "  pc-x  A  203.0.113.5\n" in out
    assert f'  pc-x  CAA  0 issue "letsencrypt.org; validationmethods=tls-alpn-01; accounturi={ACCOUNT}"\n' in out


def test_status_gives_no_caa_line_under_staging(pc, capsys):
    """The account is that of the test directory: an entry for it would block the real certificate."""
    put(pc / "etc/vpc/setup.json", {"user": pwd.getpwuid(os.getuid()).pw_name, "form": "app", "staging": True})
    assert cli.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "CAA" not in out and "DNS" not in out


def test_status_says_nothing_of_the_dns_once_the_entry_stands(pc, capsys):
    put(pc / "etc/vpc/page.json", {"caa": True})
    assert cli.main(["status"]) == 0
    assert "CAA" not in capsys.readouterr().out


BROKEN = {"kind": "golive", "state": "running", "step": 9, "of": 12, "say": "Setting up the bot", "direction": "on"}


@pytest.fixture
def setup_cut(pc, monkeypatch):
    """A setup of which the journal is still there (contracts 28); `unit` is what systemctl says of vpc-setup."""
    folder, unit = pc / "var/lib/vpc-setup", ["inactive"]
    put(folder / "journal", "")
    put(folder / "state.json", BROKEN)
    monkeypatch.setattr(clilinks, "SETUP_LOCK", pc / "run/vpc-setup.lock")
    monkeypatch.setattr(clilinks.subprocess, "run", lambda argv, **_: subprocess.CompletedProcess(argv, 0, unit[0]))

    def change(active: str = "inactive", **state) -> None:
        unit[0] = active
        put(folder / "state.json", BROKEN | state)

    change.folder = folder
    return change


def status(capsys) -> str:
    assert cli.main(["status"]) == 0
    return capsys.readouterr().out


def test_status_names_a_setup_that_was_broken_off(setup_cut, capsys):
    out = status(capsys)
    assert out.startswith("The setup was broken off at step 9 of 12, 'Setting up the bot'.\n"
                          '  Run sudo vpc setup, then "Go on" or "Put everything back"\n')
    assert "CAA" not in out                 # the account may still be that of the test directory


@pytest.mark.parametrize("state, begins, press", [
    ({"kind": "remove", "state": "removing"}, "The removal was broken off", '"Finish removing"'),
    ({"state": "broken", "direction": "back"}, "The setup was broken off", '"Finish putting back"'),
])
def test_status_names_the_button_that_ends_it(setup_cut, capsys, state, begins, press):
    setup_cut(**state)
    out = status(capsys)
    assert out.startswith(begins) and f"sudo vpc setup, then {press}\n" in out


def test_status_says_it_also_when_vpc_root_does_not_answer(setup_cut, capsys, monkeypatch):
    def silent(*_, **__):
        raise cli.Refused("vpc-root does not answer.")

    monkeypatch.setattr(cli, "admin", silent)
    assert cli.main(["status"]) == 1
    assert "was broken off" in capsys.readouterr().out


def test_a_run_that_goes_on_is_not_broken_off(setup_cut, capsys):
    setup_cut("active")
    assert "broken off" not in status(capsys)
    setup_cut("active", state="broken")     # the unit stays up for its window after a run that stopped
    assert "broken off" in status(capsys)


def test_without_the_journal_nothing_was_broken_off(setup_cut, capsys):
    (setup_cut.folder / "journal").unlink()
    assert "broken off" not in status(capsys)


def test_root_asks_the_lock_of_the_run(setup_cut, capsys, monkeypatch, pc):
    """A removal by `apt remove` runs without a unit; the lock tells that too, and only root can try it."""
    monkeypatch.setattr(clilinks.os, "geteuid", lambda: 0)
    monkeypatch.setattr(clilinks, "agent_user", os.getuid)
    lock = pc / "run/vpc-setup.lock"
    put(lock, "")
    with open(lock) as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        assert "broken off" not in status(capsys)
    assert "broken off" in status(capsys)


@pytest.mark.parametrize("answer, said", [
    ({"links": 6}, "6"),
    ({"links": 0, "why": "blocked"}, "0. This PC is blocked at your server."),
    ({"links": 0, "why": "full"}, "0. Your server has 50 PCs. Take one off first."),
])
def test_links_say_why_the_server_refuses(monkeypatch, answer, said):
    monkeypatch.setattr(clilinks, "ask", lambda *_: {"ok": answer})
    assert clilinks.links() == said


@pytest.mark.parametrize("argv, take", [(["bot"], False), (["bot", "--take"], True)])
def test_bot_takes_a_token_that_is_not_shown(monkeypatch, capsys, tmp_path, argv, take):
    token, asked = "123456:" + "A" * 35, []
    monkeypatch.setattr(cli, "SETUP_FILE", tmp_path / "setup.json")     # none: a PC with the app
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: f" {token} ")
    monkeypatch.setattr(cli, "admin", lambda cmd, **more: asked.append((cmd, more)) or {"username": "helper_bot"})
    assert cli.main(argv) == 0
    assert asked == [("bot", {"token": token, "take": take, "timeout": 120})]
    out = capsys.readouterr().out
    assert "@helper_bot" in out and token not in out


def test_bot_on_a_pc_with_the_bot_alone_names_the_setup(monkeypatch, capsys, tmp_path):
    put(tmp_path / "setup.json", {"form": "bot"})
    monkeypatch.setattr(cli, "SETUP_FILE", tmp_path / "setup.json")
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: pytest.fail("a token was asked for"))
    assert cli.main(["bot"]) == 1
    assert "sudo vpc setup --change bot" in capsys.readouterr().err
