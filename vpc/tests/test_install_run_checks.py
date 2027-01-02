"""What a check that fails does to a run (contracts 28.6): what is wrong outside this PC is a note, after a `--golive`
that is put back the agent runs with the files that are there, and a PC without a route is not waited for in vain."""
import sys

import pytest
from installfakes import Bench, answers
from vpc.install import reach

AWAY = ("fails", reach.DOWN.format("pc.example.org"))
CLOSED = ("fails", "The page does not answer.")
LATER = ("fails", "Let's Encrypt has not answered yet.")
NEXT = "2026-12-26.1"


@pytest.fixture
def bench(tmp_path, monkeypatch):
    return Bench(tmp_path, monkeypatch)


def _lines(monkeypatch, page_worked: bool = True, **states) -> None:
    """id -> (state, why) of the lines of verify; the page worked when the run looked before it began."""
    seen = []

    def one(id, build=""):
        seen.append(id)
        works = page_worked and id == "page" and seen.count("page") == 1
        state, why = ("works", "") if works else states.get(id, ("works", ""))
        return {"id": id, "state": state, "why": why}

    monkeypatch.setattr(sys.modules["vpc.install.verify"], "one", one)


def _update(bench, monkeypatch, **states):
    assert bench.run("new").ok
    bench.installed()
    bench.make_release(NEXT, "two")
    _lines(monkeypatch, **states)
    return bench.run("update", {})


def test_a_server_that_is_away_does_not_roll_a_good_update_back(bench, monkeypatch):
    result = _update(bench, monkeypatch, page=CLOSED, front=AWAY)
    assert result.ok, result.error
    assert bench.path("/opt/vpc/bot.py").read_text() == "# two\n"


@pytest.mark.parametrize("front", [("works", ""), ("waits", "no link yet"), ("fails", reach.OTHER)])
def test_a_page_that_does_not_open_for_a_reason_at_this_pc_puts_the_update_back(bench, monkeypatch, front):
    result = _update(bench, monkeypatch, page=CLOSED, front=front, cert=LATER)
    assert (result.ok, result.put_back) == (False, True)
    assert bench.path("/opt/vpc/bot.py").read_text() == "# one\n"


def _golive(bench, monkeypatch, **states):
    assert bench.run("new", answers(staging=True)).ok
    bench.installed(staging=True)
    (bench.fakes / "calls.log").write_text("")
    _lines(monkeypatch, False, **states)
    return bench.run("golive", {})


def test_a_certificate_that_is_still_to_come_is_a_note_after_golive(bench, monkeypatch):
    result = _golive(bench, monkeypatch, page=CLOSED, cert=LATER)
    assert result.ok, result.error
    assert not (bench.root / "var/lib/vpc-setup/journal").exists()     # the run went to its end


def test_a_golive_that_is_put_back_starts_the_agent_again_with_the_files_that_are_there(bench, monkeypatch):
    result = _golive(bench, monkeypatch, page=CLOSED)
    assert (result.ok, result.put_back) == (False, True)
    agent = [line for line in (bench.fakes / "calls.log").read_text().splitlines() if line.endswith("vpc-agent")]
    assert agent[-1] == "systemctl --user restart vpc-agent"        # a `start` of a service that runs does nothing


def test_a_pc_without_a_route_says_that_it_has_no_network_before_it_waits(bench, monkeypatch):
    monkeypatch.setenv("PATH", f"{bench.bin}:/usr/bin:/bin")        # the fake `ip`, which finds no route
    marks = [bench.state / "fail-ip", bench.state / "fail-apt-cache"]
    for mark in marks:
        mark.touch()
    ctx, at_sleeps = bench.ctx(), []
    ctx.online = None                                               # the real look at the default route

    def sleep(seconds):
        at_sleeps.append([row[2] for row in bench.rows])
        for mark in marks:
            mark.unlink(missing_ok=True)
    ctx.sleep = sleep
    assert bench.run("new", ctx=ctx).ok
    assert any(line.startswith("This PC has no network. Waiting until") for line in at_sleeps[0])


def test_what_ubuntu_refuses_is_not_waited_for_on_a_pc_without_a_route(bench, monkeypatch):
    monkeypatch.setenv("PATH", f"{bench.bin}:/usr/bin:/bin")
    (bench.state / "fail-ip").touch()
    (bench.state / "upgrades").touch()                              # apt would have to change other packages
    ctx, slept = bench.ctx(), []
    ctx.online, ctx.sleep = None, slept.append
    ctx.clock = lambda: len(slept) * 100.0                          # a wait that was begun would end
    result = bench.run("new", ctx=ctx)
    assert "Ubuntu would have to change other packages" in result.error and slept == []
    assert not any("no network" in row[2] for row in bench.rows)
