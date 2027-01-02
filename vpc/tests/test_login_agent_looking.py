"""A browser that only signed in (contracts 25.2 to 25.4): it sees level L and nothing more, until its login ends."""
import asyncio

from test_agent_core_world import eventually, in_world
from test_login_agent_handshake import browser_entry

from vpc.agent.context import Topic
from vpc.common import registry

RAN: list[str] = []


async def _figures(ctx, args):
    return {"n": len(RAN)}


def _handler(act):
    async def run(ctx, args):
        RAN.append(act)
        return {}
    return run


AREA = {"TOPICS": {"live": Topic(0.02, _figures), "services": Topic(0.02, _figures)},
        "HANDLERS": {act: _handler(act) for act in ("net.history", "speed.history", "speed.run", "net.ping",
                                                    "settings.list")}}
ABOVE = {"act": "settings.list", "args": {"panel": "power"}}   # level U


async def watching(b, topic: str = "live") -> int:
    answer = await b.ask("sub", topic=topic)
    assert answer["ok"], answer
    await b.until(lambda m: m["t"] == "ev" and m["id"] == answer["id"])
    return answer["id"]


async def silence(b, number: int) -> None:
    """Nothing of that topic comes any more."""
    b.seen = [m for m in b.seen if not (m["t"] == "ev" and m["id"] == number)]
    await asyncio.sleep(0.1)
    while True:                                 # what was under way before
        try:
            await b.until(lambda m: m["t"] == "ev" and m["id"] == number, 0.05)
        except asyncio.TimeoutError:
            break
    await b.nothing(lambda m: m["t"] == "ev" and m["id"] == number)


@in_world(areas={"x": AREA})
async def test_every_other_action_needs_the_phone(w):
    browser_entry(w)
    b = await w.browser("laptop")
    assert b.ready["unlocked_until"] is None
    refused = []
    for act in registry.load():
        answer = await b.ask("req", act=act, args={})
        if answer.get("code") != "need_phone":
            refused.append(act)
    assert set(refused) == registry.LOOK_ONLY
    assert set(RAN) <= registry.LOOK_ONLY
    ping = await b.req("net.ping", host="x")
    assert ping["msg"] == "This browser may only look. Confirm it on your phone first."


@in_world(areas={"x": AREA})
async def test_it_watches_level_l_and_nothing_above(w):
    browser_entry(w)
    b = await w.browser("laptop")
    await watching(b)
    above = await b.ask("sub", topic="services")
    assert (above["ok"], above["code"]) == (False, "locked")


@in_world(areas={"x": AREA})
async def test_one_that_was_confirmed_runs_level_l_and_unlocks_for_the_rest(w):
    browser_entry(w, control=True)
    b = await w.browser("laptop")
    RAN.clear()
    assert (await b.req("speed.run"))["ok"] and RAN == ["speed.run"]
    assert (await b.ask("req", **ABOVE))["code"] == "locked"
    assert (await b.ask("unlock", seal={}))["ok"]
    assert (await b.ask("req", **ABOVE))["ok"]


@in_world(areas={"x": AREA})
async def test_an_unlock_of_a_pc_with_the_pin_way_gives_control(w):
    browser_entry(w)                            # `control` is "pin" there: vpc-root lets the unlock through
    b = await w.browser("laptop")
    assert (await b.ask("unlock", seal={}))["ok"]
    assert (await b.ask("req", **ABOVE))["ok"] and b.session.device["control"] is True


@in_world(areas={"x": AREA})
async def test_vpc_root_ends_the_look_and_the_socket_stays(w):
    browser_entry(w)
    b = await w.browser("laptop")
    number = await watching(b)
    w.root.event("locked", sid=b.ready["sid"], reason="login")
    assert (await b.kind("locked"))["reason"] == "login"
    await silence(b, number)
    w.root.event("locked", sid=b.ready["sid"], reason="login")          # once is enough
    await b.nothing(lambda m: m["t"] == "locked")
    assert (await b.ask("sub", topic="live"))["code"] == "locked"       # the socket is still there
    w.root.answers["pass"] = {"look_until": w.app.clock.now() + 3600}
    answer = await b.ask("pass", **{"pass": "NEW"})
    assert answer["ok"] and answer["data"]["look_until"] > w.app.clock.now()
    assert w.root.of("pass")[0]["pass"] == "NEW" and w.root.of("pass")[0]["sid"] == b.ready["sid"]
    await watching(b)


@in_world(areas={"x": AREA})
async def test_the_agent_ends_the_look_by_its_own_clock_too(w):
    browser_entry(w, look=60)
    b = await w.browser("laptop")
    number = await watching(b)
    w.later(62)
    assert (await b.kind("locked"))["reason"] == "login"
    await silence(b, number)


def ends(w) -> list:
    """What the transfers are told to end: (device, also what runs and the upload addresses)."""
    ended = []
    w.app.transfers.end = lambda device=None, running=True: ended.append((device, running))
    return ended


@in_world(areas={"x": AREA})
async def test_a_login_whose_time_is_up_ends_his_uploads_too(w):
    """Contracts 8: with the reason `login` nothing goes on, though nobody asked for it."""
    browser_entry(w, look=60)
    b = await w.browser("laptop")
    ended = ends(w)
    w.later(62)
    await b.kind("locked")
    await eventually(lambda: ended)
    assert ended == [("laptop", True)]


@in_world(areas={"x": AREA})
async def test_the_login_that_vpc_root_ends_ends_his_uploads(w):
    browser_entry(w, control=True, look=3600)
    b = await w.browser("laptop", unlocked=True)
    ended = ends(w)
    w.root.unlocked.clear()
    w.root.event("locked", sid=b.ready["sid"], reason="login")          # no `asked`, as vpc-root sends it
    await eventually(lambda: ended)
    assert ended == [("laptop", True)]


@in_world(areas={"x": AREA})
async def test_an_unlocked_one_is_not_cut_and_its_lock_then_says_login(w):
    browser_entry(w, control=True, look=60)
    b = await w.browser("laptop", unlocked=True)
    ended = ends(w)
    w.later(62)
    await b.nothing(lambda m: m["t"] == "locked", 0.2)
    assert (await b.ask("req", **ABOVE))["ok"] and not ended
    w.root.unlocked.clear()
    w.root.event("locked", sid=b.ready["sid"], reason="idle")
    assert (await b.kind("locked"))["reason"] == "login"
    await b.nothing(lambda m: m["t"] == "locked", 0.2)
    assert ended == [("laptop", True)]                  # the idle lock alone would have left the uploads


@in_world(areas={"x": AREA})
async def test_an_end_that_the_agent_finds_by_itself_says_login_when_the_look_is_over_too(w):
    """A pass that runs out ends the unlock and the look at once (25.3), and vpc-root's word may come late: the page
    must not ask for a PIN that opens nothing."""
    browser_entry(w, control=True, look=60)
    b = await w.browser("laptop", unlocked=True)
    w.root.answers["check"] = {"unlocked": False, "unlocked_until": None, "look_until": None}
    w.later(14402)
    assert (await b.kind("locked"))["reason"] == "login"


@in_world(areas={"x": AREA})
async def test_it_gets_a_pass_for_the_other_pc(w):
    browser_entry(w)
    w.root.answers["login_pass"] = {"pass": "a.b", "root_pub": "R", "until": 5}
    b = await w.browser("laptop")
    answer = await b.ask("login_pass", host="pc-girni.docketrun.in")
    assert answer["data"] == {"pass": "a.b", "root_pub": "R", "until": 5}
    call = w.root.of("login_pass")[0]
    assert (call["sid"], call["host"]) == (b.ready["sid"], "pc-girni.docketrun.in")


@in_world(areas={"x": AREA})
async def test_changes_and_prefs_are_for_an_unlocked_browser_or_his_telegram(w):
    browser_entry(w)
    w.app.prefs["haptics"] = True
    w.app.prefs["term.commands"] = "secret"
    change = {"id": "c", "kind": "count", "state": "pending", "what": "Restart", "seconds_left": 600}
    phone = await w.browser()
    w.root.event("change", **change)
    await phone.kind("change")
    looker = await w.browser("laptop")
    assert looker.ready["prefs"] == {"haptics": True}
    w.root.event("change", **change | {"state": "applying"})
    await phone.kind("change")
    await looker.nothing(lambda m: m["t"] == "change")
    w.root.event("locked", sid=looker.ready["sid"], reason="login")
    await looker.kind("locked")
    await eventually(lambda: looker.session.look_until is None)
