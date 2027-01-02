"""The line of the server, the front it leads to, and what an address alone is told."""
import json

import pytest
from test_install_world import JOIN, TOKEN, UNTIL, Front, a_pc, invitation, server_line

from vpc.common.protocol import b64u
from vpc.install import line, questions, reach


@pytest.mark.parametrize("text", [
    None, 7, "", "vpc1.", "vpc1.!!!", "vpc2.abcd", "vpc1." + b64u(b"[1]"), "vpc1." + b64u(b'{"v":2}'),
    "vpc1." + "a" * 20000, server_line(domain="bad domain"), server_line(join="short"),
    server_line(front={"addr": "evil.example.net:443", "cert_sha256": "0" * 64}),
    server_line(front={"addr": "pc.example.org:99999", "cert_sha256": "0" * 64}),
    server_line(pc={"host": "pc-a.other.net"}), invitation(until="soon"), invitation(names=["x"] * 61),
    invitation(until=UNTIL + 2 * 86400), invitation(until=2**39),      # its end was put off
    invitation(bot="not-a-token"), invitation(**{"from": {"name": "girni"}})])
def test_what_is_no_line_is_refused_with_one_sentence(text):
    with pytest.raises(ValueError, match="This is not a line"):
        line.read(text)


def test_a_line_that_a_mail_wrapped_is_read_and_the_token_stays_out_of_errors():
    text = server_line()
    assert line.read(text[:20] + "\n  " + text[20:])["front"]["addr"] == "pc.example.org:443"
    with pytest.raises(ValueError) as error:
        line.read(invitation(until=5))
    assert str(error.value).startswith("This invitation ended at ") and TOKEN not in str(error.value)


def test_the_name_belongs_to_the_key():
    read = line.read(server_line())
    front = line.front_for(read)
    assert front["host"] == line.name_of_key(front["key"], "example.org") and front["host"].startswith("pc-")
    assert line.front_for(read, saved=front) == front
    named = line.read(server_line(pc={"host": "pc-mercy.example.org"}))
    assert line.front_for(named, saved=front) == {"host": "pc-mercy.example.org", "key": front["key"]}


@pytest.fixture
def front(tmp_path, monkeypatch):
    found = Front(tmp_path)
    monkeypatch.setattr(reach, "CONNECT", found.connect)
    monkeypatch.setattr(reach, "online", lambda *_: True)
    monkeypatch.setattr(reach, "config_of", lambda *a, **k: None)
    yield found
    found.close()


def told(value, **facts) -> dict:
    return questions.check("server", value, {}, a_pc(**facts))


def test_the_server_answers_and_gets_the_key_and_the_join_secret(front):
    answer = told(server_line(front.sha256))
    assert answer["ok"] and answer["text"].startswith("✓ Your server answers. This PC gets the address https://pc-")
    assert "nobody else can take it" in answer["text"]
    (heard,) = front.heard
    assert heard["join"] == JOIN and heard["host"] == answer["found"]["host"] and len(heard["key"]) == 64
    assert heard["key"] not in json.dumps(answer)


def test_a_server_with_another_certificate_hears_nothing(front):
    answer = told(server_line("0" * 64))
    assert answer["text"] == "The server that answers is not yours. Nothing was sent." and front.heard == []


@pytest.mark.parametrize("why, begins", [
    ("full", "Your server has 50 PCs"), ("blocked", "This PC is blocked"),
    ("", "The server does not take this PC"), ("nonsense", "The server does not take this PC")])
def test_why_a_server_does_not_take_this_pc(front, why, begins):
    front.answer = {"ok": False, "why": why} if why else {}
    answer = told(server_line(front.sha256))
    assert not answer["ok"] and answer["text"].startswith(begins)


def test_many_new_pcs_within_an_hour_is_a_note_and_the_setup_goes_on(front):
    front.answer = {"ok": False, "why": "limit"}
    answer = told(server_line(front.sha256))
    assert answer["ok"] and answer["level"] == "note" and answer["text"].endswith("It goes on by itself.")


def test_a_name_given_by_hand_is_entered_at_the_server_first(front):
    front.answer = {}
    answer = told(server_line(front.sha256, pc={"host": "pc-lab.example.org"}))
    assert answer["found"]["command"].startswith("python3 vpc/server/keys.py --pc-hash pc-lab.example.org=")


def test_a_name_of_a_running_pc_is_not_taken(front, monkeypatch):
    monkeypatch.setattr(reach, "config_of", lambda *a, **k: {"pc": "mercy", "pcs": []})
    answer = told(server_line(front.sha256, pc={"host": "pc-mercy.example.org"}))
    assert "belongs to a PC that is running" in answer["text"] and front.heard == []


def test_the_server_is_down_or_the_pc_has_no_network(front, monkeypatch):
    front.close()
    assert told(server_line(front.sha256))["text"] == "Your server (pc.example.org) does not answer."
    monkeypatch.setattr(reach, "online", lambda *_: False)
    assert told(server_line(front.sha256))["text"] == reach.NO_NETWORK


def test_an_address_alone_is_told_what_is_there(front, monkeypatch):
    monkeypatch.setattr(reach, "is_front", lambda name, *_: name == "pc.example.org")
    assert told("https://pc-abc.example.org/x")["text"].startswith("Your server is there, but it does not know")
    assert told("example.net")["text"].startswith("No Docketrun Assist server answers at example.net.")
    assert told("not an address")["text"].startswith("That is no address.")
    monkeypatch.setattr(reach, "config_of", lambda *a, **k: {"pc": "mercy", "pcs": []})
    assert told("mercy.example.org")["text"].startswith("This is the address of mercy.")


def test_nothing_pasted_opens_the_box_and_the_kept_address_stays(front):
    box = told("")
    assert not box["ok"] and box["found"]["box"] == "no_address" and "Without an address" in box["text"]
    assert told({"no_address": True})["ok"]
    assert told("", installed={"form": "app"})["text"].endswith("remove the app and set up again.")
    assert told({"kept": True}, kept={"host": "pc-k.example.org"})["found"]["host"] == "pc-k.example.org"
    assert not told({"kept": True})["ok"]
    assert "does not answer" not in told(invitation(front=None, domain=None, join=None))["text"]
    assert told(invitation(front=None, domain=None, join=None))["text"].startswith("This invitation brings no server")
