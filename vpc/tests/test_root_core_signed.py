"""Signed actions and seals: nothing invented, changed or sent twice."""

import json

import pytest

from vpc.common.protocol import VpcError
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import record  # noqa: F401


@scenario
async def test_a_signed_action_runs_once(lab):
    async with lab() as it:
        phone = await it.ready()
        seen = record(it, "svc.system", {"done": 1})
        sent = phone.signed("svc.system", {"unit": "cron.service", "op": "restart"})
        assert await it.op("act", **sent) == {"result": {"done": 1}}
        await refused(it.op("act", **sent), "refused")  # the same again
        assert seen == [({"unit": "cron.service", "op": "restart"}, {})]
        detail = {"act": "svc.system", "args": {"unit": "cron.service", "op": "restart"}}
        assert [(line["ev"], line["detail"]) for line in it.audit("act", "act_fail")] == [
            ("act", detail),
            ("act_fail", {**detail, "code": "refused"}),
        ]


@scenario
async def test_what_was_changed_or_comes_out_of_order_fails(lab):
    async with lab() as it:
        phone, other = await it.ready(), await it.ready("other")
        seen = record(it, "svc.system")
        args = {"unit": "cron.service", "op": "restart"}
        sent = phone.signed("svc.system", args)
        for change in (
            {"body": sent["body"].replace("cron", "gdm3")},
            {"body": sent["body"] + " "},
            {"sig": sent["sig"][:-2] + "AA"},
            {"sig": ""},
            {"sig": "é"},
            {"sig": sent["sig"] + "AAAA"},
            {"sid": other.sid},
        ):
            with pytest.raises(VpcError) as caught:
                await it.op("act", **{**sent, **change})
            assert caught.value.code == "refused"
        first, second = phone.signed("svc.system", args), phone.signed("svc.system", args)
        await it.op("act", **second)
        await refused(it.op("act", **first), "refused")
        for more in (
            {"sid": other.sid},
            {"seq": True},
            {"seq": "9"},
            {"seq": 0},
            {"seq": 2**60},
            {"seq": 1.5},
            {"extra": 1},
        ):
            await refused(phone.act("svc.system", args, **more), "refused")
        assert len(seen) == 1


@scenario
async def test_a_signature_for_the_other_pc_is_worth_nothing(lab):
    async with lab() as it:
        phone = await it.ready()
        sent = phone.signed("vpc.audit", {"limit": 1})
        sent["sig"] = it.browser("act", name="phone", host="pc-girni.docketrun.in", body=sent["body"])
        await refused(it.op("act", **sent), "refused")


@pytest.mark.parametrize("body", ["", "[]", "nonsense", '{"sid": 1}', "[" * 60000, '{"seq": NaN}'])
@scenario
async def test_a_signed_body_that_is_no_action_is_refused(lab, body):
    async with lab() as it:
        phone = await it.ready()
        sig = it.browser("act", name="phone", host=it.host, body=body)
        with pytest.raises(VpcError) as caught:
            await it.op("act", sid=phone.sid, body=body, sig=sig, opened_at=0)
        assert caught.value.code in ("bad_args", "refused")


@scenario
async def test_a_name_that_stands_twice_is_refused(lab):
    """Two readers could otherwise see two different actions."""
    async with lab() as it:
        phone = await it.ready()
        body = (
            json.dumps({"sid": phone.sid, "seq": 1, "act": "vpc.audit", "args": {"limit": 1}})[:-1]
            + ', "args": {"limit": 2}}'
        )
        sig = it.browser("act", name="phone", host=it.host, body=body)
        await refused(it.op("act", sid=phone.sid, body=body, sig=sig, opened_at=0), "bad_args")


@scenario
async def test_unknown_actions_wrong_arguments_and_those_of_the_agent(lab):
    async with lab() as it:
        phone = await it.ready()
        await refused(phone.act("vpc.format_disk"), "unknown_action")
        await refused(phone.act(["vpc.off"]), "unknown_action")
        await refused(phone.act("vpc.audit", {"limit": 1, "more": 1}), "bad_args")
        await refused(phone.act("vpc.audit", {"limit": 201}), "bad_args")
        await refused(
            phone.act("files.list", {"path": "/", "hidden": False, "sort": "name", "desc": False, "page": 0}),
            "bad_args",
        )
        it.core.areas.verbs.pop("svc.system", None)
        await refused(phone.act("svc.system", {"unit": "x", "op": "start"}), "not_supported")


@scenario
async def test_a_long_body_is_signed_by_its_digest(lab):
    async with lab() as it:
        phone = await it.ready()
        seen = record(it, "rfiles.write", {})
        await phone.act("rfiles.write", {"path": "/etc/x", "text": "ü" * 262144, "sha256": "0" * 64})
        assert len(seen[0][0]["text"]) == 262144
        assert it.audit("act")[0]["detail"]["args"] == {"path": "/etc/x", "sha256": "0" * 64}


@scenario
async def test_root_needs_the_unlock_and_danger_its_own_proof(lab):
    async with lab() as it:
        phone = await it.ready()
        seen = record(it, "pkg.apt.remove", {"job": "j1"})
        args = {"names": ["cowsay"]}
        await refused(phone.act("pkg.apt.remove", args), "need_pin")
        await refused(phone.act("pkg.apt.remove", args, seal=phone.seal()), "need_pin")
        await refused(phone.act("pkg.apt.remove", args, seal=phone.seal(pin="999111")), "wrong_pin")
        assert seen == [] and [line["detail"]["code"] for line in it.audit("act_fail")] == ["wrong_pin"]
        await phone.act("pkg.apt.remove", args, seal=phone.seal(pin=PIN))
        await refused(phone.act("pkg.apt.remove", args), "need_pin")  # each asks for itself
        await phone.act("auth.lock")
        await refused(phone.act("pkg.apt.remove", args, seal=phone.seal(pin=PIN)), "locked")
        assert len(seen) == 1


@scenario
async def test_a_seal_opens_once_and_only_here(lab):
    async with lab() as it:
        phone, other = await it.ready(), await it.ready("other")
        seal = phone.seal(pin=PIN)
        await it.op("unlock", sid=phone.sid, seal=seal)
        await refused(it.op("unlock", sid=phone.sid, seal=seal), "bad_args")
        old = phone.seal(pin=PIN)
        await it.op("unlock", sid=phone.sid, seal=phone.seal(pin=PIN))
        await refused(it.op("unlock", sid=phone.sid, seal=old), "bad_args")  # an older one that was held back
        await refused(it.op("unlock", sid=other.sid, seal=phone.seal(pin=PIN)), "bad_args")
        good = phone.seal(pin=PIN)
        for change in (
            {"ct": good["ct"][:-2] + "AA"},
            {"iv": "A" * 16},
            {"epk": it.browser("pub", name="other")},
            {"epk": "A" * 87},
            {"epk": ""},
            {"more": 1},
            {"ct": 7},
        ):
            await refused(it.op("unlock", sid=phone.sid, seal={**good, **change}), "bad_args")
        await refused(it.op("unlock", sid=phone.sid, seal={}), "bad_args")
        odd = ({"n": 0}, {"n": 2**53}, {"n": "1"}, {"n": True}, {"pin": 5})
        for plain in (*odd, {"pin": PIN, "bio": "x"}, {"secret": "x"}, {"other": 1}):
            seal = it.browser(
                "seal",
                root_pub=(await it.op("hello"))["root_pub"],
                sid=phone.sid,
                host=it.host,
                plain={"n": 2**50, **plain},
            )
            await refused(it.op("unlock", sid=phone.sid, seal=seal), "bad_args")
        await it.op("unlock", sid=phone.sid, seal=good)  # none of that had spent it
