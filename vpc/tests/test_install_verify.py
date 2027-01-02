"""The last page: which lines there are and their state while they are tried."""
import json
import time
from pathlib import Path

import pytest
from test_install_world import TOKEN

from vpc.install import verify
from vpc.install.probes import Probes


class Fake:
    """Every probe says what the test set; `admin` is what vpc-root would answer."""

    def __init__(self, form="app", staging=False, status=None, devices=None, broken="", listed=(["mercy"], True)):
        self.setup, self.agent = {"form": form, "staging": staging}, {"host": "pc.example.org"}
        self.page_settings, self.root = {"bot": "docket_bot"}, Path("/nowhere-made-up")
        self.status, self.devices, self.broken, self.names = status or {}, devices or [], broken, listed
        self.tried = []

    def admin(self, cmd):
        return self.status if cmd == "status" else {"rows": self.devices}

    def listed(self):
        return self.names

    def old_bot(self):                              # no unit of an old bot on this made-up PC
        return None

    def __getattr__(self, name):
        if name not in ("bot", "root_service", "agent_service", "front", "cert", "page", "screen"):
            raise AttributeError(name)

        def probe():
            self.tried.append(name)
            if name == self.broken:
                raise RuntimeError("secret text " + TOKEN)
            return "works", ""
        return probe


@pytest.fixture(autouse=True)
def fresh():
    verify.ROWS.clear()
    verify._about.clear()
    yield
    verify.make = Probes


def rows(monkeypatch, found: Fake, facts=None, answers=None) -> dict:
    monkeypatch.setattr(verify, "make", lambda: found)
    verify.tests(facts or {"desktop": "gnome"}, answers or {})
    until = time.monotonic() + 5
    while time.monotonic() < until:
        now = {row["id"]: row for row in verify.tests({}, {})}
        if not any(row["state"] == "running" for row in now.values()):
            return now
        time.sleep(0.01)
    raise AssertionError("a line stayed running")


def test_the_lines_follow_what_was_set_up(monkeypatch):
    assert list(rows(monkeypatch, Fake(form="bot"))) == ["bot", "list"]
    verify.ROWS.clear()
    app = rows(monkeypatch, Fake())
    assert list(app) == ["bot", "list", "root", "agent", "front", "cert", "page", "screen", "phone"]
    assert app["root"]["say"] == "The root service runs." and app["root"]["state"] == "works"
    verify.ROWS.clear()
    assert "screen" not in rows(monkeypatch, Fake(), facts={"desktop": "none"})
    verify.ROWS.clear()
    staging = rows(monkeypatch, Fake(staging=True))
    assert "bot" not in staging and "list" not in staging


def test_a_probe_that_breaks_is_a_line_that_fails_without_its_text(monkeypatch):
    found = rows(monkeypatch, Fake(broken="cert"))["cert"]
    assert found["state"] == "fails" and found["why"] == "It could not be looked at (RuntimeError)."
    assert TOKEN not in json.dumps(found)


def test_the_phone_line_waits_names_the_bot_or_says_who_is_connected(monkeypatch):
    waits = rows(monkeypatch, Fake(), answers={"bot_username": "studio_bot"})["phone"]
    assert waits["state"] == "waits" and waits["why"] == "On your phone: open @studio_bot, tap Assist, then Scan QR."
    verify.ROWS.clear()
    one = [{"id": 3, "label": "Ajay"}]
    assert rows(monkeypatch, Fake(devices=one))["phone"]["say"] == "Ajay is connected."
    verify.ROWS.clear()
    from test_install_world import invitation
    came = rows(monkeypatch, Fake(devices=one), answers={"invite": invitation()})["phone"]
    assert came["say"] == "Ajay's phone is connected (from the invitation)." and came["remove"] == "sudo vpc remove 3"


def test_the_login_and_the_other_pc_have_a_line_of_their_own(monkeypatch, tmp_path):
    from test_install_world import invitation
    joined = Fake(status={"login": "set", "joining": None})
    joined.root = tmp_path                          # "knows this PC" needs the inviting PC in the list of this one
    (tmp_path / "etc/vpc").mkdir(parents=True)
    (tmp_path / "etc/vpc/pcs.json").write_text(json.dumps({"peers": [{"host": "pc.example.org"}]}))
    found = rows(monkeypatch, joined, answers={"invite": invitation()})
    assert found["login"]["say"] == "Sign in on the web: https://pc.example.org"
    assert found["login"]["copy"] == "https://pc.example.org" and found["peer"]["state"] == "works"
    verify.ROWS.clear()
    waiting = rows(monkeypatch, Fake(status={"joining": {"until": 4_000_000_000}}), answers={"invite": invitation()})
    assert waiting["peer"]["state"] == "fails" and "girni does not answer" in waiting["peer"]["why"]


def test_the_line_of_the_list_is_gone_on_a_bot_without_others_and_fails_when_this_pc_is_not_on_it(monkeypatch):
    assert "list" not in rows(monkeypatch, Fake(listed=([], True)))
    verify.ROWS.clear()
    assert rows(monkeypatch, Fake(listed=(["mercy"], False)))["list"]["state"] == "fails"


def test_one_line_is_tried_again(monkeypatch):
    rows(monkeypatch, Fake(broken="cert"))
    monkeypatch.setattr(verify, "make", lambda: Fake())
    assert verify.one("cert")["state"] == "works"
    assert verify.ROWS["cert"]["state"] == "works"
    assert verify.one("nothing")["state"] == "fails"
