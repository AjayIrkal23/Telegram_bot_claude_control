"""What the setup asks of Telegram and sets there, against a Bot API of its own."""
import ast
import json
import threading
import time
import traceback
from pathlib import Path

import pytest
from test_install_world import TOKEN, a_pc, closed_port, fake, invitation  # noqa: F401 - `fake` is a fixture

from vpc.common.files import telegram as api
from vpc.install import questions, telegram

ROOT = Path(__file__).resolve().parents[2]
PICTURE = ROOT / "vpc/install/logo.jpg"


def board_of(fake, *entries) -> None:
    fake.commands[("chat:1", "eo")] = [{"command": f"pc_{ident}", "description": json.dumps(data)}
                                       for ident, data in entries]


def test_an_error_never_carries_the_token(monkeypatch):
    monkeypatch.setattr(api, "API", f"http://127.0.0.1:{closed_port()}")
    with pytest.raises(telegram.Refused) as error:
        telegram.me(TOKEN)
    assert error.value.code == 0 and str(error.value) == telegram.NO_ANSWER
    assert error.value.__cause__ is None and error.value.__context__ is None
    assert TOKEN not in "".join(traceback.format_exception(error.value))


@pytest.mark.parametrize("token", ["", "abc", "4242:short", "4242:" + "a" * 30 + "/../x", None])
def test_a_token_of_another_form_is_not_sent_anywhere(monkeypatch, token):
    monkeypatch.setattr(api, "API", "http://nowhere.invalid")
    with pytest.raises(telegram.Refused) as error:
        telegram.me(token)
    assert error.value.code == 401


def test_the_bot_and_its_webhook(fake):
    assert telegram.me(TOKEN) == {"id": 4242, "username": "fake_bot", "name": "Fake"}
    assert telegram.webhook(TOKEN) == {"host": None, "pending": 0}
    fake.webhook("https://hooks.example.com/abc?secret=x")
    assert telegram.webhook(TOKEN)["host"] == "hooks.example.com"
    telegram.unhook(TOKEN)
    assert fake.hook == "" and telegram.webhook(TOKEN)["host"] is None


def test_the_bot_question_with_a_webhook_of_another_service(fake):
    fake.webhook("https://hooks.example.com/abc")
    told = questions.check("bot", {"token": TOKEN}, {}, a_pc())
    assert not told["ok"] and told["found"]["webhook"] == "hooks.example.com" and fake.hook
    told = questions.check("bot", {"token": TOKEN, "take": True}, {}, a_pc())
    assert told["ok"] and told["found"]["unhooked"] == "hooks.example.com" and fake.hook == ""
    assert TOKEN not in json.dumps(told)


def test_the_bot_question(fake):
    assert questions.check("bot", {"token": f" {TOKEN} "}, {}, a_pc())["text"] == "✓ @fake_bot, called “Fake”."
    kept = a_pc(bot={"env": "x"}, _kept_token=TOKEN)
    assert questions.check("bot", {"keep": True}, {}, kept)["text"] == "The bot that runs on this PC: @fake_bot."
    assert questions.check("bot", {"keep": True}, {}, a_pc())["text"] == "No bot runs on this PC."
    same = questions.check("bot", {"same": True}, {"invite": invitation(), "shared": {"who": "own"}}, a_pc())
    assert same["level"] == "note" and same["text"] == questions.SHARED_BOT
    assert not questions.check("bot", {"same": True}, {}, a_pc())["ok"]
    fake.profile["description"] = "Something of his own"
    assert questions.check("bot", {"token": TOKEN}, {}, a_pc())["text"].endswith("Its description stays as it is.")
    fake.revoke(TOKEN)
    told = questions.check("bot", {"token": TOKEN}, {}, a_pc())
    assert told["text"] == "Telegram does not know this token. Copy it again from BotFather."
    assert "new token by now" in questions.check("bot", {"same": True}, {"invite": invitation()}, a_pc())["text"]


def test_no_network_is_said_in_one_sentence(monkeypatch):
    monkeypatch.setattr(api, "API", f"http://127.0.0.1:{closed_port()}")
    told = questions.check("bot", {"token": TOKEN}, {}, a_pc())
    assert not told["ok"] and told["text"] == telegram.NO_ANSWER and TOKEN not in json.dumps(told)


def test_start_is_seen_without_confirming_it(fake):
    assert telegram.start_seen(TOKEN, "abc") is None and "getupdates" not in fake.methods()
    fake.tell("hello", 3)
    fake.tell("/start setup-other", 3)
    fake.tell("/start setup-abc", 5)

    def look(nonce):
        fake.before = (None, -9.0)          # the fake hands out one only when asked twice within half a second
        return telegram.start_seen(TOKEN, nonce)
    assert look("another") is None
    seen = look("abc")
    assert seen == {"id": 5, "name": "Owner"}
    assert look("abc") == seen and fake.pending() == 3      # nothing was taken away


def test_start_is_looked_for_at_most_once_in_four_seconds(fake, monkeypatch):
    monkeypatch.setattr(telegram, "AGAIN", 4)
    fake.tell("hello")
    telegram.start_seen(TOKEN, "abc")
    telegram.start_seen(TOKEN, "abc")
    assert fake.methods().count("getupdates") == 1


def test_another_program_that_answers_for_the_bot(fake, monkeypatch):
    monkeypatch.setattr(telegram, "FOREIGN_WAIT", 1)
    assert telegram.foreign(TOKEN) is False
    stop = threading.Event()

    def other():                                    # a bot that asks again at once after a 409
        while not stop.is_set():
            try:
                telegram._call(TOKEN, "getUpdates", {"timeout": 2, "offset": 10**9}, wait=5)
            except telegram.Refused:
                time.sleep(0.2)
    runner = threading.Thread(target=other, daemon=True)
    runner.start()
    try:
        assert telegram.foreign(TOKEN) is True
    finally:
        stop.set()
        runner.join(10)


def test_the_list_of_pcs_on_a_bot(fake):
    board_of(fake, ("aaaaaaaa", {"n": "mercy", "h": "pc.example.org", "o": 0}), ("bbbbbbbb", {"n": "old", "gone": 1}),
             ("cccccccc", {"nothing": 1}))
    fake.commands[("chat:1", "eo")].append({"command": "start", "description": "x"})
    assert telegram.board(TOKEN, 1) == [{"id": "aaaaaaaa", "name": "mercy", "host": "pc.example.org",
                                         "shared": False, "desktop": True}]
    fake.bad.add("getmycommands")
    assert telegram.board(TOKEN, 1) == []


def test_what_is_said_and_who_he_is(fake):
    fake.tell("/start", 1)
    fake.people[1] = {"id": 1, "first_name": "Ajay", "last_name": "K"}
    telegram.prove(TOKEN, 1, "4711")
    assert fake.sent[-1]["text"] == "Is this you? Enter 4711 in the setup."
    assert telegram.who(TOKEN, 1) == {"id": 1, "name": "Ajay K"} and telegram.who(TOKEN, 9) == {"id": 9, "name": ""}
    with pytest.raises(telegram.Refused) as error:
        telegram.say(TOKEN, 9, "x")
    assert error.value.code == 403


def test_a_new_bot_is_dressed(fake):
    assert telegram.dress(TOKEN, 1, "pc.example.org", PICTURE) == []
    assert [c["command"] for c in fake.commands[("default", "")]] == ["start", "projects", "sessions", "guard",
                                                                     "status", "lock"]
    assert fake.menu[1]["web_app"]["url"] == "https://pc.example.org/tg/"
    assert fake.profile["description"] == telegram.ABOUT and fake.profile["short_description"] == telegram.SHORT
    assert fake.profile["photo"] == PICTURE.read_bytes()


def test_what_a_bot_has_already_stays(fake):
    fake.profile.update(description="Mine", short_description="Also mine")
    fake.photos = 1
    board_of(fake, ("aaaaaaaa", {"n": "mercy", "h": "pc-other.example.org"}))
    assert telegram.dress(TOKEN, 1, None, PICTURE) == ["description", "short_description", "picture"]
    assert ("default", "") not in fake.commands and 1 not in fake.menu
    assert fake.profile["description"] == "Mine" and "photo" not in fake.profile


def test_a_removal_gives_the_menu_back(fake):
    telegram.dress(TOKEN, 1, None, None)
    assert fake.menu[1] == {"type": "default"} and fake.profile == {}


def test_this_pc_leaves_the_list_with_a_mark(fake):
    board_of(fake, ("aaaaaaaa", {"n": "mercy"}), ("bbbbbbbb", {"n": "studio", "h": "x"}))
    telegram.forget(TOKEN, 1, "bbbbbbbb")
    mine, other = fake.commands[("chat:1", "eo")][::-1]
    assert json.loads(other["description"]) == {"n": "mercy"}
    mark = json.loads(mine["description"])
    assert mark["n"] == "studio" and abs(mark["gone"] - time.time()) < 60 and "h" not in mark
    before = list(fake.commands[("chat:1", "eo")])
    telegram.forget(TOKEN, 1, "bbbbbbbb")
    telegram.forget(TOKEN, 1, "nothing0")
    assert fake.commands[("chat:1", "eo")] == before


@pytest.mark.parametrize("ours, file", [("COMMANDS", "menu.py"), ("APP_COMMANDS", "vpc_menu.py")])
def test_the_commands_are_those_that_the_bot_sets(ours, file):
    tree = ast.parse((ROOT / file).read_text())
    theirs = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                  and getattr(node.targets[0], "id", "") == "COMMANDS")
    assert getattr(telegram, ours) == theirs
