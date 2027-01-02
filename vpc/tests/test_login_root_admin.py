"""Around the web login: who may ask vpc-root for what, when a login may be set, how many browsers it lets into the list,
what he hears in the chat, the command `vpc` and the clock (contracts 8, 16, 25.1, 25.5)."""
import json
import os
import re
import time
import types

import pytest

from vpc.common.protocol import VpcError
from vpc.root import cli, ops
from vpc.root.clock import Clock
from vpc.tests.fixtures.rootdevices import PIN
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootlogin import PASSWORD, USER, browser_of, sign_in, signed_in, with_login
from vpc.tests.test_root_core_cli import vpc as command

WITHOUT_ROOT = {"status", "devices", "remove", "remove_browsers", "lock_all", "off", "deny_web", "close_door",
                "login_off", "not_me", "forget"}      # forget: a PC off the list takes access away (27.6)


def test_without_root_only_looking_and_taking_away_is_allowed():
    allowed = set()
    for cmd in {*ops.ADMIN, *ops.ROOT}:
        try:
            ops.find({"op": "admin", "cmd": cmd, "device": "x", "req": "x"}, root=False)
        except VpcError as error:
            if error.code != "refused":
                allowed.add(cmd)
        else:
            allowed.add(cmd)
    assert allowed == WITHOUT_ROOT
    with pytest.raises(VpcError, match="Only `sudo vpc login` does that"):
        ops.find({"op": "admin", "cmd": "login_set", "user": USER, "password": PASSWORD}, root=False)


@scenario
async def test_a_web_login_needs_a_pin_and_a_password_that_is_not_guessed_at_once(lab):
    async with lab() as it:
        assert "Set a PIN first" in (await refused(it.admin("login_set", user=USER, password=PASSWORD),
                                                   "need_pin_setup")).msg
        await it.admin("pin", new_pin=PIN)
        for user, password in (("AB", PASSWORD), (USER, "short"), (USER, "password123456")):
            await refused(it.admin("login_set", user=user, password=password), "bad_args")
        assert (await it.op("nonce"))["login"] is False
        await it.admin("login_set", user=USER, password=PASSWORD)
        assert (await it.op("nonce"))["login"] is True
        assert (await it.op("hello"))["switches"]["web_control"] == "phone"
        assert PASSWORD not in json.dumps(it.audit()) and PASSWORD not in it.core.login.path.read_text()


@scenario
async def test_a_shared_pc_that_belongs_with_one_of_his_own_has_no_web_login(lab):
    async with lab(shared=True) as it:
        await with_login(it)
        it.core.peers = types.SimpleNamespace(alone_with_mine=lambda: "mercy")
        assert "set the web login on mercy" in (await refused(it.admin("login_set", user=USER, password=PASSWORD),
                                                              "refused")).msg
        assert (await it.op("nonce"))["login"] is False
        await refused(sign_in(it, browser_of(it, page="girni")), "wrong_login")


@scenario
async def test_the_app_hears_that_such_a_pc_has_no_web_login_and_which_pc_has_the_say(lab):
    async with lab(shared=True) as it:
        phone = await with_login(it)
        got = (await phone.act("vpc.login.get", {}))["result"]
        assert (got["set"], got["belongs_to"], got["user"]) == (True, None, USER)
        it.core.peers = types.SimpleNamespace(alone_with_mine=lambda: "mercy")
        got = (await phone.act("vpc.login.get", {}))["result"]
        assert (got["set"], got["belongs_to"], got["user"]) == (False, "mercy", USER)    # `user`: there was one here


@scenario
async def test_a_browser_looks_no_longer_once_the_shared_pc_belongs_with_one_of_his_own(lab):
    async with lab(shared=True) as it:
        await with_login(it)
        web = browser_of(it, page="girni")
        await sign_in(it, web)
        assert (await web.auth())["look_until"]
        it.core.peers = types.SimpleNamespace(alone_with_mine=lambda: "mercy")
        it.core.sessions.sweep()
        assert {"event": "locked", "sid": web.sid, "reason": "login"} in it.events
        assert (await web.auth())["look_until"] is None


@scenario
async def test_browsers_that_only_signed_in_cannot_fill_the_list(lab):
    async with lab(switches={"max_browsers": 2}) as it:
        await with_login(it)
        first = await signed_in(it, "one", "192.0.2.1")
        it.pass_time(60)
        await signed_in(it, "two", "192.0.2.2")
        it.pass_time(60)
        await signed_in(it, "three", "192.0.2.3")                          # the one unused longest goes
        assert first.device not in it.core.devices.all
        assert len([e for e in it.core.devices.all.values() if e["door"] == "web"]) == 2
        for entry in list(it.core.devices.all.values()):
            it.core.devices.change(entry["id"], control=True)
        await refused(sign_in(it, browser_of(it, "four", "192.0.2.4")), "refused")


@scenario
async def test_a_lowered_limit_lets_no_new_browser_in_and_takes_none_away(lab):
    async with lab(switches={"max_browsers": 3}) as it:
        await with_login(it)
        held = [(await signed_in(it, name, f"192.0.2.{number}")).device
                for number, name in enumerate(("one", "two", "three"), 1)]
        it.core.config.switches["max_browsers"] = 2
        await refused(sign_in(it, browser_of(it, "four", "192.0.2.9")), "refused")
        assert all(device in it.core.devices.all for device in held)


@scenario
async def test_he_hears_of_the_pin_the_login_and_new_browsers_and_can_answer(lab):
    async with lab() as it:
        await it.admin("pin", new_pin=PIN)
        await it.admin("login_set", user=USER, password=PASSWORD)
        for number in range(7):
            await sign_in(it, browser_of(it, f"n{number}", f"192.0.2.{number + 1}"))
        await it.settle(lambda: sum("signed in at" in t or "More browsers" in t for t in it.telegram.texts()) == 6)
        texts = it.telegram.texts()
        assert any(re.search(r"More browsers signed in, the last one .*Chrome.*\. Look at Paired devices\.", t) for t in texts)
        assert any("The PIN of mercy was set." in t for t in texts)
        assert any("The web login of mercy was set." in t for t in texts)
        assert sum("signed in at" in t for t in texts) == 5 and sum("More browsers" in t for t in texts) == 1
        buttons = [b["callback_data"] for _, body in it.telegram.calls
                   for row in body.get("reply_markup", {}).get("inline_keyboard", []) for b in row
                   if b.get("callback_data", "").startswith("vpc:notme")]
        assert "vpc:notme:mercy::1" in buttons                              # set anew: nothing but the password
        assert all(len(b) <= 64 for b in buttons) and any(b.endswith(":1") and "::" not in b for b in buttons)
        it.core.notices.guessing()
        it.core.notices.pc_joined("girni", "pc-girni.docketrun.in")
        it.core.notices.pc_left("girni")
        it.core.notices.login_ended("mercy")
        await it.settle(lambda: any("belongs to it now" in t for t in it.telegram.texts()))
        keys = [b for _, body in it.telegram.calls for row in body.get("reply_markup", {}).get("inline_keyboard", [])
                for b in row]
        assert {"vpc:loginoff:mercy", "vpc:closedoor:mercy"} <= {b.get("callback_data") for b in keys}
        assert any(b.get("web_app", {}).get("url") == "https://pc.docketrun.in/tg/?pc=mercy&view=app" for b in keys)


@scenario
async def test_the_command_says_and_switches_off_the_web_login(lab):
    async with lab() as it:
        await with_login(it)
        code, out, _ = await command(it, "status")
        assert code == 0 and "web login:         set\n" in out
        code, out, _ = await command(it, "login", "off")
        assert code == 0 and "off" in out and it.core.login.is_set is False
        assert "web login:         off\n" in (await command(it, "status"))[1]
        key = "ab" * 32
        (it.folder / "agent.json").write_text(json.dumps({"host": "pc-x.docketrun.in", "front": {"key": key}}))
        code, out, _ = await command(it, "status", "--front", VPC_AGENT_CONFIG=str(it.folder / "agent.json"))
        assert code == 0 and key not in out and out.startswith("pc-x.docketrun.in=") and len(out.split("=")[1]) == 65
        code, _, err = await command(it, "status", "--front", VPC_AGENT_CONFIG=str(it.folder / "none.json"))
        assert code == 1 and "no key of its own" in err


class Gone(Exception):
    pass


def test_setup_goes_to_the_installer_before_any_setting_is_read(monkeypatch):
    seen = []

    def execv(path, argv):
        seen.append([path, *argv])
        raise Gone
    monkeypatch.setattr(cli.os, "execv", execv)
    monkeypatch.setattr(cli.settings, "load", lambda: pytest.fail("settings were read"))
    with pytest.raises(Gone):
        cli.main(["setup", "--repair"])
    assert seen == [["/usr/bin/python3", "/usr/bin/python3", "-I", "-B", "/opt/vpc/install/main.py", "--repair"]]


def test_the_password_is_typed_twice_without_an_echo(monkeypatch, capsys):
    asked, typed = [], iter([PASSWORD, PASSWORD, PASSWORD, "not the same one"])
    monkeypatch.setattr(cli, "admin", lambda cmd, **more: asked.append((cmd, more)))
    monkeypatch.setattr("builtins.input", lambda *_: USER)
    monkeypatch.setattr(cli.getpass, "getpass", lambda *_: next(typed))
    assert cli.main(["login"]) == 0 and asked == [("login_set", {"user": USER, "password": PASSWORD})]
    assert cli.main(["login"]) == 1 and len(asked) == 1
    assert PASSWORD not in "".join(capsys.readouterr())


def test_the_first_answer_of_a_time_server_moves_a_clock_that_was_behind(tmp_path):
    state = types.SimpleNamespace(off=0.0, synced=False)
    clock = Clock(synced=lambda: state.synced)
    clock.wall = lambda: time.time() + state.off
    state.off = 3600
    clock.look()
    assert clock.wall() - clock.now() > 3500                    # no time server yet: it stays
    state.synced = True
    clock.look()
    assert abs(clock.now() - clock.wall()) < 1                  # behind: moved at once
    state.off = 7200
    clock.look()
    assert clock.wall() - clock.now() > 3500                    # later jumps end no wait early
    test_mode = Clock(str(tmp_path / "offset"), told=False)
    assert test_mode.synced() is False and Clock(str(tmp_path / "offset")).synced() is True
    assert os.path.basename(cli.SETUP[-1]) == "main.py"
