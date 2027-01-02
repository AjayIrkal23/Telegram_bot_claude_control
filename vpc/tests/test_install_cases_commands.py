"""The rows of the commands and of the chat's files without a machine: `vpc devices` quotes a name with an apostrophe in
double quotes, a command of the chat opens a page of the PC he is on only once he has tapped it, and a file he sends is
one that the stand-in Telegram hands out."""
import asyncio
import hashlib
import importlib
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from faketelegram import FakeTelegram

from vpc.common.files import telegram as bot_api

commands = importlib.import_module("vpc.tests.machines.cases.commands")
chat_files = importlib.import_module("vpc.tests.data.transfer.chat")


def test_the_file_he_sends_in_the_chat_can_be_fetched(monkeypatch):
    async def drawn(*_, **__):
        return {"reply_markup": {"inline_keyboard": [[{"text": "From Telegram", "callback_data": "fi:x:in"}]]}}
    monkeypatch.setattr(chat_files, "drawn", drawn)

    async def play():
        async with FakeTelegram() as telegram:
            telegram.sent.append({"message_id": 9})
            await chat_files.from_chat(SimpleNamespace(s=SimpleNamespace(telegram=telegram, who={"owner": 7})), "a.bin",
                                       b"made up")
            monkeypatch.setattr(bot_api, "API", telegram.url)
            assert [(await asyncio.to_thread(bot_api.fetch, "1:x", ident))[0] for ident in telegram.files] == [b"made up"]
    asyncio.run(play())


def test_an_installed_version_is_read_as_it_lies_below_opt_vpc(tmp_path):
    """/opt/vpc holds `vpc/` and, beside it, `install/`: the check of the killed setup has to import it from there."""
    killed = importlib.import_module("vpc.tests.machines.cases.disasters_killed")
    source = Path(__file__).resolve().parent.parent / "install"
    files = {}
    for rel, text in (("install/__init__.py", ""), ("install/releasefile.py", (source / "releasefile.py").read_text("utf-8")),
                      ("vpc/changes.json", "[]")):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, "utf-8")
        files[rel] = hashlib.sha256(text.encode()).hexdigest()
    (tmp_path / "release.json").write_text(json.dumps({"build": "2026-12-25.1", "files": files}), "utf-8")
    command = killed.WHOLE.replace("/opt/vpc", str(tmp_path)).replace("/usr/bin/python3", sys.executable)
    said = subprocess.run(["sh", "-c", command], capture_output=True, text=True, timeout=60)
    assert said.stdout == "whole 2026-12-25.1\n", said.stderr[-400:]


@pytest.mark.parametrize("state, step, struck", [("done", 1, "the kill did not strike"), ("done", 55, None),
                                                 ("running", 1, 1)])
def test_a_setup_that_was_not_killed_is_not_taken_for_a_killed_one(state, step, struck):
    """A kill that does not reach the unit leaves the setup to run to its end; only at the last step may it come late."""
    killed = importlib.import_module("vpc.tests.machines.cases.disasters_killed")
    said = {killed.STRUCK: json.dumps({"step": step, "of": 55}), killed.BUSY: "", killed.STATE: json.dumps({"state": state})}

    async def run(command, **_):
        return 0, said[command], ""
    world = SimpleNamespace(m=SimpleNamespace(run=run))
    if isinstance(struck, str):
        with pytest.raises(AssertionError, match=struck):
            asyncio.run(killed.struck(world))
    else:
        found = asyncio.run(killed.struck(world))
        assert found and found["step"] == struck if struck else found is None


def test_a_watcher_that_never_strikes_is_no_row_that_works(tmp_path):
    """No kill at all leaves the list at step 1, the last one that the case knows of."""
    killed = importlib.import_module("vpc.tests.machines.cases.disasters_killed")
    out = [{"step": 1, "way": way, "struck": None, "left": []} for way in ("back", "resume")]
    with pytest.raises(AssertionError, match="never struck"):
        asyncio.run(killed.both_ways(SimpleNamespace(out=tmp_path), out))


def test_a_kill_between_the_two_looks_is_not_taken_for_a_run_that_ended():
    """The note of the kill and the program that it killed are asked one after the other."""
    killed = importlib.import_module("vpc.tests.machines.cases.disasters_killed")
    said = {killed.STRUCK: ["", json.dumps({"step": 8, "of": 55})], killed.BUSY: [""], killed.STATE: ['{"state": "running"}']}

    async def run(command, **_):
        answers = said[command]
        return 0, answers.pop(0) if len(answers) > 1 else answers[0], ""
    assert asyncio.run(killed.struck(SimpleNamespace(m=SimpleNamespace(run=run))))["step"] == 8


def test_after_a_removal_the_program_is_there_again_for_the_next_run(monkeypatch):
    """`--remove --purge` takes the package with it; the next step's setup needs it."""
    killed = importlib.import_module("vpc.tests.machines.cases.disasters_killed")
    done = []

    async def nothing(*_):
        return None

    async def setup(world, *words, **_):
        done.append(words[0])

    async def opened(world):
        done.append("opened")

    async def state(_):
        return {"files": set(), "units": set(), "packages": set()}
    for name, fake in (("struck", nothing), ("works", nothing), ("setup", setup), ("state", state)):
        monkeypatch.setattr(killed, name, fake)
    monkeypatch.setattr(killed.flows, "opened", opened)
    asyncio.run(killed.one_way(SimpleNamespace(m=None), asyncio.run(state(None)), 2, "resume"))
    assert done == ["--remove", "opened"]


def test_the_kill_is_one_that_the_systemd_of_every_machine_takes():
    """`--kill-whom` is new in systemd 252, and 22.04 has 249: there it kills nothing and says so to nobody."""
    killed = importlib.import_module("vpc.tests.machines.cases.disasters_killed")
    assert '"systemctl", "kill", "-s", "KILL", "vpc-setup.service"' in killed.WATCHER


def test_the_new_token_s_bot_is_the_one_of_its_number(monkeypatch, tmp_path):
    """The stand-in answers getMe with the number of the token (`standin.py`), as Telegram does."""
    sharing = importlib.import_module("vpc.tests.machines.cases.sharing")

    async def told(*_):
        return "active\n2"

    async def sh(*_, **__):
        return "[1000001]"
    monkeypatch.setattr(sharing, "told", told)
    monkeypatch.setattr(sharing, "sh", sh)
    world = SimpleNamespace(m=None, out=tmp_path, s=SimpleNamespace(who={"token": "1000001:made-up"}))
    asyncio.run(sharing.CASES["vpc.bot.set"].proof(world, ("1\nactive", {"username": "fake_bot"})))


def test_a_device_whose_name_has_an_apostrophe_is_removed(monkeypatch):
    ran = []

    async def sh(m, command, *_, **__):
        ran.append(command)
        return "f0b452c4  \"Ajay's phone\"  browser, phone    'https://pc'  2026-12-25 12:42:13\n1 paired."

    async def act(*_):
        return {}
    monkeypatch.setattr(commands, "sh", sh)
    asyncio.run(commands.remove(SimpleNamespace(m=None, d=SimpleNamespace(act=act))))
    assert ran[-1] == "vpc remove f0b452c4"


def test_a_command_of_the_chat_is_sent_once_he_is_on_the_pc(monkeypatch):
    done = []
    told = SimpleNamespace(asked=[], sent=[{"message_id": 5}], tap=lambda data, panel, user: done.append((data, panel)))

    def say(text, owner):
        done.append(text)
        keys = {"inline_keyboard": [[{"text": "benchbox", "callback_data": "m:x"}]]}
        told.asked += [(0, "sendmessage", {"text": "asking benchbox"}),        # the button comes once the PC has answered
                       (1, "editmessagetext", {"text": "Which PC?", "reply_markup": keys})]
    told.say = say

    async def chat(world, text, *needles):
        done.append(text)
        return {}

    async def drawn(*_, **__):
        return {}
    world = SimpleNamespace(s=SimpleNamespace(telegram=told, who={"pc": "benchbox", "owner": 7}))
    monkeypatch.setattr(commands, "chat", chat)
    monkeypatch.setattr(commands, "drawn", drawn, raising=False)
    for row in ("cmd.chat.projects", "cmd.chat.sessions"):
        done.clear()
        asyncio.run(commands.CASES[row].do(world))
        assert done == ["/start", ("m:x", 5), f"/{row.rsplit('.', 1)[1]}"]
