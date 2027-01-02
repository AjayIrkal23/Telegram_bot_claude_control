"""Levels and proofs of signed actions, the core actions of our own, and the line that each leaves."""

import json

import pytest

from vpc.common import registry
from vpc.common.protocol import VpcError
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import record  # noqa: F401


@scenario
async def test_a_secret_goes_to_a_root_action_without_a_pin(lab):
    async with lab() as it:
        phone = await it.ready()
        seen = record(it, "net.wifi.join")
        args = {"ssid": "Q2Fmw6k", "hidden": False}
        await phone.act("net.wifi.join", args, seal=phone.seal(secret={"password": "wifi-secret"}))
        assert seen == [(args, {"password": "wifi-secret"})]
        assert "wifi-secret" not in json.dumps(it.audit())


@scenario
async def test_with_danger_minutes_one_proof_covers_the_next_actions_but_not_what_lets_somebody_in(lab):
    async with lab(switches={"danger_minutes": 240, "idle_minutes": 240, "unlock_hours": 24}) as it:
        phone = await it.ready()
        record(it, "pkg.apt.remove")
        args = {"names": ["cowsay"]}
        await phone.act("pkg.apt.remove", args)  # the unlock was a proof
        for act, more in (("vpc.pair.code", {}), ("auth.pin.change", {"new_pin": "better-1"})):
            await refused(phone.act(act, seal=phone.seal(**more)), "need_pin")
        await refused(phone.act("vpc.web.approve", {"number": "1234 5678"}, seal=phone.seal()), "need_pin")
        assert "reply" in (await phone.act("vpc.pair.code", seal=phone.seal(pin=PIN)))["result"]
        it.pass_time(239 * 60)
        await it.op("active", sid=phone.sid)
        await phone.act("pkg.apt.remove", args)
        it.pass_time(120)
        await refused(phone.act("pkg.apt.remove", args), "need_pin")
        await phone.act("pkg.apt.remove", args, seal=phone.seal(pin=PIN))
        await phone.act("auth.lock")
        it.pass_time(1)
        await phone.unlock()


@scenario
async def test_a_fingerprint_proves_an_action_and_stays_the_same(lab):
    async with lab() as it:
        phone = await it.ready()
        phone.sealed = phone.seal(pin=PIN)
        token = phone.reply((await it.op("bio_enroll", sid=phone.sid, seal=phone.sealed))["reply"])["bio"]
        record(it, "pkg.apt.remove")
        for _ in range(2):
            await phone.act("pkg.apt.remove", {"names": ["cowsay"]}, seal=phone.seal(bio=token))
        await refused(phone.act("pkg.apt.remove", {"names": ["cowsay"]}, seal=phone.seal(bio="A" * 43)), "wrong_token")
        await phone.unlock(bio=token)


@scenario
async def test_danger_that_the_agent_runs_is_allowed_with_a_proof_and_leaves_its_line(lab):
    async with lab() as it:
        phone = await it.ready()
        await refused(phone.act("power.unlock"), "need_pin")
        assert await phone.act("power.unlock", seal=phone.seal(pin=PIN)) == {
            "allow": {"act": "power.unlock", "args": {}}
        }
        assert it.audit("act")[0]["detail"] == {"act": "power.unlock", "args": {}}
        assert it.audit("act")[0]["device"] == phone.device


@scenario
async def test_on_a_shared_pc_the_stricter_level_holds(lab):
    for shared, code in ((False, None), (True, "need_pin")):
        async with lab(shared=shared) as it:
            phone = await it.ready()
            record(it, "net.dns.set")
            args = {"uuid": "u", "auto": True}
            if code:
                await refused(phone.act("net.dns.set", args), code)
                assert (await phone.act("pm2.op", {"id": 1, "name": "x", "op": "stop"}, seal=phone.seal(pin=PIN)))[
                    "allow"
                ]
            else:
                await phone.act("net.dns.set", args)
                await refused(phone.act("pm2.op", {"id": 1, "name": "x", "op": "stop"}), "bad_args")


@scenario
async def test_a_locked_browser_sees_nothing_and_a_locked_phone_looks(lab):
    async with lab() as it:
        phone, pc = await it.ready(), await it.ready("pc", tg=False, platform="browser")
        for device in (phone, pc):
            await device.act("auth.lock")
        looked = record(it, "push.get")
        await phone.act("push.get")
        await refused(pc.act("push.get"), "locked")
        assert len(looked) == 1
        for device in (phone, pc):  # who did what is for him alone, also on a phone that lies open
            await refused(device.act("vpc.audit", {"limit": 1}), "locked")
        await pc.act("vpc.lock_all")  # it only takes access away
        await phone.unlock()
        assert (await phone.act("vpc.audit", {"limit": 1}))["result"]["rows"]


@pytest.mark.parametrize("minutes", [0, 240])
@scenario
async def test_each_new_root_terminal_wants_its_own_proof(lab, minutes):
    """It can do whatever a danger action does, so a proof of some minutes ago is none for it."""
    size = {"cols": 80, "rows": 24}
    async with lab(switches={"danger_minutes": minutes}) as it:
        phone = await it.ready()
        opened, looked = record(it, "term.root.new"), record(it, "term.root.attach")
        await refused(phone.act("term.root.new", size), "need_pin")
        await refused(phone.act("term.root.new", size, seal=phone.seal(pin="wrong-1")), "wrong_pin")
        assert opened == []
        await phone.act("term.root.new", size, seal=phone.seal(pin=PIN))
        await refused(phone.act("term.root.new", size), "need_pin")
        await phone.act("term.root.attach", {"id": "x" * 12, **size})  # one that is open only wants him unlocked
        assert (len(opened), len(looked)) == (1, 1)
        await phone.act("auth.lock")
        await refused(phone.act("term.root.new", size, seal=phone.seal(pin=PIN)), "locked")
        await refused(phone.act("term.root.attach", {"id": "x" * 12, **size}), "locked")
        assert (len(opened), len(looked)) == (1, 1)


@scenario
async def test_locked_while_the_pin_was_checked_it_stays_locked(lab, monkeypatch):
    async with lab() as it:
        phone = await it.ready()
        seen = record(it, "pkg.apt.remove")
        check = it.core.pins.check

        async def slow(device, pin):
            await check(device, pin)
            await it.admin("lock_all")

        monkeypatch.setattr(it.core.pins, "check", slow)
        await refused(phone.act("pkg.apt.remove", {"names": ["x"]}, seal=phone.seal(pin=PIN)), "locked")
        assert seen == []


@scenario
async def test_a_verb_that_breaks_says_nothing_of_why(lab, capfd):
    async with lab() as it:
        phone = await it.ready()

        async def verb(rctx, args, secret):
            raise RuntimeError(f"boom {secret}")

        it.core.areas.verbs["net.wifi.join"] = verb
        error = await refused(
            phone.act(
                "net.wifi.join", {"ssid": "QQ", "hidden": False}, seal=phone.seal(secret={"password": "wifi-secret"})
            ),
            "failed",
        )
        err = capfd.readouterr().err
        assert "boom" not in error.msg + err and "wifi-secret" not in err and "RuntimeError at" in err
        assert it.audit("act_fail")[0]["detail"]["code"] == "failed"


@scenario
async def test_packages_are_only_listed_where_he_wants_it_so(lab):
    async with lab(switches={"updates": "list_only"}) as it:
        phone = await it.ready()
        seen = [record(it, act) for act in ("pkg.apt.upgrade", "sys.auto_updates", "pkg.apt.refresh")]
        await refused(phone.act("pkg.apt.upgrade", seal=phone.seal(pin=PIN)), "refused")
        await refused(phone.act("sys.auto_updates", {"on": True}), "refused")
        await phone.act("sys.auto_updates", {"on": False})
        await phone.act("pkg.apt.refresh")
        assert [len(s) for s in seen] == [0, 1, 1]


@scenario
async def test_the_core_actions_on_devices(lab):
    async with lab() as it:
        phone, other = await it.ready(), await it.ready("other")
        pc = await it.ready("pc", tg=False, platform="browser")
        await phone.act("vpc.devices.rename", {"device": other.device, "label": "Old <b>phone</b>\n"})
        rows = (await it.admin("devices", root=False))["rows"]
        assert {r["label"] for r in rows} == {"phone", "Old <b>phone</b>", "pc"}
        assert all(set(r) == {"id", "label", "door", "phone", "origin", "browser", "last_used", "since", "control",
                              "login"} for r in rows)                                       # contracts 10.4
        await refused(phone.act("vpc.devices.rename", {"device": other.device, "label": "\n"}), "bad_args")
        await refused(phone.act("vpc.devices.remove", {"device": "0" * 16}), "not_found")
        await phone.act("vpc.devices.remove", {"device": other.device})
        await refused(other.act("push.get"), "locked")
        await phone.act("vpc.devices.remove_browsers")
        await refused(it.op("check", sid=pc.sid), "locked")
        assert await it.admin("status", root=False) == {"on": True, "pin_set": True, "devices": 1, "browser_door": True,
                                                        "login": False, "web": "none", "clock": True,
                                                        "joining": None, "invite": None}
        await phone.act("auth.bio.remove")
        await phone.act("vpc.lock_all")
        await phone.unlock()
        await phone.act("vpc.off")
        assert (await it.admin("status"))["on"] is False


@scenario
async def test_activity_answers_the_fields_of_the_contract(lab):
    async with lab() as it:
        phone, other = await it.ready("Ajay's phone"), await it.ready("other")
        await it.op("log", sid=other.sid, ev="use", detail={"act": "files.mkdir", "args": {"path": "/tmp/x"}})
        answer = (await phone.act("vpc.audit", {"limit": 3}))["result"]
        assert set(answer) == {"rows", "more"} and answer["more"] is True
        assert [set(row) for row in answer["rows"]] == [{"seq", "ts", "device", "label", "ev", "detail"}] * 3
        assert answer["rows"][0]["label"] == "other"
        older = (await phone.act("vpc.audit", {"limit": 200, "before": answer["rows"][-1]["seq"]}))["result"]
        assert older["rows"][-1]["ev"] == "start" and older["more"] is False
        assert not it.audit("act")  # looking leaves no line


@scenario
async def test_every_core_action_of_ours_has_its_verb(lab):
    """The ids of contracts 10.3, Core: auth.lock auth.pin.set auth.pin.change auth.bio.remove vpc.devices.rename
    vpc.devices.remove vpc.devices.remove_browsers vpc.pair.code vpc.web.approve vpc.web.door vpc.lock_all vpc.off
    vpc.audit change.keep_root change.undo_root job.cancel_root"""
    async with lab() as it:
        ours = {
            i
            for i, e in registry.load().items()
            if e["by"] == "R" and i.split(".")[0] in ("auth", "vpc", "change", "job")
        }
        assert ours - set(it.core.areas.verbs) == set() and it.core.areas.broken == []


@scenario
async def test_the_agent_cannot_write_other_lines_than_its_own(lab):
    async with lab() as it:
        for ev, detail in (
            ("unlock", {}),
            ("act", {"act": "vpc.off"}),
            ("start", {}),
            ("use", {"act": "vpc.off", "args": {}}),
            ("use", {"act": "nothing", "args": {}}),
            ("use", {"act": "files.mkdir", "args": "x"}),
            ("use", {"act": "files.mkdir", "why": "x"}),
            ("listen", "x"),
        ):
            with pytest.raises(VpcError):
                await it.op("log", ev=ev, detail=detail)
        assert [line["ev"] for line in it.audit()] == ["start"]
