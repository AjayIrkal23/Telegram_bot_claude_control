"""Where one part of the setup hands something to another: the nonce to the new bot, the package names to the removal
page, the code for the phone, and a socket that is another user's."""
import itertools
import json
import os
import socket
import tempfile
import threading
from pathlib import Path

import pytest

from installfakes import HOME, Bench, answers
from vpc.install import aptcalls, calls, remote, serve, state
from vpc.install import run as runner
from vpc.install.ctx import Failed
from vpc.install.do import Do
from vpc.install.steps.want import OWN_FOLDERS

NOTE = "setup_nonce"


@pytest.fixture
def bench(tmp_path, monkeypatch):
    return Bench(tmp_path, monkeypatch)


def test_the_new_bot_knows_the_nonce_before_it_starts(bench):
    todo = bench.plan("new", answers(setup_nonce="abc123"))
    calls = [(do.call, do.args.get("key"), do.args.get("value"), do.args.get("name"), do.args.get("do"))
             for do in todo]
    note = calls.index(("note", NOTE, "abc123", None, None))
    started = next(at for at, one in enumerate(calls) if one[3:] == ("claude-rc-bot", "restart"))
    assert note < started


def test_without_a_nonce_nothing_is_noted(bench):
    assert not any(do.call == "note" for do in bench.plan("new"))


def test_the_removal_page_can_list_the_packages_that_came_with_the_setup(bench):
    (bench.state / "pkg/curl").touch()
    assert bench.run("new").ok
    listed = state.read_state(bench.root)["packages"]
    assert "tmux" in listed and "curl" not in listed                 # curl was there before
    ctx = bench.ctx()
    aptcalls.apt_gone(ctx, {"names": ["tmux"]})
    assert "tmux" not in state.read_state(bench.root)["packages"]


@pytest.mark.parametrize("missing, his, stays", [
    (list(OWN_FOLDERS), False, False),      # the setup made them: they go
    (list(OWN_FOLDERS), True, True),        # he has put a unit of his own beside ours
    ([], False, True),                      # they were there before the setup, empty or not
])
def test_a_removal_takes_again_only_the_empty_folders_that_the_setup_made(bench, missing, his, stays):
    """Seen in the test machine: ~/.config/systemd/user stayed on a PC that had none before the setup."""
    assert bench.run("new").ok
    if his:
        bench.put("/home/u/.config/systemd/user/his.service", "[Unit]\n")
    bench.installed(folders_missing=missing)
    assert bench.run("remove", {}).ok
    assert bench.path("/home/u/.config/systemd").exists() is stays
    assert bench.path("/home/u/.config/claude-rc-bot").exists() is (not missing)
    assert bench.path("/home/u/.local/share/gnome-shell/extensions").exists() is (not missing)     # Wayland's
    assert bench.path("/home/u/.config/systemd/user/his.service").exists() is his


def test_the_steps_about_the_folders_that_a_setup_made_are_ones_that_calls_allows(bench):
    """`prepare` refuses the whole run for one step outside the folders of this setup, a way back included."""
    bench.facts["folders_missing"] = list(OWN_FOLDERS)
    new = bench.plan("new")
    bench.installed(folders_missing=list(OWN_FOLDERS))
    for do in new + bench.plan("remove", {}):
        calls.check(do, HOME)


class _Ctx:
    uid = os.getuid()

    class log:                                                        # noqa: N801 - only `scrub` is asked for
        @staticmethod
        def scrub(text):
            return text


def _running(monkeypatch, devices: list, ended: bool = True, ago: float = 0):
    """A run with a root service that has these devices; `ended` `ago` seconds ago."""
    asked = []

    def admin(ctx, args):
        asked.append(args["cmd"])
        return {"rows": devices} if args["cmd"] == "devices" else {"code": "A" * 26, "expires": 1}

    monkeypatch.setattr("vpc.install.calls_vpc.admin", admin)
    now = [1000.0]
    run = serve.Running("new", _Ctx(), {}, {}, [], clock=lambda: now[0])
    if ended:
        run.end_run(True, "")
    now[0] += ago
    return run, asked


def test_a_code_for_the_phone_until_one_is_connected(monkeypatch):
    run, asked = _running(monkeypatch, [])
    assert run.pair()["code"] and asked == ["devices", "pair"]


def test_no_code_once_a_phone_is_connected(monkeypatch):
    run, asked = _running(monkeypatch, [{"id": "d1", "label": "Ajay"}])
    with pytest.raises(ValueError, match="sudo vpc pair"):
        run.pair()
    assert "pair" not in asked


def test_no_code_long_after_the_run_has_ended(monkeypatch):
    run, asked = _running(monkeypatch, [], ago=serve.IDLE + 1)
    with pytest.raises(ValueError, match="sudo vpc pair"):
        run.pair()
    assert asked == []


def test_a_refusal_of_apt_itself_is_not_waited_out_as_a_missing_network(bench):
    """Ubuntu wanting to upgrade has nothing to do with the network, also on a PC that has none."""
    for mark in ("offline", "upgrades"):
        (bench.state / mark).touch()
    said, ctx = [], bench.ctx()
    ctx.clock = itertools.count(0, 100).__next__                      # the ten minutes pass at once
    do = Do("Installing packages", root=True, call="apt", args={"names": ["ffmpeg"]})
    with pytest.raises(Failed, match="would have to change other packages"):
        runner._with_network(ctx, do, said.append, threading.Event())
    assert said == []


def test_a_socket_of_another_user_is_a_sentence_and_no_traceback():
    with tempfile.TemporaryDirectory(prefix="vs") as folder:
        path = Path(folder) / "sock"
        with socket.socket(socket.AF_UNIX) as sock:
            sock.bind(str(path))
            sock.listen(1)
            os.chmod(path, 0)                                         # what 0660 of another group does to him
            if os.access(path, os.W_OK):
                pytest.skip("root may open every socket")
            with pytest.raises(remote.Refused, match="Another setup"):
                remote.Remote(str(path), patience=0).state()
            with pytest.raises(remote.Refused, match="Another setup"):
                remote.launch("new", "u", {}, None, False, False, sock=str(path))
