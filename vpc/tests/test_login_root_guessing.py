"""Signing in with name and password (contracts 25.2): a recorded, altered or replayed login opens nothing, a wrong
name costs what a wrong password costs, a try is on the disk before it is checked, and strangers who guess from many
addresses do not shut him out."""
import asyncio
import json
import threading

from vpc.common.protocol import VpcError
from vpc.root import store
from vpc.root.auth import login as login_module
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootlogin import (PASSWORD, USER, WRONG, browser_of, fields, sign_in, signed_in,
                                          with_login)


@scenario
async def test_signing_in_gives_a_browser_that_may_only_look(lab):
    async with lab() as it:
        await with_login(it)
        web = await signed_in(it)
        entry = it.core.devices.all[web.device]
        assert entry["door"] == "web" and entry["control"] is False and entry["login"]["round"] == 1
        check = await it.op("check", sid=web.sid)
        assert (check["unlocked"], check["control"], check["first"], check["login"]) == (False, False, "phone", True)
        assert check["look_until"] > it.core.clock.wall() + 29 * 86400
        await it.settle(lambda: any("signed in at mercy with your password. It can look, not control." in text
                                    for text in it.telegram.texts()))
        assert it.audit("login") and PASSWORD not in json.dumps(it.audit())


@scenario
async def test_a_recorded_altered_or_replayed_login_opens_nothing(lab):
    async with lab() as it:
        await with_login(it)
        web, thief = browser_of(it), browser_of(it, "thief", "198.51.100.7")
        recorded = await fields(it, web)
        web.device = (await it.op("login", **recorded))["device"]
        await refused(it.op("login", **recorded), "bad_args")          # the nonce counts once
        later = await fields(it, web)
        mine = await fields(it, thief, password=WRONG)
        for altered, code in (
                ({**later, "seal": recorded["seal"]}, "bad_args"),          # sealed for another socket
                ({**mine, "seal": recorded["seal"], "nonce": (await it.op("nonce"))["nonce"]}, "bad_signature"),
                ({**(await fields(it, web)), "origin": "https://elsewhere.example"}, "wrong_login")):
            await refused(it.op("login", **altered), code)
        # his sealed words with the thief's own signature: they are bound to his browser's key
        stolen = await fields(it, thief)
        stolen["seal"] = (await fields(it, web, nonce=stolen["nonce"]))["seal"]
        await refused(it.op("login", **stolen), "bad_args")
        assert [e["id"] for e in it.core.devices.all.values() if e["door"] == "web"] == [web.device]


@scenario
async def test_a_wrong_name_costs_what_a_wrong_password_costs(lab, monkeypatch):
    made = []
    real = login_module._derive
    monkeypatch.setattr(login_module, "_derive", lambda *a: made.append(a[3:]) or real(*a))
    async with lab() as it:
        await it.ready()
        nobody = browser_of(it, "nobody", "198.51.100.1")
        before = await refused(sign_in(it, nobody), "wrong_login")        # no web login is set at all
        await it.admin("login_set", user=USER, password=PASSWORD)
        made.clear()
        name = await refused(sign_in(it, browser_of(it, "a", "198.51.100.2"), user="nobody_here"), "wrong_login")
        word = await refused(sign_in(it, browser_of(it, "b", "198.51.100.3"), password=WRONG), "wrong_login")
        assert name.msg == word.msg == before.msg and name.extra == word.extra
        assert len(made) == 2 and made[0] == made[1]                      # one hash each, of the same cost
        assert len(it.core.guesses.data["places"]) == 2                   # the new password emptied the first count


@scenario
async def test_a_try_is_on_the_disk_before_it_is_checked(lab, monkeypatch):
    seen = []
    real = login_module._derive

    async with lab() as it:
        await with_login(it)

        def looking(*args):
            on_disk = json.loads(it.core.guesses.path.read_text())
            seen.append(len(on_disk["places"].get("192.0.2.10", [])))
            return real(*args)
        monkeypatch.setattr(login_module, "_derive", looking)
        await refused(sign_in(it, browser_of(it), password=WRONG), "wrong_login")
        assert seen == [1]

        def full(path, data, *more):
            raise VpcError("failed", "The disk is full.")
        monkeypatch.setattr(store, "write", full)
        await refused(sign_in(it, browser_of(it, "other", "192.0.2.11")), "failed")
        assert seen == [1]                                                # nothing is checked that is not counted


@scenario
async def test_a_slow_password_hash_holds_up_neither_a_pin_nor_the_service(lab, monkeypatch):
    hashing, go_on = threading.Event(), threading.Event()
    real = login_module._derive

    def slow(*args):
        hashing.set()
        go_on.wait(20)
        return real(*args)
    async with lab() as it:
        phone = await with_login(it)
        monkeypatch.setattr(login_module, "_derive", slow)
        trying = asyncio.ensure_future(sign_in(it, browser_of(it), password=WRONG))
        while not hashing.is_set():
            await asyncio.sleep(0.01)
        await phone.act("auth.lock", {})
        await asyncio.wait_for(phone.unlock(), 10)
        assert not trying.done()
        go_on.set()
        await refused(trying, "wrong_login")


@scenario
async def test_guessing_from_many_addresses_does_not_shut_him_out(lab):
    async with lab() as it:
        await with_login(it)
        for number in range(12):
            stranger = browser_of(it, f"s{number}", f"198.51.{number}.1")
            for _ in range(5):
                await refused(sign_in(it, stranger, password=WRONG), "wrong_login")
            await refused(sign_in(it, stranger), "busy")        # that address has had its five, the right word or not
        error = await refused(sign_in(it, browser_of(it, "late", "198.51.99.1")), "busy")
        assert error.extra["why"] in ("minutes", "day") and it.core.guesses.closed_until()
        await sign_in(it, browser_of(it, "his", "203.0.113.7"))           # where his phone is: that one he still has
        await it.settle(lambda: sum("Somebody is trying passwords" in t for t in it.telegram.texts()) == 1)
        assert len(it.audit("login_fail")) == 20                          # the disk is not filled by a stranger
        it.pass_time(3601)
        it.core.audit.sweep()
        assert it.audit("login_fail")[-1]["detail"] == {"more": 40}


@scenario
async def test_the_counters_survive_a_restart_and_end_by_themselves(lab):
    async with lab() as it:
        await with_login(it)
        stranger = browser_of(it, "s", "198.51.100.5")
        for _ in range(5):
            await refused(sign_in(it, stranger, password=WRONG), "wrong_login")
        await it.again()
        await refused(sign_in(it, stranger), "busy")
        it.pass_time(601)
        await sign_in(it, stranger)
        assert "198.51.100.5" not in it.core.guesses.data["places"]        # right: the count is empty again


@scenario
async def test_the_digits_from_his_phone_open_one_unknown_place(lab):
    async with lab() as it:
        phone = await with_login(it)
        for number in range(12):
            for _ in range(5):
                await refused(sign_in(it, browser_of(it, f"s{number}", f"198.51.{number}.1"), password=WRONG),
                              "wrong_login")
        opened = (await phone.act("vpc.login.allow", {}))["result"]
        assert len(opened["code"]) == 8
        other = "0" * 8 if opened["code"] != "0" * 8 else "1" * 8
        await refused(sign_in(it, browser_of(it, "n", "192.0.2.200"), window=other), "busy")
        await sign_in(it, browser_of(it, "away", "192.0.2.201"), window=opened["code"])
        await refused(sign_in(it, browser_of(it, "too", "192.0.2.202"), window=opened["code"]), "busy")   # one place


@scenario
async def test_what_shuts_the_password_is_said_whatever_was_typed(lab):
    async with lab() as it:
        await with_login(it)
        web = browser_of(it)
        await it.admin("close_door")
        await refused(sign_in(it, web), "door_closed")
        it.core.store.edit_quietly("state", lambda new: new.update(door=True))
        await it.admin("off")
        assert "turned off" in (await refused(sign_in(it, web), "door_closed")).msg
        await it.admin("on")
        await it.admin("login_off")
        assert "switched off" in (await refused(sign_in(it, web, password=WRONG), "door_closed")).msg
        it.core.login.write(hold=1)
        await refused(sign_in(it, web), "login_held")


@scenario
async def test_a_clock_that_no_time_server_has_set_lets_nobody_in_with_the_password(lab):
    it = lab()
    it.settings["clock_synced"] = False
    async with it:
        await with_login(it)
        await refused(sign_in(it, browser_of(it)), "clock_wrong")
        assert (await it.admin("status"))["clock"] is False
