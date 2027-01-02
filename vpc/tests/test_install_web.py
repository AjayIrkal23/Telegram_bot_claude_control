"""The requests of the page through web.py into Setup, and what another program or browser gets from the server."""
import http.client
import json
import os
import stat

import pytest
from test_install_bench import PASSWORD, PIN, tap_start, world  # noqa: F401 - `world` is a fixture
from test_install_browser import Page
from test_install_setup import installed
from test_install_world import HOME, TOKEN, fake, write  # noqa: F401

from vpc.install import probes, session, web


class Bench:
    def __init__(self, world, tmp_path):
        self.setup = world.setup()
        (tmp_path / "home").mkdir(exist_ok=True)
        self.now = [1000.0]
        self.app = session.App(self.setup, tmp_path / "home", self.setup.release.build, clock=lambda: self.now[0],
                               seat=":0")
        self.server = web.server(self.app)
        self.url = self.app.new_key()
        self.page = Page(self.app, self.url)

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def bench(world, tmp_path):  # noqa: F811
    found = Bench(world, tmp_path)
    found.world = world
    yield found
    found.close()


def answered(bench, page) -> None:
    for id, value in [("name", "studio"), ("shared", {"who": "no"}), ("server", bench.world.line()),
                      ("bot", {"token": TOKEN})]:
        assert page.post("check", id=id, value=value)["ok"], id
    assert tap_start(bench.world, bench.setup)          # what the phone does between two looks
    found = page.post("start")
    assert found["state"] == "found"
    for id, value in [("owner", found["owner"]["id"]), ("folders", ["~/Documents"]), ("pin", PIN),
                      ("login", {"how": "new", "user": "ajay", "password": PASSWORD})]:
        assert page.post("check", id=id, value=value)["ok"], id


def test_a_new_setup_through_the_page(bench, monkeypatch):
    monkeypatch.setattr(probes.Probes, "dns_left", lambda self: [{"text": "At your DNS"}])
    page = bench.page
    opened = page.open()
    assert opened["state"] == {"at": "questions", "kind": "new"} and opened["questions"][0]["id"] == "invite"
    assert page.get("state") == opened["state"]
    answered(bench, page)
    summary = page.post("plan", answers={"name": "studio", "pin": {"set": True}})
    assert summary["groups"][4]["rows"] == ["PIN: set", "Web login: set"] and summary["steps"]
    assert page.post("run") == {}
    assert bench.world.launched[0].answers["pin"] == PIN
    bench.world.part.at, bench.world.part.ended = "done", "ok"
    assert page.get("progress?after=0")["ended"] == "ok"
    found = page.get("tests")
    assert found["rows"][0]["state"] == "works" and {"text": "At your DNS"} in found["left"]
    assert page.post("retest", id="bot")["id"] == "bot"
    pair = page.post("pair")
    assert pair["code"] and len(pair["qr"]) == len(pair["qr"][0])
    assert page.get("log") == "the log"
    assert page.post("end") == {} and bench.app.done.is_set() and bench.app.outcome() == 0


def test_a_change_an_update_and_a_removal_through_the_page(bench):
    installed(bench.world)
    bench.close()
    again = Bench(bench.world, bench.world.root.parent)
    try:
        page = again.page
        assert page.open()["state"]["at"] == "menu"
        asked = page.post("choose", what="change:name")["questions"]
        assert [one["id"] for one in asked] == ["name"]
        assert page.post("check", id="name", value="lab")["ok"]
        assert page.post("plan", answers={"name": "lab"})["steps"] and page.post("run") == {}
        bench.world.part.at = "done"
        for what, purge in (("update", False), ("remove", False), ("remove", True)):
            opened = page.post("choose", what=what, purge=purge)
            assert opened["questions"] == [] and page.post("plan", answers={})["steps"], what
            if purge:                                               # a tick of a package that he took away
                assert page.post("plan", answers={"packages": []})["steps"]
            assert page.post("run") == {}
            bench.world.part.at = "done"
        assert [(one.kind, one.purge) for one in bench.world.launched] == [
            ("change:name", False), ("update", False), ("remove", False), ("remove", True)]
        assert bench.world.launched[-1].answers["packages"] == []
    finally:
        again.close()


def test_the_key_opens_once(bench):
    first, second = bench.page, Page(bench.app, bench.url)
    assert "facts" in first.open()
    assert second.open() == {"ok": False, "code": "taken", "msg": web.TAKEN}
    assert "facts" in first.open()                                      # a page that was loaded again
    third = Page(bench.app, bench.url)
    third.cookie = "setup_1=guess"
    assert third.raw("GET", "/api/state")[0] == 403


@pytest.mark.parametrize("how", [
    {"Host": "127.0.0.1:1"}, {"Host": "evil.example.org"}, {"X-Setup": "0"}, {"Origin": "http://evil.example.org"},
    {"Cookie": ""}])
def test_every_request_is_checked(bench, how):
    bench.page.open()
    status, _, data = bench.page.raw("POST", "/api/run", {}, how)
    assert status == 403 and bench.world.launched == []


def test_another_user_of_this_pc_gets_nothing(bench, monkeypatch):
    monkeypatch.setattr(web, "uid_of", lambda *a: os.getuid() + 1)
    with pytest.raises((http.client.RemoteDisconnected, ConnectionResetError, BrokenPipeError)):
        bench.page.raw("GET", "/")


def test_whose_the_other_end_is_comes_from_the_kernel(tmp_path):
    table = tmp_path / "tcp"
    table.write_text("  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
                     "   0: 0100007F:C350 0100007F:1F90 01 00000000:00000000 00:00000000 00000000  1001        0 1\n")
    assert web.uid_of(("127.0.0.1", 50000), ("127.0.0.1", 8080), table) == 1001
    assert web.uid_of(("127.0.0.1", 50001), ("127.0.0.1", 8080), table) is None


def test_only_the_files_of_the_page_are_served(bench):
    status, headers, data = bench.page.raw("GET", "/")
    assert status == 200 and headers["Content-Security-Policy"] == web.CSP and b"<script" in data
    assert headers["Cache-Control"] == "no-store"
    for path in ("/standin.py", "/look.mjs", "/../setup.py", "/%2e%2e/setup.py", "/favicon.ico", "/api"):
        assert bench.page.raw("GET", path)[0] == 404, path


def test_a_request_that_fails_tells_nothing_of_what_it_held(bench, monkeypatch, capsys):
    bench.page.open()

    def broken(*a):
        raise KeyError(TOKEN)
    monkeypatch.setattr(bench.setup, "check", broken)
    told = bench.page.post("check", id="bot", value={"token": TOKEN})
    assert told["code"] == "failed" and TOKEN not in json.dumps(told) and TOKEN not in capsys.readouterr().err


def test_end_is_refused_while_a_run_goes_on(bench):
    bench.page.open()
    bench.page.post("run")
    assert bench.page.post("end")["code"] == "busy" and not bench.app.done.is_set()


def test_the_small_file_is_his_alone_and_goes_with_the_first_request(bench, tmp_path):
    path = bench.app.write_small(bench.url)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600 and bench.url in path.read_text()
    bench.page.raw("GET", "/")
    assert not path.exists()


def test_the_program_ends_when_nobody_is_there(bench):
    assert not bench.app.over()
    bench.page.open()
    bench.now[0] += 59
    bench.page.get("state")
    bench.now[0] += 59
    assert not bench.app.over()
    bench.now[0] += 2
    assert bench.app.over()


def test_half_an_hour_without_a_tap_ends_it_but_never_during_a_run(bench):
    bench.page.open()
    bench.page.post("run")
    bench.now[0] += 31 * 60
    bench.app.last = bench.now[0]
    assert not bench.app.over()
    bench.world.part.at = "done"
    assert bench.app.over()


def test_a_second_start_gets_a_new_key_and_the_old_cookie_is_worthless(bench):
    bench.page.open()
    said = bench.app.second(bench.setup.release.build, ":0")
    assert bench.page.raw("GET", "/api/state")[0] == 403
    assert "facts" in Page(bench.app, said["url"]).open()
    assert bench.app.second(bench.setup.release.build, "ssh 10.0.0.1") == {"refused": "Someone else is setting up this PC."}
    bench.now[0] += 61
    assert "url" in bench.app.second(bench.setup.release.build, "ssh 10.0.0.1")


def test_a_newer_build_ends_the_one_that_only_waits(bench):
    assert bench.app.second("2027-01-01.1", ":0") == {"quit": True} and bench.app.done.is_set()


def test_a_run_outlives_the_window_and_a_second_start_shows_it(bench, world, tmp_path):  # noqa: F811
    bench.page.open()
    bench.page.post("run")
    bench.close()                                                        # web.py ends in the middle of the run
    assert world.launched and bench.app.outcome() == 0
    again = Bench(world, tmp_path)
    again.setup.remote, again.setup.kind = world.part, "new"             # what a Setup finds at the socket
    try:
        again.page.open()
        assert again.page.get("state")["at"] == "running"
        world.part.at, world.part.ended = "done", "ok"
        assert again.page.get("progress?after=0")["ended"] == "ok"
    finally:
        again.close()


def test_a_broken_front_file_in_his_home_is_no_reason_to_fail(world):  # noqa: F811
    write(world.root, f"{HOME}/.config/vpc/setup-front.json", "{not json")
    assert world.setup().front is None
