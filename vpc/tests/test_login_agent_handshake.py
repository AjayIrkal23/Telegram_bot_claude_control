"""The web login's messages through the agent (contracts 25.2, 25.3, 5.1 to 5.3): what goes to vpc-root, what comes back,
and the files that agent.json names."""
import asyncio
import json

import aiohttp
import pytest
from test_agent_core_world import ORIGIN, World, in_world

from vpc.agent.context import VpcError
from vpc.common import registry

OTHER = "https://pc-girni.docketrun.in"


def browser_entry(w, control: bool = False, own: bool = True, look: float | None = 3600, **more):
    """vpc-root answers `auth` as for a browser that signed in: with `look` it may look for so many seconds."""
    w.root.devices["laptop"] |= {"control": control, "own": own}

    def auth(message):
        until = None if look is None else w.app.clock.now() + look
        return w.root.op_auth(message) | {"look_until": until, "first": None if control else "phone", "epoch": "e1"} | more
    w.root.answers["auth"] = auth


def fields(call: dict) -> dict:
    return {key: value for key, value in call.items() if key not in ("id", "op")}


@in_world()
async def test_a_login_and_the_auth_after_it_go_over_one_socket(w):
    w.root.answers["nonce"] = {"nonce": "n1", "login": True, "root_pub": "R"}
    w.root.answers["login"] = {"device": "laptop"}
    browser_entry(w, own=False)
    b = await w.visitor()
    assert b.hello["login"] is True and b.hello["root_pub"] == "R" and b.hello["nonce"] == "n1"
    seal = {"sealed": 1}
    await b.send(t="login", pub="P", sig="S", browser="chrome", os="linux", own=False, seal=seal, window="12345678",
                 extra="dropped")
    assert await b.kind("signed_in") == {"t": "signed_in", "device": "laptop"}
    assert fields(w.root.of("login")[0]) == {
        "nonce": "n1", "pub": "P", "sig": "S", "browser": "chrome", "os": "linux", "own": False, "seal": seal,
        "window": "12345678", "addr": "203.0.113.9:5000", "origin": ORIGIN}
    await b.send(t="auth", device="laptop", sig="s", platform="browser")
    ready = await b.kind("ready")
    assert w.root.of("auth")[0]["nonce"] == "n1"
    assert ready["unlocked_until"] is None and ready["look_until"] > 0 and ready["first"] == "phone"
    assert ready["device"]["control"] is False and ready["temp"] is True and ready["epoch"] == "e1"


@in_world()
async def test_a_wrong_password_ends_the_socket(w):
    w.root.answers["login"] = VpcError("wrong_login", "Name or password is wrong.")
    b = await w.visitor()
    await b.send(t="login", pub="P", sig="S", browser="chrome", os="linux", own=True, seal={})
    assert await b.kind("refused") == {"t": "refused", "code": "wrong_login", "msg": "Name or password is wrong.",
                                       "extra": {}}
    assert await b.closed() == 4001


@in_world()
async def test_a_login_that_waits_its_turn_is_not_cut(w):
    async def slow(message):
        w.later(30)                             # far past the 10 s for the next message
        await asyncio.sleep(0.2)
        return {"device": "laptop"}
    w.root.answers["login"] = slow
    b = await w.visitor()
    await b.send(t="login", pub="P", sig="S", browser="chrome", os="linux", own=True, seal={})
    assert (await b.kind("signed_in"))["device"] == "laptop"
    w.later(11)                                 # from then on the auth has 10 s
    assert await b.closed() == 4008


@in_world()
async def test_the_new_fields_go_on_to_vpc_root(w):
    w.root.answers["auth"] = VpcError("pass_refused", "Sign in again at the other PC.", {"why": "old"})
    b = await w.visitor()
    await b.send(t="auth", device="d", sig="s", platform="browser", pub="P", **{"pass": "TOKEN"})
    assert (await b.kind("refused"))["extra"] == {"why": "old"}
    asked = w.root.of("auth")[0]
    assert (asked["pub"], asked["pass"]) == ("P", "TOKEN")
    w.root.answers["pair"] = {"device": "d", "root_pub": "R", "mac": "m"}
    b = await w.visitor()
    await b.send(t="pair", pub="P", label="l", platform="browser", mac="m", own=False)
    await b.kind("paired")
    assert w.root.of("pair")[0]["own"] is False
    w.root.answers["web_begin"] = {"req": "r", "n_a": "x", "expires": w.app.clock.now() + 60}
    b = await w.visitor()
    await b.send(t="web_begin", pub="P", commit="c", window="12345678")
    await b.kind("web_challenge")
    assert w.root.of("web_begin")[0]["window"] == "12345678"


def test_the_pages_of_the_list_and_of_this_pc_are_read_again_when_they_change(tmp_path):
    pcs, page = tmp_path / "pcs.json", tmp_path / "page.json"
    pcs.write_text(json.dumps({"origins": [ORIGIN], "peers": []}))
    page.write_text(json.dumps({"build": "p.1", "caa": False}))

    async def run():
        async with World(pcs=str(pcs), page=str(page)) as w:
            first = await w.browser()
            assert first.ready["build"] == "p.1" and first.ready["pc"]["caa"] is False
            with pytest.raises(aiohttp.WSServerHandshakeError) as refused:
                await w.socket(origin=OTHER)
            assert refused.value.status == 403
            pcs.write_text(json.dumps({"origins": [ORIGIN, OTHER], "peers": []}))
            page.write_text(json.dumps({"build": "page.two", "caa": True}))
            second = await w.browser("laptop", origin=OTHER)
            assert second.ready["build"] == "page.two" and second.ready["pc"]["caa"] is True
    asyncio.run(run())


def test_a_pc_without_a_desktop_offers_no_page_of_one(tmp_path):
    (tmp_path / "caps.json").write_text(json.dumps({"gnome": False, "sound_out": False, "printing": False}))

    async def settings(ctx, args):
        return []

    async def run():
        async with World(fixtures=str(tmp_path), areas={"x": {"HANDLERS": {
                "windows.activate": settings, "settings.list": settings, "sound.test": settings, "print.testpage": settings,
                "apps.icons": settings, "settings.set": settings, "settings.index": settings}}}) as w:
            b = await w.browser(unlocked=True)
            assert not set(b.ready["pages"]) & set(registry.DESKTOP_PAGES)
            # the whole group Desktop: online accounts belong to one, and Face Guard locks a screen
            assert not {"accounts", "guard"} & set(b.ready["pages"]) and {"sound", "printers"} <= set(b.ready["pages"])
            none = {"ok": False, "code": "not_supported", "msg": "mercy has no desktop."}
            for act, args in (("apps.icons", {"ids": []}), ("settings.list", {"panel": "mouse"}),
                              ("settings.list", {"panel": "accounts"}), ("settings.set", {"id": "mouse.speed", "value": "1"})):
                answer = await b.req(act, **args)
                assert {key: answer[key] for key in none} == none, act
            assert (await b.req("settings.list", panel="power"))["ok"]
            assert (await b.req("settings.index"))["ok"]
            assert b.ready["caps"]["sound_out"] is False and b.ready["caps"]["printing"] is False
            gone = await b.req("sound.test", ref="1", side="left")
            assert (gone["code"], gone["msg"]) == ("not_supported", "mercy has no sound card.")
            paper = await b.req("print.testpage", printer="p")
            assert paper["msg"] == "mercy has no print service."
    asyncio.run(run())
