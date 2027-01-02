"""The invitation and the names on the last page: a run that was broken off goes on after the invitation ended (27.3),
"knows this PC" is said only when it is true, a test setup takes no invitation, and the page names the real bot."""
import json

import pytest
from installfakes import Bench, answers
from test_install_bench import World, made_release
from test_install_main import answers_of
from test_install_verify import Fake, rows
from test_install_world import UNTIL, fake, invitation  # noqa: F401 - `fake` is a fixture

from vpc.install import checks, line, unattended, verify
from vpc.install.answering import Refused
from vpc.install.probes import Probes
from vpc.install.steps import page, want

ENDED = 1                                               # an invitation of 1970
HOST = "pc.example.org"                                 # of the PC that gave invitation()


@pytest.fixture(autouse=True)
def fresh():
    verify.ROWS.clear()
    verify._about.clear()
    yield
    verify.make = Probes


@pytest.mark.parametrize("kind", ["new", "change:address", "change:join"])
def test_a_run_goes_on_and_back_after_its_invitation_has_ended(tmp_path, monkeypatch, kind):
    import sys

    import vpc.install
    bench = Bench(tmp_path, monkeypatch)
    monkeypatch.setattr(vpc.install, "line", line)          # the real reader, which knows when a line has ended
    monkeypatch.setitem(sys.modules, "vpc.install.line", line)
    if kind != "new":
        bench.installed()
    told = answers(server={"kept": True}, invite=invitation(until=ENDED))
    assert bench.plan(kind, told)                           # [Go on], [Put back] and then a removal need this plan


def _peers(root, *hosts):
    (root / "etc/vpc").mkdir(parents=True, exist_ok=True)
    (root / "etc/vpc/pcs.json").write_text(json.dumps({"peers": [{"host": host} for host in hosts]}))


@pytest.mark.parametrize("hosts, until, state", [((HOST,), UNTIL, "works"), ((), UNTIL, "fails"),
                                                 (("pc-other.example.org",), UNTIL, "fails"),
                                                 ((HOST,), ENDED, "works")])
def test_the_other_pc_knows_this_one_only_when_it_is_in_the_list(tmp_path, monkeypatch, hosts, until, state):
    found = Fake(status={"joining": None})
    found.root = tmp_path
    _peers(tmp_path, *hosts)
    peer = rows(monkeypatch, found, answers={"invite": invitation(until=until)})["peer"]
    assert peer["state"] == state and peer["say"] == "girni knows this PC."
    if state == "fails":
        assert "girni does not know this PC" in peer["why"]


def test_a_test_setup_refuses_an_invitation():
    for facts in ({"_staging": True}, {"installed": {"staging": True}}):
        found = checks.invite(invitation(bot=None), {}, facts)
        assert not found["ok"] and "--staging" in found["text"]
    assert checks.invite(invitation(bot=None), {}, {"installed": None})["ok"]


def test_the_page_and_the_terminal_refuse_an_invitation_for_a_test_setup(tmp_path, monkeypatch, fake):  # noqa: F811
    world = World(tmp_path, monkeypatch)
    try:
        for staging in (True, False):
            setup = world.setup(staging=staging)          # what both windows ask, one check for each answer
            found = setup.check("invite", invitation(bot=None))
            assert found["ok"] != staging and ("--staging" in found["text"]) == staging
    finally:
        world.close()


def test_a_file_of_answers_with_an_invitation_is_refused_for_a_test_setup(tmp_path, monkeypatch, fake):  # noqa: F811
    world = World(tmp_path, monkeypatch)
    try:
        file = answers_of(tmp_path, world.line(), invite=invitation(), from_shared=True)
        with open(file, encoding="utf-8") as found:
            told = json.load(found)
        with pytest.raises(Refused, match="--staging"):
            unattended.run(world.setup(staging=True), "new", told)
        assert world.launched == []
    finally:
        world.close()


def test_the_page_names_the_bot_that_was_just_answered(tmp_path):
    release = made_release(tmp_path)
    facts = {"kind": "new", "user": "u", "uid": 1000, "home": "/home/u", "answers": {"bot_username": "staging_bot"}}
    for told, name in (({"bot_username": "real_bot"}, "real_bot"), ({}, "staging_bot")):
        w = want.want(told, facts, release)
        shown = json.loads(page.contents(w, facts, release)["/etc/vpc/page.json"])
        assert shown["bot"] == name
