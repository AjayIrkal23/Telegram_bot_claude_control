"""The socket of a run takes a PIN or a web password only from the window that started it: 32 random bytes that
`remote.launch` puts into the line for the root part (contracts 8, 28.2). Any program of his user may ask it."""
import importlib
import json
import os
import subprocess
import threading
from types import SimpleNamespace

import pytest
from installfakes import PIN, Bench, answers
from vpc.install import remote, rootpart, serve
from vpc.install.do import LATER

SHUTDOWN = importlib.import_module("vpc.install.run").SHUTDOWN
TICKET = "5c" * 32


def _running(ticket: str = TICKET) -> serve.Running:
    log = SimpleNamespace(hide=lambda _: None, scrub=str)
    return serve.Running("resume", SimpleNamespace(log=log), {}, {}, [], ticket=ticket)


def _give(running, **more) -> bool:
    asked = {"op": "secret", "id": "pin", "value": "864209"} | more
    return serve.answer(running, json.dumps(asked).encode())["ok"]


@pytest.mark.parametrize("more", [{}, {"ticket": ""}, {"ticket": "5c" * 31}, {"ticket": None}])
def test_a_secret_without_the_ticket_of_the_run_is_not_taken(more):
    running = _running()
    assert not _give(running, **more) and running.given == {}


def test_only_the_two_secrets_are_taken_from_the_window():
    running = _running()
    assert not _give(running, ticket=TICKET, id="token", value="x")
    assert serve.answer(running, b'{"op": "state", "more": 1}')["code"] == "unknown"
    assert serve.answer(running, json.dumps({"op": "secret", "id": "pin", "value": "482913", "ticket": TICKET})
                        .encode()) == {"ok": True, "data": True}


def test_a_run_that_has_no_ticket_takes_no_secret():
    assert not _give(_running(""), ticket="")


def test_the_window_that_started_the_run_hands_over_the_secret():
    running = _running()
    assert _give(running, ticket=TICKET) and running.given == {"pin": "864209"}


def test_the_ticket_goes_to_the_root_part_on_stdin_and_stays_in_the_window(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    monkeypatch.setenv("PATH", f"{bench.bin}:{os.environ['PATH']}")
    monkeypatch.setenv("SUDO_ASKPASS", "/nowhere")
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    windows = [remote.launch("new", "u", answers(), None, False, False, run=subprocess, sock=str(tmp_path / "s"))
               for _ in range(2)]
    told = json.loads((bench.fakes / "asked.json").read_text())
    assert len(bytes.fromhex(told["ticket"])) == 32 and windows[1].ticket == told["ticket"] != windows[0].ticket
    assert told["ticket"] not in (bench.fakes / "calls.log").read_text()
    assert rootpart.parse(json.dumps(told))["ticket"] == told["ticket"] and told["answers"]["pin"] == PIN


def test_the_refusal_says_how_to_end_the_run_without_putting_back(tmp_path, monkeypatch):
    said = serve.answer(_running(), b'{"op": "secret", "id": "pin", "value": "864209"}')["msg"]
    assert f"sudo systemctl stop {remote.UNIT}" in said and "Go on" in said
    # and that is what stopping the unit does while the run waits for the PIN: nothing is put back
    bench = Bench(tmp_path, monkeypatch)
    ctx = bench.ctx()
    ctx.halt = threading.Event()
    running = serve.Running("new", ctx, {}, {}, [])
    ctx.secret = lambda name: ctx.halt.set() or running.wait_secret(name)
    assert bench.run("new", answers(pin=LATER + "pin"), ctx=ctx).error == SHUTDOWN
    assert ctx.journal.open()["kind"] == "new" and ctx.journal.read()["direction"] == "on"
    assert bench.path("/opt/vpc/release.json").is_file()


def test_the_window_sends_its_ticket_with_a_secret(monkeypatch):
    asked = []
    monkeypatch.setattr(remote.Remote, "_ask", lambda self, op, **more: asked.append((op, more)))
    remote.Remote("/nowhere", ticket=TICKET).secret("pin", "864209")
    assert asked == [("secret", {"id": "pin", "value": "864209", "ticket": TICKET})]
