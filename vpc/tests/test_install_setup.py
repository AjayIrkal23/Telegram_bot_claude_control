"""Setup: a new setup from the first question to the run, a change, a removal, and what never goes out."""
import json
import os
import stat
import time

import pytest
from test_install_bench import PASSWORD, PIN, tap_start, world  # noqa: F401 - `world` is a fixture
from test_install_world import HOME, TOKEN, fake, invitation, old_bot, write  # noqa: F401

from vpc.install import probes, remote
from vpc.install.answering import Refused


def walk(world, setup) -> dict:
    """Every question of a new setup, answered as the page does."""
    steps = [("name", "studio"), ("shared", {"who": "no"}), ("server", world.line()), ("bot", {"token": TOKEN})]
    for id, value in steps:
        told = setup.check(id, value)
        assert told["ok"], (id, told)
    seen = tap_start(world, setup)
    assert seen["state"] == "found" and seen["owner"]["id"] == 7
    for id, value in [("owner", 7), ("folders", ["~/Documents"]), ("pin", PIN),
                      ("login", {"how": "new", "user": "ajay", "password": PASSWORD})]:
        told = setup.check(id, value)
        assert told["ok"], (id, told)
    return setup.plan({})


def no_secret(*answers) -> None:
    text = json.dumps(answers)
    for one in (TOKEN, PIN, PASSWORD, "0f9a0f9a"):
        assert one not in text, one


def test_a_new_setup_from_the_first_question_to_the_run(world):
    setup = world.setup()
    opened = setup.open()
    assert opened["state"] == {"at": "questions", "kind": "new"} and opened["installed"] is None
    assert [one["id"] for one in opened["questions"]] == ["invite", "name", "shared", "server", "bot", "owner",
                                                          "folders", "pin", "login"]
    assert opened["facts"]["line"].startswith("Ubuntu 22.04 · GNOME on X11 · user ")
    summary = walk(world, setup)
    titles = [group["title"] for group in summary["groups"]]
    assert titles[:5] == ["This PC", "Address", "Bot", "Folders", "PIN and login"] and summary["steps"]
    assert summary["groups"][1]["rows"] == [f"https://{setup.front['host']}"]
    assert summary["groups"][4]["rows"] == ["PIN: set", "Web login: set"]
    no_secret(setup.open(), summary, setup.start())
    setup.run()
    (run,) = world.launched
    assert run.kind == "new" and run.front == setup.front and run.answers["bot"]["token"] == TOKEN
    assert run.answers["owner"] == 7 and run.answers["pin"] == PIN and run.answers["bot_username"] == "fake_bot"
    assert run.answers["setup_nonce"] == setup.nonce


def test_secrets_stay_and_set_true_stands_for_them(world):
    setup = world.setup()
    walk(world, setup)
    values = {one["id"]: one.get("value") for one in setup.open()["questions"]}
    assert values["server"] == values["pin"] == values["bot"] == {"set": True}
    assert values["login"] == {"how": "new", "user": "ajay", "password": {"set": True}}
    summary = setup.plan({"pin": {"set": True}, "bot": {"set": True}, "server": {"set": True},
                          "login": {"how": "new", "user": "ajay", "password": {"set": True}}})
    assert summary["groups"][4]["rows"] == ["PIN: set", "Web login: set"]
    assert setup.answers["pin"] == PIN and setup.answers["bot"]["token"] == TOKEN


def test_a_pin_offers_to_set_the_web_login_at_once(world):
    """The login question depends on the PIN, so the check of the PIN sends the questions again."""
    setup = world.setup()
    first = next(one for one in setup.questions() if one["id"] == "login")
    assert [each["value"] for each in first["choices"]] == ["later"]
    told = next(one for one in setup.check("pin", PIN)["questions"] if one["id"] == "login")
    assert [each["value"] for each in told["choices"]] == ["new", "later"]


def test_an_owner_who_never_tapped_start_is_not_taken(world):
    setup = world.setup()
    setup.check("bot", {"token": TOKEN})
    assert setup.check("owner", 7)["text"] == "Tap Start in your bot first."
    world.telegram.tell("/start", 7)
    sent = setup.check("owner", {"id": 7, "number": None})
    assert sent["found"]["sent"] and world.telegram.sent[-1]["text"].startswith("Is this you? Enter ")
    number = world.telegram.sent[-1]["text"].split()[-4]
    wrong = setup.check("owner", {"id": 7, "number": "0000" if number != "0000" else "1111"})
    assert wrong["text"] == "That is not the number." and "owner" not in setup.answers
    assert setup.check("owner", {"id": 7, "number": number})["ok"] and setup.answers["owner"] == 7


def test_the_front_key_is_kept_so_that_the_same_address_comes_again(world):
    setup = world.setup()
    setup.check("server", world.line())
    kept = world.root / HOME.lstrip("/") / ".config/vpc/setup-front.json"
    assert stat.S_IMODE(os.stat(kept).st_mode) == 0o600
    assert world.setup().check("server", world.line())["found"]["host"] == setup.front["host"]


def test_a_missing_answer_is_refused_with_its_id(world):
    setup = world.setup()
    setup.check("name", "studio")
    try:
        setup.plan({})
    except Exception as refused:      # noqa: BLE001
        assert refused.code == "shared" and str(refused) == "One answer is missing: shared."
    else:
        raise AssertionError("the summary came without answers")


def test_the_bot_that_runs_here_is_taken_without_its_token_in_any_answer(world):
    old_bot(world.root)
    setup = world.setup()
    opened = setup.open()
    assert opened["facts"]["keeps"].startswith("Your bot already runs on this PC.")
    told = setup.check("bot", {"keep": True})
    assert told["ok"] and told["text"] == "The bot that runs on this PC: @fake_bot."
    owner = next(one for one in told["questions"] if one["id"] == "owner")
    assert owner["kind"] == "choice" and [one["value"] for one in owner["choices"]] == [1, 55, "other"]
    assert setup.start() == {"state": "waiting", "link": "", "qr": [], "type_number": True}
    assert "getupdates" not in world.telegram.methods()
    no_secret(opened, told, setup.open())
    assert setup.check("owner", 55)["ok"]
    assert setup.run_answers()["bot"] == {"keep": True}


def test_with_an_invitation_the_server_and_the_bot_come_with_it(world):
    setup = world.setup()
    text = invitation(front={"addr": "pc.example.org:443", "cert_sha256": world.front.sha256})
    told = setup.check("invite", text)
    assert told["ok"] and [one["id"] for one in told["questions"]][3] == "from_shared"
    values = {one["id"]: one.get("value") for one in told["questions"]}
    assert values["invite"] == values["server"] == {"set": True} and values["login"] == {"how": "join"}
    assert setup.check("server", {"set": True})["ok"]
    no_secret(told)


def installed(world, **more) -> None:
    write(world.root, "etc/vpc/setup.json", json.dumps({
        "build": "2026-12-24.1", "form": "app", "name": "studio", "at": 1_766_000_000, "state": "done",
        "user": world.setup().facts["user"], "shared": {"who": "no"}} | more))
    write(world.root, f"{HOME}/.config/vpc/agent.json",
          json.dumps({"host": "pc.example.org", "projects_roots": [f"{HOME}/Documents"]}))


def test_a_pc_that_is_set_up_shows_its_menu(world):
    installed(world)
    setup = world.setup()
    opened = setup.open()
    assert opened["state"] == {"at": "menu", "kind": ""} and opened["questions"] == []
    assert opened["installed"]["line"].startswith("studio · version 2026-12-24.1 · with an address")
    assert [row["what"] for row in opened["installed"]["menu"]] == [
        "update", "change:name", "change:address", "change:server", "change:join", "change:bot", "change:shared",
        "check", "remove"]


def test_a_change_of_the_name_asks_only_the_name_and_runs_it(world):
    installed(world)
    setup = world.setup()
    opened = setup.choose("change:name")
    assert [(one["id"], one["value"]) for one in opened["questions"]] == [("name", "studio")]
    assert setup.check("name", "lab")["ok"]
    assert setup.plan({})["steps"]
    setup.run()
    assert world.launched[0].kind == "change:name" and world.launched[0].answers == {"name": "lab"}


def test_an_update_says_what_it_cuts_off_and_waits_for_no_planned_restart(world, monkeypatch):
    installed(world)
    setup = world.setup()
    setup.choose("update")
    assert setup.plan({})["stops"] == []                       # no agent answers: nothing runs
    rows = ["2 downloads", "the screen on Ajay's phone"]
    monkeypatch.setattr(probes.Probes, "ask", lambda self, sock, message: {"ok": {"rows": rows}})
    assert setup.plan({})["stops"] == rows
    soon = int((time.time() + 3600) * 1e6)
    world.programs.says["busctl"] = json.dumps({"type": "(st)", "data": ["reboot", soon]})
    with pytest.raises(Refused, match=r"A restart is planned at \d\d:\d\d\. Cancel it first\."):
        setup.plan({})


def test_a_removal_says_what_goes_and_what_stays(world):
    installed(world)
    write(world.root, "var/lib/vpc-setup/state.json", json.dumps({"state": "done", "packages": ["curl", "iw"]}))
    setup = world.setup()
    setup.choose("remove")
    kept = setup.plan({})
    assert kept["packages"] == ["curl", "iw"] and "The app at pc.example.org" in kept["groups"][0]["rows"]
    assert any("For the next setup" in row for row in kept["groups"][1]["rows"])
    setup.choose("remove", purge=True)
    gone = setup.plan({"packages": ["curl"]})
    assert any("list of transfers" in row for row in gone["groups"][0]["rows"])
    setup.run()
    assert world.launched[-1].purge is True and world.launched[-1].answers["packages"] == ["curl"]


def test_a_run_that_stops_names_the_webhook_and_a_secret_is_handed_over(world):
    world.telegram.webhook("https://hooks.example.com/x")
    setup = world.setup()
    assert not setup.check("bot", {"token": TOKEN})["ok"]
    assert setup.check("bot", {"token": TOKEN, "take": True})["ok"]
    for id, value in [("name", "studio"), ("shared", {"who": "no"}), ("server", {"no_address": True})]:
        setup.check(id, value)
    setup.answers["pin"] = PIN
    setup.run()
    world.part.asks = "pin"
    assert "asks" not in setup.progress(0, 0) and world.part.asked[-1] == ("secret", "pin", PIN)
    world.part.at, world.part.ended = "failed", "stopped"
    assert setup.progress(0, 0)["note"] == "The webhook at hooks.example.com was removed; nothing else was changed."


def test_the_end_page_names_what_is_left(world):
    setup = world.setup()
    setup.check("server", world.line())
    setup.check("bot", {"token": TOKEN})
    setup.run()
    found = setup.tests()
    assert found["app"] is True and [one["text"][:20] for one in found["left"]] == [
        "Set your PIN, in the", "In BotFather: /setjo"]     # an X11 PC: no extension, nothing to sign out for
    assert setup.pair()["qr"][0].startswith("1111111")


def test_a_second_start_shows_the_run_that_is_there(world, monkeypatch):
    class There:
        def __init__(self, sock, patience=0):
            pass

        def state(self):
            return {"at": "running", "kind": "new", "step": 4, "of": 9, "say": "Starting"}
    monkeypatch.setattr(remote, "Remote", There)
    setup = world.setup()
    assert setup.state()["at"] == "running" and setup.kind == "new"
    try:
        setup.choose("update")
    except Exception as refused:      # noqa: BLE001
        assert refused.code == "busy"
    else:
        raise AssertionError("a second run could be chosen")


def test_a_broken_run_offers_to_go_on_or_to_put_back(world):
    write(world.root, "var/lib/vpc-setup/state.json", json.dumps(
        {"kind": "new", "step": 7, "of": 12, "say": "Setting up the services", "state": "broken", "direction": "on"}))
    setup = world.setup()
    assert setup.open()["state"] == {"at": "broken", "kind": "new", "step": 7, "of": 12,
                                     "say": "Setting up the services", "direction": "on"}
    try:
        setup.choose("update")
    except Exception as refused:      # noqa: BLE001
        assert "broken off" in str(refused)
    setup.choose("back")
    assert (world.launched[-1].kind, world.launched[-1].answers) == ("resume", {"back": True})
