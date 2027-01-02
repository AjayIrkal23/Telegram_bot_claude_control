"""Where a visitor comes from (contracts 7, after the security review): what the question says about it, and that
strangers cannot use up for him what everybody may do before the login."""

import pytest

from vpc.root.auth import houses, pairing, web
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Asking

SAME = "Chrome on Windows, same network as your phone, "
OTHER = "Chrome on Windows, not the same network as your phone, "
NONSENSE = ("", ":", "[", "[]", "[]:1", "unknown", "1.2.3:80", "1.2.3.4.5", "a:b:c", "\x00", "9")


@pytest.mark.parametrize(
    "addr, place",
    [
        ("203.0.113.9", "203.0.113.9"),
        ("203.0.113.9:5000", "203.0.113.9"),
        ("[2001:db8:1:2::9]:5000", "2001:db8:1:2::/64"),
        ("[2001:db8:1:2::9]", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:3:4:5:6", "2001:db8:1:2::/64"),
        ("[::ffff:203.0.113.9]:5000", "203.0.113.9"),
        ("[fe80::1%eth0]:5000", "fe80::/64"),
        *[(text, "") for text in NONSENSE],
    ],
)
def test_an_address_counts_without_its_port(addr, place):
    assert houses.house(addr) == place


async def question(it, addr: str) -> str:
    new = Asking(it)
    new.phone.addr = addr
    await new.ask()
    await it.settle(lambda: any("A browser wants" in text for text in it.telegram.texts()))
    return it.telegram.texts()[-1]


@pytest.mark.parametrize(
    "phone, asks, said",
    [
        ("203.0.113.9:5000", "203.0.113.9:41000", SAME),
        ("203.0.113.9:5000", "203.0.113.8:5000", OTHER),
        ("[2001:db8:1:2::9]:5000", "[2001:db8:1:2::77]:6000", SAME),
        ("[2001:db8:1:2::9]:5000", "[2001:db8:1:3::9]:5000", OTHER),
        ("[2001:db8:1:2::9]:5000", "203.0.113.9:5000", "Chrome on Windows, "),  # one home may have both
        ("", "203.0.113.9:5000", "Chrome on Windows, "),
        ("203.0.113.9:5000", "", "Chrome on Windows, "),
    ],
)
@scenario
async def test_the_question_says_of_the_network_only_what_is_known(lab, phone, asks, said):
    async with lab() as it:
        his = it.phone()
        his.addr = phone
        await his.pair()
        text = await question(it, asks)
        assert said in text and ("network" in text) == ("network" in said)


@scenario
async def test_where_the_phone_was_yesterday_is_not_known(lab):
    async with lab() as it:
        phone = await it.ready()
        it.pass_time(86401)
        assert "network" not in await question(it, phone.addr)


@scenario
async def test_only_his_phone_makes_a_network_known_not_his_computer(lab):
    async with lab() as it:
        await it.ready()
        pc = it.phone("pc", tg=False, platform="browser")
        pc.addr = "203.0.113.99:5000"
        await pc.pair()
        assert OTHER in await question(it, pc.addr)


async def begin(it, addr: str) -> None:
    new = Asking(it)
    new.phone.addr = addr
    await new.begin()


async def ask(it, addr: str) -> None:
    """One that shows its half: it keeps its place and counts for the day."""
    new = Asking(it)
    new.phone.addr = addr
    await new.ask()


async def until_busy(it, addresses, how=ask) -> int:
    for number, addr in enumerate(addresses):
        try:
            await how(it, addr)
        except Exception as error:
            assert getattr(error, "code", "") == "busy", error
            return number
    raise AssertionError("no limit")


@scenario
async def test_strangers_leave_room_for_him(lab, monkeypatch):
    """From many addresses, until nobody else gets in: whoever comes from where he has logged in still does."""
    monkeypatch.setattr(web, "UNANSWERED", 10**6)  # the pause after unanswered questions has its own tests
    async with lab() as it:
        phone = await it.ready()
        strangers = (f"198.51.100.{n}:7" for n in range(250))
        assert await until_busy(it, strangers) == 8  # of 10 at once
        await ask(it, f"{phone.addr}:5000")
        await refused(begin(it, "192.0.2.1:7"), "busy")
        it.pass_time(web.LIFE + 1)
        assert await until_busy(it, strangers) == 6  # with those nine, 15 of 20 in ten minutes
        await ask(it, f"{phone.addr}:5000")
        await refused(begin(it, "192.0.2.1:7"), "busy")
        asked = 16
        while asked < 75:  # of 100 a day
            it.pass_time(601)
            asked += await until_busy(it, strangers)
        it.pass_time(601)
        assert await until_busy(it, strangers) == 0
        await begin(it, f"{phone.addr}:5000")


@scenario
async def test_the_limits_hold_for_him_too(lab):
    """They make the number strong. Whoever sits in his network is not better than any other stranger."""
    async with lab() as it:
        phone = await it.ready()
        assert await until_busy(it, [phone.addr] * 30) == web.AT_ONCE
        it.pass_time(web.LIFE + 1)
        assert await until_busy(it, [phone.addr] * 30) == web.IN_TEN_MINUTES - web.AT_ONCE


@scenario
async def test_one_that_never_shows_its_half_gives_way_but_counts_for_the_ten_minutes(lab):
    async with lab() as it:
        phone = await it.ready()
        assert await until_busy(it, [phone.addr] * 30, begin) == web.IN_TEN_MINUTES


@scenario
async def test_one_stranger_does_not_take_the_room_of_a_new_place(lab):
    """He is somewhere for the first time, so nobody knows his address."""
    async with lab() as it:
        await it.ready()
        assert await until_busy(it, [f"198.51.100.9:{port}" for port in range(30)]) == web.FROM_ONE_PLACE
        await begin(it, "192.0.2.1:7")


@scenario
async def test_a_place_is_known_for_thirty_days_and_after_a_restart(lab):
    async with lab() as it:
        phone = await it.ready()
        await it.again()

        def known() -> set[str]:
            return houses.lately(it.core.devices.all.values(), it.core.clock.now())

        assert known() == {phone.addr}
        it.pass_time(29 * 86400)
        assert known() == {phone.addr}
        it.pass_time(86401)
        assert known() == set()
        await refused(phone.auth(sig="A" * 86), "bad_signature")  # who only says that he is this device is nobody
        assert known() == set()
        await phone.auth()
        assert known() == {phone.addr}


def test_a_device_remembers_only_its_last_places():
    entry = {}
    for number in range(50):
        houses.add(entry, f"203.0.113.{number}:1", number)
    assert list(entry["houses"]) == [f"203.0.113.{number}" for number in range(40, 50)]
    houses.add(entry, "nonsense", 99)
    houses.add(entry, "192.0.2.1", 31 * 86400)
    assert list(entry["houses"]) == ["192.0.2.1"]


@scenario
async def test_strangers_cannot_spend_the_tries_of_his_code(lab):
    async with lab() as it:
        code, wrong = (await it.admin("pair"))["code"], "A" * 26
        for number in range(5):
            stranger = it.phone(f"s{number}", tg=False, platform="browser")
            stranger.addr = f"198.51.100.{number}:7"
            for left in (2, 1, 0):
                error = await refused(stranger.pair(code=wrong), "refused")
                assert error.extra == {"tries_left": left}
            await refused(stranger.pair(code=code), "refused")  # even the right one: its three are gone
        his = it.phone("pc", tg=False, platform="browser")
        await refused(his.pair(code=wrong), "refused")
        await his.pair(code=code)
        await refused(it.phone("two", tg=False, platform="browser").pair(code=code), "refused")  # once


@scenario
async def test_the_book_of_the_tries_does_not_grow_without_end(lab, monkeypatch):
    monkeypatch.setattr(pairing, "PLACES", 4)
    async with lab() as it:
        await it.admin("pair")
        for number in range(8):
            stranger = it.phone(tg=False, platform="browser")
            stranger.addr = f"198.51.100.{number}"
            await refused(stranger.pair(code="A" * 26), "refused")
        assert list(it.core.pairing._code[2]) == [f"198.51.100.{number}" for number in range(4, 8)]
