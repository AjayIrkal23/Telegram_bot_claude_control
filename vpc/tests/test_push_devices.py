"""Which device hears what, and how a subscription ends (contracts 19.2, 19.3), through every check of vpc-root."""

import json

import pytest

from vpc.tests.data.push.world import ALL, hand_in, heard, mark, subscribed, world
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Asking, approve

FCM = "https://fcm.googleapis.com/fcm/send/abc"


@scenario
async def test_a_browser_chooses_what_it_hears_and_nobody_else_sees_where(lab, capfd):
    async with world(lab) as (it, service):
        who = await it.ready(tg=False)
        state = (await who.act("push.get"))["result"]
        assert state["kinds"] is None and state["sub"] is None and state["quiet"] == ""
        assert state["all"] == [{"kind": kind, "on": kind != "forward"} for kind in [*ALL, "forward"]]
        assert await it.op("read", what="push") == {"wanted": []}
        sub = service.subscribe(state["key"])
        after = await hand_in(who, sub, ["job", "access", "job"], "22:30-07:00")
        assert after == {**state, "kinds": ["access", "job"], "quiet": "22:30-07:00", "sub": mark(sub)}
        assert await it.op("read", what="push") == {"wanted": ["access", "job"]}
        # another choice without the subscription: it stays, and so do the quiet hours
        assert (await who.act("push.set", {"kinds": ["disk"]}))["result"] == {**after, "kinds": ["disk"]}
        assert (await who.act("push.set", {"kinds": [], "quiet": ""}))["result"]["quiet"] == ""
        assert (await who.act("push.off"))["result"] is True
        assert (await who.act("push.get"))["result"] == state
        log = "\n".join(path.read_text() for path in (it.folder / "state/log").iterdir()) + capfd.readouterr().err
        assert "push.set" in log and "22:30-07:00" in log
        for secret in (sub["endpoint"], sub["auth"], sub["p256dh"], "/send/"):
            assert secret not in log


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"endpoint": "https://127.0.0.1/x"}, "refused"),
        ({"endpoint": "https://fcm.googleapis.com:8443/fcm/send/x"}, "refused"),
        ({"endpoint": "https://fcm.googleapis.com/v1/x"}, "refused"),
        ({"endpoint": 7}, "refused"),
        ({"p256dh": "BA"}, "bad_args"),
        ({"p256dh": "B" * 87}, "bad_args"),
        ({"auth": "AAAA"}, "bad_args"),
        ({"auth": None}, "bad_args"),
        ({"more": "x"}, "bad_args"),
    ],
)
@scenario
async def test_what_is_no_subscription_of_a_known_service_is_refused(lab, change, code):
    async with world(lab) as (it, service):
        who = await it.ready(tg=False)
        good = {**service.subscribe(""), "endpoint": FCM}
        error = await refused(hand_in(who, {**good, **change}), code)
        if code == "refused":
            assert error.msg == "This browser uses a push service that mercy does not know."
        assert "push" not in it.core.devices.all[who.device]
        assert (await hand_in(who, good))["sub"] == mark(good)


@scenario
async def test_wrong_choices_change_nothing(lab):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        before = json.dumps(it.core.devices.all[phone.id]["push"])
        quiet = [{"kinds": ["job"], "quiet": q} for q in ("22:30", "24:00-07:00", "07:00-07:00", "7:00-08:000")]
        for args in ({"kinds": ["nothing"]}, {"kinds": ["test"]}, {"kinds": "job"}, {}, *quiet):
            await refused(phone.who.act("push.set", args), "bad_args")
        assert json.dumps(it.core.devices.all[phone.id]["push"]) == before


@scenario
async def test_what_a_pc_does_not_tell_is_not_offered(lab, monkeypatch, tmp_path):
    async with world(lab, shared=True) as (it, _):
        who = await it.ready(tg=False)
        assert [one["kind"] for one in (await who.act("push.get"))["result"]["all"]] == ALL  # no forward: colleagues
        await refused(who.act("push.set", {"kinds": ["forward"]}), "bad_args")
    (tmp_path / "pcs.json").write_text('[{"name": "mercy"}]')
    monkeypatch.setattr("vpc.common.pcs.COPY", tmp_path / "pcs.json")
    async with world(lab) as (it, _):
        who = await it.ready(tg=False)
        assert "away" not in [one["kind"] for one in (await who.act("push.get"))["result"]["all"]]
        # a PC joins while vpc-root runs
        (tmp_path / "pcs.json").write_text('[{"name": "mercy"}, {"name": "lab", "host": "pc-lab.example.org"}]')
        assert "away" in [one["kind"] for one in (await who.act("push.get"))["result"]["all"]]


@scenario
async def test_telegram_and_a_browser_only_for_today_get_none(lab):
    async with world(lab) as (it, service):
        phone = await it.ready()
        for act in ("push.get", "push.test"):
            await refused(phone.act(act), "refused" if act == "push.get" else "not_found")
        await refused(hand_in(phone, service.subscribe("")), "refused")
        guest = Asking(it, "guest", own=False)
        asked = await guest.ask()
        await approve(phone, asked.number)
        await guest.phone.auth()
        await guest.phone.unlock()
        await refused(guest.phone.act("push.get"), "refused")
        await refused(hand_in(guest.phone, service.subscribe("")), "refused")
        # and not by hand either
        it.core.devices.change(phone.device, push={"kinds": ["access"], "quiet": "", "sub": service.subscribe("")})
        assert await it.core.push.tell("access", "x") is False and service.seen == []


@scenario
async def test_before_the_unlock_nothing_is_told_or_changed(lab):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        await phone.who.act("auth.lock")
        for act, args in (("push.get", {}), ("push.set", {"kinds": []}), ("push.off", {}), ("push.test", {})):
            await refused(phone.who.act(act, args), "locked")
        assert await it.core.push.tell("access", "a locked phone still hears") is True


async def _removed(it, phone):
    await phone.who.act("vpc.devices.remove", {"device": phone.id})


async def _at_the_pc(it, phone):
    await it.admin("remove", device=phone.id)


async def _unused(it, phone):
    it.pass_time(91 * 86400)
    it.core.devices.sweep()


async def _ten_wrong_pins(it, phone):
    for number in range(10):
        if number == 5:
            it.pass_time(16 * 60)
        await refused(phone.who.unlock(pin="000000"), "wrong_pin" if number not in (4, 9) else "locked_out")


async def _paired_anew(it, phone):
    await phone.who.pair()


@pytest.mark.parametrize("way", [_removed, _at_the_pc, _unused, _ten_wrong_pins, _paired_anew])
@scenario
async def test_the_subscription_goes_with_the_device(lab, way):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        assert await it.core.push.tell("access", "one") is True
        try:
            await way(it, phone)
        except AssertionError:
            assert phone.id not in it.core.devices.all, "the device should be gone by now"
        assert "push" not in it.core.devices.all.get(phone.id, {})
        sent = len(service.seen)
        assert await it.core.push.tell("access", "two") is False
        assert len(service.seen) == sent


@scenario
async def test_lock_everything_and_off_end_it_until_the_page_hands_it_in_again(lab):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service, quiet="22:30-07:00")
        for lock in ("lock_all", "off"):
            await it.admin(lock)
            assert it.core.devices.all[phone.id]["push"] == {"kinds": ALL, "quiet": "22:30-07:00", "sub": None}
            assert await it.op("read", what="push") == {"wanted": []}
            assert await it.core.push.tell("access", "after") is False and service.seen == []
        await it.admin("on")
        await phone.who.auth()
        await phone.who.unlock()
        state = (await phone.who.act("push.get"))["result"]
        assert state["sub"] is None and state["kinds"] == ALL
        assert (await hand_in(phone.who, phone.sub, state["kinds"]))["quiet"] == "22:30-07:00"
        assert await it.core.push.tell("access", "again") is True


@scenario
async def test_a_restart_keeps_it_and_another_pc_has_a_key_of_its_own(lab):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        await it.again()
        assert await it.core.push.tell("access", "after the restart") is True
        assert it.folder.joinpath("state/push_key.pem").stat().st_mode & 0o777 == 0o600
        async with world(lab, shared=True) as (other, _):
            who = await other.ready(tg=False)
            assert (await who.act("push.get"))["result"]["key"] != phone.key


@scenario
async def test_a_lost_key_is_made_anew_and_the_page_sees_that_it_is_another(lab):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        (it.folder / "state/push_key.pem").write_text("broken")
        await it.again()
        assert await it.core.push.tell("access", "x") is False and service.seen == [403]
        await phone.who.auth()
        await phone.who.unlock()
        key = (await phone.who.act("push.get"))["result"]["key"]
        assert key != phone.key
        await hand_in(phone.who, service.subscribe(key))
        assert await it.core.push.tell("access", "x") is True


@scenario
async def test_one_browser_that_was_connected_twice_hears_everything_once(lab):
    async with world(lab) as (it, service):
        first = await subscribed(it, service, "first")
        second = await subscribed(it, service, "second")
        await heard(it, service)
        await hand_in(second.who, first.sub)
        assert await it.core.push.tell("access", "once") is True
        assert len(service.kept) == 1
        assert it.core.devices.all[first.id]["push"]["sub"] is None


@pytest.mark.parametrize(
    "entry",
    [
        "x",
        [],
        {},
        {"kinds": "access", "sub": {}},
        {"kinds": ["access"], "sub": "x"},
        {"kinds": ["access"], "quiet": 7, "sub": None},
    ],
)
@scenario
async def test_what_a_hand_wrote_into_the_file_breaks_nothing(lab, entry):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        other = await subscribed(it, service, "other")
        await heard(it, service)
        it.core.devices.change(phone.id, push=entry)
        assert await it.core.push.tell("access", "x") is True and len(service.kept) == 1
        assert (await phone.who.act("push.get"))["result"]["sub"] is None
        service.answer(410)
        assert await it.core.push.tell("access", "x") is False
        assert it.core.devices.all[other.id]["push"]["sub"] is None
        await it.admin("lock_all")


@scenario
async def test_an_address_that_a_hand_wrote_into_the_file_is_never_called(lab):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        entry = it.core.devices.all[phone.id]["push"]
        it.core.config.push_api = ""  # as on a real PC: only the four services
        assert entry["sub"]["endpoint"].startswith(service.url)
        assert await it.core.push.tell("access", "x") is False and service.seen == []
        assert it.core.push.subs.wanted() == []
