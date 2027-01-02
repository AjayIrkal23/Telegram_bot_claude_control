"""The web login through all layers (contracts 25; tests.md 2, scenario 25): a browser signs in through the front and the
door, only looks until a phone confirms it, gets to the second PC with a pass, and every way of taking the password away
reaches the sockets that are open. vpc-root, vpc-agent, door and front are the real programs; only the page is missing."""
import asyncio
import json

import pytest

from vpc.common import registry
from vpc.tests.data.login.world import (HOME, NEEDS_GO, OTHER, PASSWORD, PIN, USER, Web, act, admin, chat, phone,
                                        restart_root, run, there, told, trusted, with_pass, world)  # noqa: F401

pytestmark = NEEDS_GO
# signed ones, which vpc-root decides: valid arguments, so that the refusal is about who asks and nothing else
SIGNED = {"auth.pin.set": {}, "vpc.lock_all": {}, "vpc.devices.remove_browsers": {}, "vpc.login.off": {},
          "vpc.login.get": {}, "vpc.pair.code": {}, "vpc.web.approve": {"number": "12345678"},
          "vpc.web.door": {"open": True}, "term.root.new": {"cols": 80, "rows": 24}}


def test_a_browser_that_signed_in_looks_and_is_refused_everything_else(world):
    async def test():
        async with Web(world) as web:
            assert (await web.login())["t"] == "signed_in"
            ready = await web.auth()
            assert ready["device"]["control"] is False and ready["first"] == "phone" and ready["unlocked_until"] is None
            assert ready["look_until"] > 29 * 86400 and "temp" not in ready
            assert "signed in at mercy" in (await told(world, "with your password"))[0]["text"]
            assert (await web.ask("sub", topic="live", args={}))["ok"]
            assert "data" in await web.said("ev")
            refused = {topic: await web.ask("sub", topic=topic, args={})
                       for topic, level in registry.TOPICS.items() if level != "L"}
            assert {topic: got.get("code") for topic, got in refused.items()} == dict.fromkeys(refused, "locked")
            # everything that LOOK_ONLY does not name, the first PIN first: a code per action, so a gap names itself
            got = {}
            for name in ["auth.pin.set", *registry.load()]:
                if name not in registry.LOOK_ONLY:
                    got[name] = (await web.ask("req", act=name, args={})).get("code")
            assert got == dict.fromkeys(got, "need_phone") and len(got) > 200
            for name, args in SIGNED.items():
                assert (await web.signed(name, args)).get("code") == "need_phone", name
            passkey = {"cred_id": "a", "spki": "a", "alg": -7, "client_data": "a", "auth_data": "a"}
            assert (await web.signed("passkey_register", passkey))["code"] == "need_phone"
            assert (await web.unlock())["code"] == "need_phone"
            assert (await web.ask("bio_enroll", seal=web.seal(pin=PIN)))["code"] == "need_phone"
            got = await web.ask("login_pass", host=world.pcs[OTHER].host)
            assert (got["code"], got["msg"]) == ("not_shown", f"{HOME} gives no pass for that PC.")
    run(test())


def test_the_first_control_comes_from_the_phone_by_its_number(world):
    async def test():
        async with phone(world) as his, Web(world) as web:
            await web.signed_in()
            async with Web(world, same=web) as second:
                ready = await second.by_number(his)         # a second socket, the first goes on showing figures
                assert ready["t"] == "ready" and ready["device"]["control"] is True
                assert ready["unlocked_until"] and ready["look_until"]      # it keeps its login
                assert (await second.ask("req", act="vpc.prefs.set", args={"key": "pins", "value": "[]"}))["ok"]
                assert (await second.ask("sub", topic="devices", args={}))["ok"]
                rows = (await second.said("ev"))["data"]["rows"]
                assert [row["control"] for row in rows if row["this"]] == [True]
    run(test())


async def echoed(term, number: int) -> None:
    """Keys go in and what the shell answers comes out: the terminal is alive."""
    await term.send_bytes(f"echo alive-$(({number}+40))\n".encode())
    seen = b""
    while f"alive-{number + 40}".encode() not in seen:
        got = await term.receive(timeout=10)
        assert got.type.name in ("BINARY", "TEXT"), (got, seen)
        seen += got.data if got.type.name == "BINARY" else b""


async def later(world, socket: Web, times: int) -> None:
    """Time goes on in steps that are shorter than the idle lock, with somebody at the page."""
    for _ in range(times):
        world.later(800)
        await socket.ws.send_json({"t": "active"})
        await asyncio.sleep(1.2)                            # one round of what ends by itself


def test_a_pass_opens_the_other_pc_and_a_newer_one_keeps_the_terminal_open(world):
    async def test():
        async with Web(world) as web, phone(world) as mine, phone(world, OTHER) as theirs:
            await trusted(world, mine, theirs)
            await web.signed_in()
            async with there(world, web) as looking:
                ready = await with_pass(web, looking)
                assert ready["t"] == "ready" and ready["device"]["control"] is False and ready["first"] == "phone"
                assert ready["pc"]["name"] == OTHER and ready["unlocked_until"] is None
                assert (await looking.ask("req", act="net.ping", args={"host": "x"}))["code"] == "need_phone"
                assert (await looking.ask("sub", topic="live", args={}))["ok"]
            async with there(world, web) as other:
                assert (await other.by_code())["device"]["control"] is True      # confirmed by a code of that PC
                assert (await other.unlock())["ok"]
                made = await other.ask("req", act="term.new", args={"cols": 80, "rows": 24})
                attach = {"id": made["data"]["id"], "cols": 80, "rows": 24}
                ticket = (await other.ask("req", act="term.attach", args=attach))["data"]["ticket"]
                async with other.http.ws_connect(other.url("/ws/term"), headers={"Origin": other.origin}) as term:
                    await term.send_json({"ticket": ticket})
                    assert (await term.receive_json(timeout=10))["t"] == "ok"
                    await echoed(term, 1)
                    await later(world, other, 4)            # 53 minutes; the pass of the hour runs out at 60
                    newer = (await web.ask("login_pass", host=other.pc.host))["data"]["pass"]
                    renewed = await other.ask("pass", **{"pass": newer})
                    assert renewed["ok"] and renewed["data"]["look_until"] > ready["look_until"]
                    await later(world, other, 1)            # past the end of the first pass
                    assert not [m for m in other.seen if m["t"] == "locked"]
                    await echoed(term, 2)
                    await later(world, other, 4)            # and no newer one: the entry ends with its last pass
                    assert (await other.said("locked"))["reason"] == "login"
                    with pytest.raises((AssertionError, ConnectionError)):
                        await echoed(term, 3)
                assert (await other.ask("req", act="term.attach", args=attach))["code"] == "locked"
    run(test())


async def two_browsers(world):
    """One that only signed in, and one that a code has confirmed and that is unlocked."""
    looking = await (await Web(world).__aenter__()).signed_in()
    control = await (await Web(world).__aenter__()).signed_in()
    again = await Web(world, same=control).__aenter__()
    assert (await again.by_code())["device"]["control"] is True and (await again.unlock())["ok"]
    await control.http.close()
    return looking, again


async def gone(browser) -> None:
    """Told and cut: `locked` with the reason `revoked`, then the socket ends."""
    seen = await browser.ended()
    assert [m.get("reason") for m in seen if m["t"] == "locked"][-1:] == ["revoked"], seen
    await browser.http.close()


async def stays(browser) -> None:
    assert (await browser.ask("sub", topic="live", args={}))["ok"]


async def tries(world) -> str:
    async with Web(world) as fresh:
        answer = await fresh.login()
        return answer["t"] if answer["t"] == "signed_in" else f"{answer['code']}: {answer['msg']}"


def test_sign_out_not_me_a_new_password_off_and_a_closed_door_reach_the_open_sockets(world):
    async def test():
        async with phone(world) as his:
            # sign out: this browser alone, also while it only looks
            looking, control = await two_browsers(world)
            assert (await looking.signed("auth.signout"))["ok"]
            await gone(looking)
            await stays(control)
            # "Not me" through the real ctl: of an old round, and for a browser that has gone already
            async with Web(world) as away:
                await away.signed_in()
            assert await chat(world, HOME, "not_me", round=0) == {"done": "old"}
            await stays(control)
            assert await chat(world, HOME, "not_me", device=away.device, round=1) == {"done": "now"}
            await gone(control)
            await stays(his)                                # his phone never used the password
            assert (await tries(world)).startswith("login_held: ")
            assert await chat(world, HOME, "not_me", round=1) == {"done": "already"}
            # a new password ends `held`; the browser that sets it stays, the others go
            assert (await act(his, "vpc.login.set", user=USER, password=PASSWORD))["ok"]
            looking, control = await two_browsers(world)
            assert (await act(control, "vpc.login.set", user=USER, password=PASSWORD + " again"))["ok"]
            await gone(looking)
            await stays(control)
            # "sign out everywhere" from that browser: every browser of the password, his phone stays
            await admin(world, HOME, "login_set", user=USER, password=PASSWORD)
            await gone(control)                             # a password set at the PC: nobody stays
            looking, control = await two_browsers(world)
            assert (await control.signed("auth.signout", {"everywhere": True}))["ok"]
            await gone(looking)
            await gone(control)
            await stays(his)
            # the password switched off from the chat
            looking, control = await two_browsers(world)
            assert await chat(world, HOME, "login_off") is True
            await gone(looking)
            await gone(control)
            assert await tries(world) == "door_closed: The web login is switched off."
            # the browser door closed
            await admin(world, HOME, "login_set", user=USER, password=PASSWORD)
            looking, control = await two_browsers(world)
            assert await chat(world, HOME, "close_door") is True
            await gone(looking)
            await gone(control)
            assert (await tries(world)).startswith("door_closed: The door for browsers is closed.")
            await stays(his)
    run(test())


def test_the_files_of_the_second_pc_hold_neither_name_nor_password_nor_hash(world):
    async def test():
        async with Web(world) as web, phone(world) as mine, phone(world, OTHER) as theirs:
            await trusted(world, mine, theirs)
            await web.signed_in()
            async with there(world, web) as other:
                assert (await with_pass(web, other))["t"] == "ready"
        await restart_root(world, OTHER)                    # whatever it keeps is on its disk by now
    run(test())
    kept = json.loads((world.pcs[HOME].dir / "root/login.json").read_text())
    secrets = [USER, PASSWORD, kept["hash"], kept["salt"]]
    files = [p for p in (*world.pcs[OTHER].dir.rglob("*"), *world.dir.glob(f"{OTHER}-*.log")) if p.is_file()]
    assert any(p.name == "login.json" for p in files) and any(p.name.endswith(".log") for p in files)
    for path in files:
        data = path.read_bytes()
        assert not [word for word in secrets if word.encode() in data], path
    for path in world.pcs[HOME].dir.rglob("*"):             # and his own PC keeps the hash alone
        assert not path.is_file() or PASSWORD.encode() not in path.read_bytes(), path
    assert json.loads((world.pcs[OTHER].dir / "root/login.json").read_text())["trusts"]["host"] == world.pcs[HOME].host
