"""Who a request belongs to (contracts 26.1). A new kind of button without a row in whose.py fails here."""
import pytest
from telegram import Update

import bot
import ui
import whose

GUARD = "mercy"


def tap(data: str, user: int = 1, chat: str = "private") -> Update:
    who = {"id": user, "is_bot": False, "first_name": "Owner"}
    message = {"message_id": 5, "date": 1, "chat": {"id": user, "type": chat}}
    return Update.de_json({"update_id": 1, "callback_query": {"id": "1", "chat_instance": "1", "data": data, "from": who, "message": message}}, None)


def say(text: str | None = None, user: int = 1, chat: str = "private", **more) -> Update:
    message = {"message_id": 5, "date": 1, "chat": {"id": user, "type": chat}, "from": {"id": user, "is_bot": False, "first_name": "Owner"}}
    return Update.de_json({"update_id": 1, "message": message | ({"text": text} if text is not None else {}) | more}, None)


@pytest.fixture(autouse=True)
def owner(monkeypatch):
    monkeypatch.setattr(ui, "ALLOWED", {1})


KINDS = sorted({*bot.ROUTES, "h", "k", "z", "va", "xq", "xf", "xr"})


def test_every_kind_of_button_has_one_row():
    assert not whose.OF_A_PC & whose.OF_NOBODY
    assert set(KINDS) <= whose.OF_A_PC | whose.OF_NOBODY, "a new kind of button: say in whose.py whose it is"


@pytest.mark.parametrize("kind", KINDS)
def test_every_kind_of_button_belongs_to_its_pc_or_to_nobody(kind):
    expected = None if kind in ("h", "k", "z", "va", "xq", "xf") else "girni"
    assert whose.whose(tap(f"{kind}:girni:key:mark"), GUARD) == expected


def test_the_buttons_of_the_app_and_of_face_guard():
    assert whose.whose(tap("vpc:lock:girni"), GUARD) is None            # a lock never waits
    assert whose.whose(tap("vpc:deny:girni:abc"), GUARD) == "girni" == whose.whose(tap("vpc:remove:girni:abc"), GUARD)
    assert whose.whose(tap("fg:lock"), GUARD) == GUARD == whose.whose(tap("fg:ok:0123"), GUARD)
    assert whose.whose(tap("fg:lock"), None) is None and whose.whose(tap("z"), GUARD) is None and whose.whose(tap(""), GUARD) is None


def test_commands_words_and_files():
    assert whose.whose(say("/guard"), GUARD) == GUARD == whose.whose(say("/guard@fake_bot now"), GUARD)
    for text in ("/lock", "/start", "/status", "/projects", "gps", None):
        assert whose.whose(say(text), GUARD) is None, text
    assert whose.whose(say("/start setup-abc123XYZ_-9"), GUARD) == "setup" and whose.nonce(say("/start setup-abc123")) == "abc123"
    assert whose.nonce(say("/start")) is None and whose.nonce(say("setup-abc")) is None and whose.nonce(tap("h")) is None


def test_somebody_else_and_a_group_are_nobodys():
    assert whose.whose(tap("y:girni:k:m", user=9), GUARD) is None and whose.whose(say("/guard", user=9), GUARD) is None
    assert whose.whose(tap("y:girni:k:m", chat="group"), GUARD) is None and whose.whose(say("/start setup-x1", chat="group"), GUARD) is None


def test_what_changes_something_has_words():
    for kind in "y so cl n c al gl ft fs vr vy vbd vcd vk vz xf".split():
        assert whose.changes(tap(f"{kind}:girni:a:b")), kind
    for data in ("vpc:lock:girni", "vpc:deny:girni:a", "vpc:remove:girni:a", "vpc:notme:girni:a:1", "vpc:loginoff:girni",
                 "vpc:closedoor:girni", "fg:lock", "fg:unlock", "fg:ok:0123456789ab", "fg:no:0123456789ab"):
        assert whose.changes(tap(data)), data
    for data in ("h", "m:girni", "x:girni:k", "vl:girni", "xr:girni", "xq:girni", "fg:status", "fq:girni:1", "k"):
        assert whose.changes(tap(data)) is None, data
    assert whose.changes(tap("y:girni:k:m")) == "Stop a session"
    assert whose.changes(say("abc")) is None and whose.changes(say("abc"), login_waits=True) == "A step of a login"
    assert whose.changes(say("/lock"), login_waits=True) is None and whose.changes(say(None), login_waits=True) is None


def test_secrets_and_words_like_a_login_code():
    token = "123456789:" + "A" * 35
    for update in (say(f"here: {token}"), say("vpc1.eyJ4Ijox"), say(None, caption=token)):
        assert whose.secret(update)
    assert not whose.secret(say("gps-monitor")) and not whose.secret(tap("h"))
    assert whose.code_word(say("abcDEF123456789012#zyx987654321")) and not whose.code_word(say("gps")) and not whose.code_word(say(None))
