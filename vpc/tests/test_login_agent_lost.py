"""An answer that got lost (contracts 5.4): every `req` and `root` that changes something is noted by its `rid` before it
starts, a second message with the same `rid` runs nothing, and `answer` says what became of it."""
import asyncio

from test_agent_core_world import eventually, in_world

from vpc.agent import answers
from vpc.agent.context import VpcError
from vpc.common import registry

RAN: list[dict] = []
GATE: dict = {}


async def _volume(ctx, args):
    RAN.append(args)
    if "gate" in GATE:
        await GATE["gate"].wait()
    if GATE.get("error"):
        raise GATE["error"]
    return {"big": "x" * 70_000} if GATE.get("big") else {"v": args["value"]}


async def _caps(ctx):
    return {"sound_out": True}


AREA = {"HANDLERS": {"sound.volume": _volume}, "caps": _caps}
TAP = {"act": "sound.volume", "args": {"kind": "sink", "ref": "1", "value": 0.5}}


def clean() -> None:
    RAN.clear()
    GATE.clear()


@in_world(areas={"x": AREA})
async def test_a_tap_runs_once_and_its_answer_stays(w):
    clean()
    b = await w.browser(unlocked=True)
    first = await b.ask("req", rid="r1", **TAP)
    again = await b.ask("req", rid="r1", **TAP)
    asked = await b.ask("answer", rid="r1", age=3)
    assert first["data"] == again["data"] == asked["data"] == {"v": 0.5} and len(RAN) == 1
    assert (await b.ask("req", rid=7, **TAP))["code"] == "bad_args"
    assert (await b.ask("req", rid="x" * 65, **TAP))["code"] == "bad_args" and len(RAN) == 1


@in_world(areas={"x": AREA})
async def test_one_that_runs_is_busy_and_goes_on_when_the_line_breaks(w):
    clean()
    GATE["gate"] = asyncio.Event()
    b = await w.browser(unlocked=True)
    await b.send(t="req", id=1, rid="r2", **TAP)
    await eventually(lambda: RAN)
    assert (await b.ask("req", rid="r2", **TAP))["code"] == "busy"
    assert (await b.ask("answer", rid="r2", age=1))["code"] == "busy"
    await b.close()
    await eventually(lambda: not w.app.sessions)
    again = await w.browser(unlocked=True)
    assert (await again.ask("answer", rid="r2", age=2))["code"] == "busy"
    GATE["gate"].set()
    await eventually(lambda: not w.app.answers.running())
    assert (await again.ask("answer", rid="r2", age=3))["data"] == {"v": 0.5} and len(RAN) == 1


@in_world(areas={"x": AREA})
async def test_a_refusal_that_asks_for_more_is_not_kept_and_any_other_is(w):
    clean()
    b = await w.browser(unlocked=True)
    GATE["error"] = VpcError("need_pin", "Your PIN.")
    assert (await b.ask("req", rid="r3", **TAP))["code"] == "need_pin"
    assert (await b.ask("answer", rid="r3", age=1))["code"] == "not_found"
    GATE["error"] = VpcError("failed", "It did not work.")
    assert (await b.ask("req", rid="r3", **TAP))["code"] == "failed" and len(RAN) == 2
    kept = await b.ask("answer", rid="r3", age=1)
    assert (kept["code"], kept["msg"], len(RAN)) == ("failed", "It did not work.", 2)


@in_world(areas={"x": AREA})
async def test_an_answer_that_is_long_says_only_that_it_was_ok(w):
    clean()
    GATE["big"] = True
    b = await w.browser(unlocked=True)
    assert len((await b.ask("req", rid="r4", **TAP))["data"]["big"]) == 70_000
    kept = await b.ask("answer", rid="r4", age=1)
    assert kept["ok"] and kept["data"] is None


@in_world(areas={"x": AREA})
async def test_how_far_back_it_remembers(w):
    clean()
    b = await w.browser(unlocked=True)
    never = await b.ask("answer", rid="nothing", age=1)
    assert never["code"] == "not_found" and 0 <= never["extra"]["kept_s"] <= 5
    w.later(100)
    assert (await b.ask("answer", rid="nothing", age=1))["extra"]["kept_s"] >= 100
    await b.ask("req", rid="old", **TAP)
    w.later(601)                                # ten minutes after the end it goes
    w.root.unlocked["phone"] = w.app.clock.now() + 900
    gone = await b.ask("answer", rid="old", age=601)
    assert gone["code"] == "not_found" and gone["extra"]["kept_s"] <= 602


@in_world(areas={"x": AREA})
async def test_queries_and_level_l_are_not_noted(w):
    clean()
    b = await w.browser(unlocked=True)
    await b.ask("req", rid="q", act="settings.list", args={"panel": "power"})
    await b.ask("req", rid="s", act="speed.run", args={})
    for rid in ("q", "s"):
        assert (await b.ask("answer", rid=rid, age=1))["code"] == "not_found"


@in_world()
async def test_a_signed_action_goes_to_vpc_root_once(w):
    w.root.answers["act"] = {"result": {"ok": 1}}
    b = await w.browser(unlocked=True)
    message = {"t": "root", "rid": "s1", "body": '{"act": "power.reboot", "args": {}}', "sig": "s"}
    first = await b.ask(**{"kind": message.pop("t")}, **message)
    again = await b.ask("root", rid="s1", body=message["body"], sig="s")
    assert first["data"] == again["data"] == {"ok": 1} and len(w.root.of("act")) == 1
    w.root.answers["act"] = VpcError("wrong_pin", "Wrong PIN.", {"tries_left": 2})
    assert (await b.ask("root", rid="s2", body=message["body"], sig="s"))["code"] == "wrong_pin"
    assert (await b.ask("answer", rid="s2", age=1))["code"] == "not_found"


def test_the_queries_and_what_is_left_out_of_them():
    """Every action that leaves no line is one of section 16's queries or one that changes something."""
    changing = {"vpc.prefs.set", "bt.scan", "bt.answer", "sound.volume", "sound.mute", "sound.balance", "sound.test",
                "media.do", "windows.activate", "windows.minimize", "clip.set", "term.paste", "change.keep",
                "change.undo", "change.keep_root", "change.undo_root", "screen.open", "talk.open", "cam.snapshot"}
    silent = {act for act, entry in registry.load().items() if not entry["log"]}
    assert answers.QUERIES | changing == silent and not answers.QUERIES & changing


class Clock:
    now = 0.0

    def mono(self):
        return self.now


def test_at_most_200_for_a_device_and_a_running_one_stays():
    clock = Clock()
    book = answers.Answers(clock, "mercy")
    assert book.begin("d", "long") == "new"
    for n in range(300):
        clock.now += 1
        assert book.begin("d", f"r{n}") == "new"
        book.end("d", f"r{n}", {"ok": True, "data": n})
    assert book.begin("d", "long") == "busy" and book.begin("d", "r299") == {"ok": True, "data": 299}
    assert book.begin("d", "r0") == "new"                       # thrown out
    assert book.kept_s("d") < 210 and book.kept_s("other") == int(clock.now)
