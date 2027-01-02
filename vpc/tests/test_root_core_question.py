"""A browser that asks to come in: how long its number holds while vpc-root clears up, and how the question in his chat
begins and ends."""

import pytest

from vpc.root import store
from vpc.root.auth import web
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Asking, approve, taken  # noqa: F401
from vpc.tests.test_root_core_edges import full


def clear_up(it) -> None:
    """What main.py does all the time."""
    it.core.sessions.sweep()
    it.core.web.sweep()


@pytest.mark.parametrize("reload", [False, True])
@scenario
async def test_he_may_take_four_minutes_to_type_the_number(lab, reload):
    """A nonce lives for a minute; the one of a browser that waits lives as long as its number, also after a reload."""
    async with lab() as it:
        phone, new = await it.ready(), await Asking(it).ask()
        it.pass_time(50)
        clear_up(it)
        if reload:
            new.nonce = (await it.op("nonce"))["nonce"]
            sig = it.browser("resume", name="new", host=it.host, nonce=new.nonce, req=new.offer["req"])
            await it.op("web_resume", nonce=new.nonce, req=new.offer["req"], sig=sig, **new.phone._who())
        for _ in range(3):
            it.pass_time(70)
            clear_up(it)
        await approve(phone, new.number)
        entry = it.core.devices.all[it.browser("device", name="new")]
        assert list(entry["houses"]) == ["198.51.100.9"]  # its place is known, also when it logs in from another
        await new.phone.auth(nonce=new.nonce)
        await refused(new.phone.auth(nonce=new.nonce), "bad_args")  # once


@scenario
async def test_only_the_page_that_asked_goes_on_with_a_request(lab):
    async with lab(shared=True) as it:
        other = "https://pc-girni.docketrun.in"
        new = await Asking(it).begin()
        nonce, req = (await it.op("nonce"))["nonce"], new.offer["req"]
        given = {"nonce": nonce, "req": req, **new.phone._who()}
        given["sig"] = it.browser("resume", name="new", host=it.host, nonce=nonce, req=req)
        await refused(it.op("web_resume", **given), "not_found")  # it has no number yet
        await refused(new.reveal(origin=other), "not_found")
        await refused(new.reveal(nonce=nonce), "not_found")
        said = await new.reveal()  # none of that was its one try
        await refused(new.reveal(), "not_found")  # and this one was
        await refused(it.op("web_resume", **{**given, "origin": other}), "not_found")
        assert await it.op("web_resume", **given) == said
        it.pass_time(61)
        sig = it.browser("resume", name="new", host=it.host, nonce="A" * 43, req=req)
        await refused(it.op("web_resume", **{**given, "nonce": "A" * 43, "sig": sig}), "bad_args")  # not a nonce of ours
        assert len(it.audit("web_ask")) == 1


@pytest.mark.parametrize("change", [{"browser": "<b>"}, {"os": "amiga"}, {"n_b": "A" * 43}])
@scenario
async def test_a_half_that_does_not_fit_ends_the_request_and_asks_him_nothing(lab, change):
    async with lab() as it:
        await it.ready()
        new = await Asking(it).begin()
        await refused(new.reveal(**change), "refused" if "n_b" in change else "bad_args")
        await refused(new.reveal(), "not_found")
        assert it.audit("web_ask") == [] and not any("A browser wants" in text for text in it.telegram.texts())


@scenario
async def test_a_pc_that_is_off_lets_no_browser_ask(lab):
    async with lab() as it:
        await it.ready()
        new = await Asking(it).begin()
        await it.admin("off", root=False)
        await refused(Asking(it, "two").begin(), "door_closed")
        await refused(new.reveal(), "door_closed")


@scenario
async def test_what_is_no_number_is_no_wrong_one(lab):
    async with lab() as it:
        phone, new = await it.ready(), await Asking(it).ask()
        half, rest = new.number.split(" ")  # as the page shows it
        for text in (f"a{half}{rest}", f"{half}-{rest}", half + rest[1:], f"{half}{rest}0", "", "٣" * 8):
            await refused(approve(phone, text), "bad_args")
        assert it.core.store.state["web"]["wrong"] == 0
        await approve(phone, new.number)


@scenario
async def test_two_wrong_numbers_send_nobody_away_and_the_third_does(lab):
    async with lab() as it:
        phone, new = await it.ready(), await Asking(it).ask()
        wrong = "0000 0000" if new.number != "0000 0000" else "0000 0001"
        for _ in range(2):
            await refused(approve(phone, wrong), "not_found")
        await approve(phone, new.number)
        other = await Asking(it, "other").ask()
        it.events.clear()
        for _ in range(3):
            assert it.events == []
            await refused(approve(phone, wrong), "not_found")
        assert it.events == [{"event": "web_result", "req": other.offer["req"], "approved": False, "device": None}]
        await refused(approve(phone, other.number), "not_found")


@scenario
async def test_the_question_names_the_newest_that_shows_a_number_and_counts_only_such(lab):
    async with lab() as it:
        phone = await it.ready()
        first = await Asking(it, "first").begin()
        await Asking(it, "never shows its half").begin()
        await first.reveal(browser="firefox")
        second = await Asking(it, "second").ask()
        await it.settle(lambda: any("waiting" in text for text in it.telegram.texts("editMessageText")))
        text = it.telegram.texts("editMessageText")[-1]
        assert "Chrome on Windows" in text and " 1 more " in text
        await approve(phone, second.number)
        it.telegram.calls.clear()
        await Asking(it, "third").ask()
        await it.settle(lambda: any("A browser wants" in text for text in it.telegram.texts()))
        assert " 1 more " in it.telegram.texts()[-1]  # the second is in, the first still waits


@scenario
async def test_the_bot_writes_over_the_question_after_not_me_so_it_stays(lab):
    async with lab() as it:
        await it.ready()
        new = await Asking(it).ask()
        await it.settle(lambda: any("A browser wants" in text for text in it.telegram.texts()))
        await it.admin("deny_web", root=False, req=new.offer["req"])
        it.core.notices.say("the next one")
        await it.settle(lambda: any("the next one" in text for text in it.telegram.texts()))
        assert "deleteMessage" not in [name for name, _ in it.telegram.calls]


@scenario
async def test_the_door_is_closed_also_when_the_disk_does_not_take_it(lab, monkeypatch):
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        with monkeypatch.context() as broken:
            broken.setattr(store, "write", full)
            await refused(it.admin("close_door", root=False), "failed")
        assert {"event": "locked", "sid": pc.sid, "reason": "revoked"} in it.events
        await refused(pc.auth(), "door_closed")
        await refused(Asking(it).begin(), "door_closed")


@scenario
async def test_the_question_goes_when_he_has_answered_and_he_reads_who_came_in(lab):
    async with lab() as it:
        phone, new = await it.ready(), await Asking(it).ask()
        await it.settle(lambda: any("A browser wants" in text for text in it.telegram.texts()))
        await approve(phone, new.number)
        await it.settle(lambda: len(it.telegram.calls) >= 4)
        assert [name for name, _ in it.telegram.calls[1:]] == ["sendMessage", "deleteMessage", "sendMessage"]
        assert "A browser wants" in it.telegram.texts()[1] and "Chrome on Windows" in it.telegram.texts()[2]


@scenario
async def test_one_question_without_an_answer_counts_once_and_an_answered_one_never(lab):
    """The second in a row that nobody answers stops the asking, so none may count twice."""
    async with lab() as it:
        phone = await it.ready()
        await Asking(it).ask()
        await taken(it)
        await Asking(it, "never showed its half").begin()
        it.events.clear()
        it.pass_time(web.LIFE - 10)
        clear_up(it)
        assert it.events == [] and it.core.store.state["web"]["unanswered"] == 0  # he still has ten seconds
        for _ in range(4):
            it.pass_time(web.LIFE)
            clear_up(it)
        assert [event["approved"] for event in it.events if event["event"] == "web_result"] == [False]
        assert it.core.store.state["web"]["unanswered"] == 1 and it.core.store.state["web"]["hold"] is False

        def gone() -> int:
            return [name for name, _ in it.telegram.calls].count("deleteMessage")

        def asked() -> int:
            return sum("A browser wants" in text for text in it.telegram.texts())

        await it.settle(lambda: gone() == 1)
        await phone.auth()
        await phone.unlock()
        for number, ending in enumerate(("approved", "door closed"), 2):
            new = await Asking(it, ending).ask()
            await it.settle(lambda number=number: asked() == number)  # one that is not out yet is never sent
            if ending == "approved":
                await approve(phone, new.number)
            else:
                await phone.act("vpc.web.door", {"open": False})
            await it.settle(lambda number=number: gone() == number)
            it.pass_time(web.LIFE + 1)
            clear_up(it)
            assert it.core.store.state["web"]["unanswered"] == 0, ending
            assert it.core.store.state["web"]["hold"] is False
            await phone.auth()
            await phone.unlock()


@scenario
async def test_what_he_opened_the_door_for_himself_does_not_count_against_him(lab):
    async with lab() as it:
        phone = await it.ready()
        for number in range(3):
            await phone.auth()
            await phone.unlock()
            await phone.act("vpc.web.door", {"open": True})
            await Asking(it, f"n{number}").ask()
            await taken(it)
            it.pass_time(web.LIFE + 1)
            clear_up(it)
        assert it.core.store.state["web"]["unanswered"] == 0 and it.core.store.state["web"]["hold"] is False
        it.pass_time(web.TEN_MINUTES)
        await Asking(it, "a stranger").ask()
        await taken(it)
        it.pass_time(web.LIFE + 1)
        clear_up(it)
        assert it.core.store.state["web"]["unanswered"] == 1  # and the next one, without his door, does
