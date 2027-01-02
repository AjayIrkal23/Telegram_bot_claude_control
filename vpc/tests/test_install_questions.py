"""Which questions apply, what stands in them, and what each value is told."""
import json
from pathlib import Path

import pytest
from test_install_world import HOME, TOKEN, a_pc, invitation, server_line

from vpc.install import line, questions

SAYS = {"name": "girni", "folders": [f"{HOME}/CODE_FILES"], "owners": [1], "bot_id": 4242}


def ids(kind: str, found: dict, answers: dict) -> list[str]:
    return [one.id for one in questions.asked(kind, found, answers)]


def test_the_order_of_a_new_setup():
    every = ["invite", "name", "shared", "server", "bot", "owner", "folders", "pin", "login"]
    assert ids("new", a_pc(), {}) == every
    alone = {"invite": invitation(), "shared": {"who": "no"}}
    assert ids("new", a_pc(), alone) == every[:3] + ["from_shared"] + every[3:]
    assert ids("new", a_pc(), alone | {"shared": {"who": "same"}}) == every
    assert ids("new", a_pc(), {"server": {"no_address": True}}) == every[:-2]


@pytest.mark.parametrize("kind, want", [
    ("change:name", ["name"]), ("change:server", ["server"]), ("change:shared", ["shared"]),
    ("change:bot", ["bot", "owner"]), ("change:address", ["invite", "server", "pin", "login"]),
    ("update", []), ("repair", []), ("remove", [])])
def test_a_change_asks_only_its_own(kind, want):
    assert ids(kind, a_pc(installed={"form": "bot"}), {}) == want


def test_what_stands_in_the_fields():
    plain = questions.proposed(a_pc())
    assert plain["name"] == "girni-desk" and plain["shared"]["who"] == "no" and "bot" not in plain
    theirs = questions.proposed(a_pc(others={"users": ["colleague"], "sessions": 0}))
    assert theirs["shared"] == {"who": "own", "view_first": True, "notice": True, "updates": "list_only"}
    old = questions.proposed(a_pc(bot={"env": "x"}, bot_says=SAYS, hostname="other"))
    assert old["name"] == "girni" and old["bot"] == {"keep": True} and old["folders"] == [f"{HOME}/CODE_FILES"]
    assert questions.proposed(a_pc(kept={"name": "lab", "host": "h.example.org"}))["server"] == {"kept": True}
    assert questions.proposed(a_pc(hostname="12_34"))["name"] == "pc"


def test_the_bot_that_runs_is_offered_without_its_token():
    bot = questions.asked("new", a_pc(bot={"env": "x"}, bot_says=SAYS, _token=TOKEN), {})[3 + 1]
    assert bot.id == "bot" and bot.choices[0]["value"] == {"keep": True}
    assert TOKEN not in json.dumps([vars(one) for one in questions.asked("new", a_pc(), {"invite": invitation()})])


@pytest.mark.parametrize("who, first", [("no", {"same": True}), ("own", {"token": ""})])
def test_on_a_shared_pc_a_bot_of_its_own_comes_first(who, first):
    answers = {"invite": invitation(), "shared": {"who": who}}
    bot = next(one for one in questions.asked("new", a_pc(), answers) if one.id == "bot")
    assert bot.choices[0]["value"] == first and len(bot.choices) == 2


def test_go_on_without_an_address_is_not_offered_on_a_pc_that_has_one():
    def offered(found):
        return [one["value"] for one in questions.asked("change:address", found, {})[1].choices]
    assert {"no_address": True} in offered(a_pc(installed={"form": "bot"}))
    assert {"no_address": True} not in offered(a_pc(installed={"form": "app"}))


@pytest.mark.parametrize("value, begins", [
    ("studio", ""), ("Studio", "1 to 20"), ("1pc", "1 to 20"), ("a" * 21, "1 to 20"), ("all", "setup, all and both"),
    ("mercy", "Another of your PCs is called mercy. If it is the same PC after a new setup, take the old one off the list "
              "first; otherwise give this PC another name. When the old one is off the list, make a new invitation: this "
              "one still names it.")])
def test_names(value, begins):
    told = questions.check("name", value, {"invite": invitation()}, a_pc())
    assert told["ok"] is (not begins) and told["text"].startswith(begins)


def test_its_own_name_of_before_is_no_clash():
    assert questions.check("name", "mercy", {"invite": invitation()}, a_pc(kept={"name": "mercy"}))["ok"]


def test_the_switches_of_a_shared_pc():
    told = questions.check("shared", {"who": "same", "notice": False}, {}, a_pc())["found"]["value"]
    assert told == {"who": "same", "view_first": True, "notice": False, "updates": "list_only"}
    mine = questions.check("shared", {"who": "no", "notice": True}, {}, a_pc())["found"]["value"]
    assert mine == {"who": "no", "view_first": False, "notice": False, "updates": "allow"}
    assert not questions.check("shared", {"who": "maybe"}, {}, a_pc())["ok"]


def test_folders(tmp_path):
    root = tmp_path
    (root / HOME.lstrip("/") / "CODE").mkdir(parents=True)
    (root / HOME.lstrip("/") / "file").write_text("")
    found = a_pc(_root=str(root))

    def told(*folders):
        return questions.check("folders", list(folders), {}, found)
    assert told("~/CODE", f"{HOME}/CODE/", "")["found"]["value"] == [f"{HOME}/CODE"]
    assert told()["found"]["value"] == [HOME] and told()["text"] == "Then your home folder is used."
    assert told(f"{HOME}/a:b")["text"].startswith("This folder has a colon")
    assert told(f"{HOME}/nothing")["text"] == f"There is no folder {HOME}/nothing."
    assert told(f"{HOME}/file")["text"].endswith("is no folder of yours.")
    assert told("relative/path")["ok"] is False
    assert questions.check("folders", ["/"], {}, a_pc(_root="/"))["ok"] is False        # it is root's


@pytest.mark.parametrize("pin, begins", [
    ("123", "A PIN has 6"), ("aaaaaa", "Not the same character"), ("456789", "Not a straight run"),
    ("pinpöäü", "Only what an ordinary keyboard"), ("k3v9-pq", "")])
def test_pins(pin, begins):
    told = questions.check("pin", pin, {}, a_pc())
    assert told["ok"] is (not begins) and told["text"].startswith(begins) and pin not in told["text"]


def test_a_pin_on_a_shared_login_and_a_pin_that_stays():
    told = questions.check("pin", "k3v9-pq", {"shared": {"who": "same"}}, a_pc())
    assert told["level"] == "note" and told["text"] == questions.SHARED_PIN
    kept = a_pc(kept={"pin": True})
    assert questions.check("pin", None, {}, kept)["ok"] and not questions.check("pin", "k3v9-pq", {}, kept)["ok"]
    asked = next(one for one in questions.asked("new", kept, {}) if one.id == "pin")
    assert asked.hint == "This PC has a PIN. It stays." and asked.choices[0]["value"] is None


def test_the_web_login_needs_a_pin_and_warns_on_a_shared_pc():
    new = {"how": "new", "user": "ajay", "password": "a long enough sentence here"}
    assert questions.check("login", new, {}, a_pc())["text"] == "Set the PIN first; the password needs it."
    assert questions.check("login", new, {"pin": "k3v9-pq"}, a_pc())["ok"]
    told = questions.check("login", new, {"pin": "k3v9-pq", "shared": {"who": "own"}}, a_pc())
    assert told["level"] == "note" and told["text"] == questions.SHARED_PASSWORD
    assert questions.check("login", new | {"password": "short"}, {"pin": "k3v9-pq"}, a_pc())["level"] == "error"
    login = next(one for one in questions.asked("new", a_pc(), {}) if one.id == "login")
    assert [one["value"] for one in login.choices] == ["later"]
    login = next(one for one in questions.asked("new", a_pc(), {"pin": "k3v9-pq", "shared": {"who": "own"}})
                 if one.id == "login")
    assert login.choices[0]["hint"] == questions.SHARED_PASSWORD


def test_a_shared_pc_of_a_pc_that_is_his_alone_gets_no_password_of_its_own():
    answers = {"pin": "k3v9-pq", "shared": {"who": "own"}, "invite": invitation()}
    new = {"how": "new", "user": "ajay", "password": "a long enough sentence here"}
    assert "which only you use" in questions.check("login", new, answers, a_pc())["text"]
    assert questions.check("login", {"how": "join"}, answers, a_pc())["ok"]
    without = answers | {"invite": invitation(login=None)}
    assert not questions.check("login", {"how": "join"}, without, a_pc())["ok"]


def test_the_invitation_is_read_without_trusting_it(monkeypatch):
    from vpc.install import telegram
    monkeypatch.setattr(telegram, "me", lambda token: {"username": "our_bot"})
    told = questions.check("invite", invitation(), {}, a_pc())
    assert told["ok"] and told["text"].startswith("From girni, valid until ")
    assert told["text"].endswith("It brings: the address of your server, your bot, the web login.")
    assert TOKEN not in json.dumps(told) and told["found"]["bot_name"] == "our_bot"
    assert told["found"]["advice"].startswith("Copy it on this PC itself:")
    assert questions.check("invite", server_line(), {}, a_pc())["found"]["as_"] == "server"
    assert questions.check("invite", "", {}, a_pc())["ok"]
    assert questions.check("invite", "hello", {}, a_pc())["text"] == line.WRONG
    assert questions.check("invite", invitation(until=10), {}, a_pc())["text"].startswith("This invitation ended at ")


def test_an_invitation_whose_bot_has_a_new_token(monkeypatch):
    from vpc.install import telegram

    def gone(token):
        raise telegram.Refused(401, "Unauthorized")
    monkeypatch.setattr(telegram, "me", gone)
    told = questions.check("invite", invitation(), {}, a_pc())
    assert told["ok"] and "has a new token by now" in told["text"] and TOKEN not in json.dumps(told)


def test_the_example_of_an_answers_file():
    example = json.loads((Path(questions.__file__).with_name("answers.example.json")).read_text())
    assert set(example) == set(questions.ORDER)
    assert line.read(example["server"])["domain"] == "example.org"
    found = a_pc(_root="/")
    for one in ("name", "shared", "from_shared", "pin", "login"):
        assert questions.check(one, example[one], example, found)["ok"], one
