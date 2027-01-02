"""How many browsers may ask to be connected by a number, and which of them count (contracts 5.3)."""

from vpc.root.auth import web
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Asking, approve


def here(it, phone, name: str) -> Asking:
    """A browser on its way in from where he has logged in; what strangers get: test_root_core_strangers."""
    new = Asking(it, name)
    new.phone.addr = phone.addr
    return new


@scenario
async def test_twenty_in_ten_minutes_ten_at_once_a_hundred_a_day(lab, monkeypatch):
    monkeypatch.setattr(web, "UNANSWERED", 10**6)  # the pause after unanswered questions has its own tests
    async with lab() as it:
        phone = await it.ready()

        def ask(name: str):
            return here(it, phone, name).ask()

        for number in range(10):
            await ask(f"a{number}")
        await refused(ask("a11"), "busy")  # ten at once, and each of them has shown its half
        it.pass_time(301)
        for number in range(10):
            await ask(f"b{number}")
        it.pass_time(295)
        await it.again()
        await refused(ask("c"), "busy")  # twenty in ten minutes, also after a restart
        done = 20
        while done < 100:
            it.pass_time(601)
            for number in range(10):
                await ask(f"d{number}")
            done += 10
        it.pass_time(601)
        await refused(ask("e"), "busy")
        it.pass_time(86400)
        await ask("e")


@scenario
async def test_when_ten_wait_the_oldest_that_never_showed_its_half_goes(lab):
    async with lab() as it:
        phone = await it.ready()
        shown = await here(it, phone, "shown").ask()  # the oldest of all, but it has shown its half
        silent = await here(it, phone, "silent").begin()
        for number in range(8):
            await here(it, phone, f"n{number}").ask()
        late = await here(it, phone, "late").begin()
        await refused(silent.reveal(), "not_found")
        await late.reveal()
        await approve(phone, shown.number)


@scenario
async def test_a_browser_that_never_showed_its_half_does_not_count_for_the_day(lab, monkeypatch):
    monkeypatch.setattr(web, "A_DAY", 4)
    async with lab() as it:
        phone = await it.ready()
        for number in range(6):
            await here(it, phone, f"silent{number}").begin()
        for number in range(4):
            await here(it, phone, f"shown{number}").ask()
        await refused(here(it, phone, "more").begin(), "busy")


@scenario
async def test_a_question_that_telegram_never_took_is_not_one_that_he_left_unanswered(lab):
    async with lab() as it:
        await it.ready()
        it.telegram.fail = [403] * 50
        for number in range(3):
            await Asking(it, f"n{number}").ask()  # after two unanswered ones nobody may ask
            it.pass_time(600)
            it.core.web.sweep()
