"""The buttons under the messages of vpc-root (contracts 16 and 25.5, ui-chat.md 4): they act at once, only the two that shut a door for
him too ask first, and none gives access."""
import asyncio

import pytest
from telegram import InlineKeyboardButton as Btn
from telegram.error import BadRequest

import peerway
import ui
import vpc_tap
from fakeassist import GIRNI, MERCY, assist_on, changed
from fakechat import Chat


def both(two, **mercy):
    assist_on(two[0], MERCY, **mercy)
    assist_on(two[1], GIRNI)
    return two


def under(chat: Chat, data: str, text: str = "mercy\nSomething happened") -> int:
    return chat.root_says(text, Btn("x", callback_data=data))


def test_the_buttons_under_a_message_of_vpc_root(two):
    async def run():
        both(two)
        chat = Chat()
        ask = chat.root_says("mercy\nA browser wants to control mercy", Btn("Not me", callback_data="vpc:deny:mercy:req_1-x"))
        assert await chat.press("vpc:deny:mercy:req_1-x", ask) == ["Refused."]
        assert two[0].asked == [("deny_web", {"req": "req_1-x"})] and not two[1].asked
        assert chat.text(ask) == "mercy\nA browser wants to control mercy\nRefused." and chat.labels(ask) == ["OK"]
        added = chat.root_says("girni\nphone is connected.", Btn("Remove", callback_data="vpc:remove:girni:" + "b" * 16))
        two[1].here = True                                            # girni takes it: the button is about girni
        assert await chat.press("vpc:remove:girni:" + "b" * 16, added) == ["Removed."]
        # the next day he still reads what was removed
        assert two[1].asked == [("remove", {"device": "b" * 16})] and chat.text(added) == "girni\nphone is connected.\nRemoved."
        told = chat.root_says("girni\nNew device", Btn("Lock everything", callback_data="vpc:lock:girni"))
        assert await chat.press("vpc:lock:girni", told) == ["Locked: girni, mercy."]
        assert changed(two[0])[-1] == "lock_all" == changed(two[1])[-1] and chat.labels(told) == ["Lock everything", "OK"]
        await chat.press("k", told)
        assert told not in chat.messages

    asyncio.run(run())


def test_not_me_signs_the_password_out_and_says_when_it_was_one_before(two):
    async def run():
        says = iter(["now", "already", "old"])
        both(two, not_me=lambda **_: {"done": next(says)})
        chat = Chat()
        first = under(chat, "vpc:notme:mercy:dev_1:3")
        assert await chat.press("vpc:notme:mercy:dev_1:3", first) == ["Signed out."]
        assert two[0].asked == [("not_me", {"device": "dev_1", "round": 3})]
        assert chat.text(first) == f"mercy\n{vpc_tap.SIGNED_OUT}{vpc_tap.COMES_BACK}"
        assert chat.labels(first) == ["Set a new one", "OK"] and chat.buttons(first)[0].web_app.url.startswith(f"https://{MERCY}/tg/")
        again = under(chat, "vpc:notme:mercy::3")               # the password as a whole: no device
        assert await chat.press("vpc:notme:mercy::3", again) == ["Done already."]
        assert two[0].asked[-1] == ("not_me", {"round": 3}) and chat.labels(again) == ["x", "OK"]
        late = under(chat, "vpc:notme:mercy:dev_1:2")
        assert await chat.press("vpc:notme:mercy:dev_1:2", late) == [vpc_tap.OLD[:200]]
        assert chat.text(late) == f"mercy\n{vpc_tap.OLD}" and chat.labels(late) == ["OK"]

    asyncio.run(run())


def test_not_me_at_a_pc_that_only_takes_passes_offers_no_new_password(two):
    async def run():
        both(two, not_me={"done": "now", "trust_ended": True})
        chat = Chat()
        note = under(chat, "vpc:notme:mercy:dev_1:0")
        said = vpc_tap.TRUST_ENDED.format(pc="mercy")
        assert await chat.press("vpc:notme:mercy:dev_1:0", note) == [said]
        assert chat.text(note) == f"mercy\n{said}" and chat.labels(note) == ["OK"]

    asyncio.run(run())


def test_a_refused_browser_that_shut_the_web_login_says_so(two):
    async def run():
        both(two, deny_web={"login_shut": True})
        chat = Chat()
        ask = under(chat, "vpc:deny:mercy:req")
        assert await chat.press("vpc:deny:mercy:req", ask) == ["Signed out."]
        assert chat.text(ask) == f"mercy\n{vpc_tap.SIGNED_OUT}" and chat.labels(ask) == ["Set a new one", "OK"]

    asyncio.run(run())


def test_the_two_that_shut_a_door_for_him_ask_first_and_work_once(two):
    async def run():
        both(two, login_off=True)
        chat = Chat()
        for kind, cmd, yes, keep, done in (("loginoff", "login_off", "Switch the password off", "Keep it on",
                                            "The web login of mercy is off."),
                                           ("closedoor", "close_door", "Close the browser door", "Keep it open",
                                            "The browser door of mercy is closed. Open it again in the app.")):
            two[0].asked.clear()
            note = under(chat, f"vpc:{kind}:mercy")
            assert await chat.press(f"vpc:{kind}:mercy", note) == [""]
            # under a question "OK" would read like a yes
            assert not two[0].asked and chat.labels(note) == [yes, keep] and chat.buttons(note)[1].callback_data == "k"
            data = chat.buttons(note)[0].callback_data
            assert await chat.press(data, note) == [done]
            assert two[0].asked == [(cmd, {})] and chat.text(note) == f"mercy\n{done}"
            assert await chat.press(data, note) == ["Done already."]
            assert await chat.press(f"vpc:{kind}:mercy:unknown", note) == ["That question is old. Here it is again."]
            assert len(two[0].asked) == 1 and chat.labels(note) == [yes, keep]

    asyncio.run(run())


def test_a_pc_with_many_made_up_names_hides_no_pc_that_is_open(two, monkeypatch):
    """A popup ends at 200 characters: what is longer comes as a message too, with forty buttons at most. Those not reached he joined himself."""
    made_up = [f"{'a' * 18}{n:02d}" for n in range(40)]
    unsure = [["studio", *made_up], [], []]

    async def found(bot):
        return ["mercy"], unsure.pop(0), ["girni"], [], []
    monkeypatch.setattr(vpc_tap, "lock_all", found)

    async def run():
        both(two)
        chat = Chat()
        note = under(chat, "vpc:lock:mercy")
        popup, = await chat.press("vpc:lock:mercy", note)
        assert len(popup) == 200 and "girni" not in popup
        said = max(chat.messages)
        assert said != note and f"Not confirmed: studio, {', '.join(made_up[:38])} and 2 more. Not reached from here: girni." in chat.text(said)
        assert chat.labels(said) == [*(f"Lock {name}" for name in ("girni", "studio", *made_up[:38])), "OK"]
        assert chat.buttons(said)[0].callback_data == "vpc:lock:girni"
        before = set(chat.messages)                                 # what fits: the popup alone
        assert await chat.press("vpc:lock:mercy", note) == ["Locked: mercy. Not reached from here: girni."]
        assert set(chat.messages) == before
        chat.fail["answer"] = [BadRequest("Query is too old")]      # no popup any more: the message has the button too
        assert await chat.press("vpc:lock:mercy", note) == []
        assert "Not reached from here: girni." in chat.text(max(chat.messages)) and chat.labels(max(chat.messages)) == ["Lock girni", "OK"]

    asyncio.run(run())


@pytest.mark.parametrize("page", ["mine", "theirs"])
def test_made_up_names_keep_the_answer_to_lock_everything_from_nobody(two, monkeypatch, page):
    """Telegram refuses a text over 4096 characters, and then he sees nothing. Here five joined PCs send a hundred names in each group."""
    def made_up(pc: str) -> list[str]:
        return [f"{pc}-{'x' * 12}-{n:02d}" for n in range(100)]

    async def rows():
        return [{"name": f"lab{n}", "host": f"pc-lab{n}.docketrun.in", "online": n > 0, "page": page} for n in range(6)]

    async def lock_all(entry):
        return {"locked": made_up(f"a{entry.name[-1]}"), "missed": made_up(f"b{entry.name[-1]}")}
    monkeypatch.setattr(peerway, "rows", rows)
    monkeypatch.setattr(peerway, "lock_all", lock_all)
    his = ["girni", "lab0", "lab1", "lab2", "lab3", "lab4", "lab5"]
    missing = 5 * (1 + (20 if page == "theirs" else 39)) - 38       # 20 names count in each group; the two that are not reached leave room for 38

    async def run():
        both(two)
        chat = Chat()
        await chat.command("/lock")
        note = under(chat, "vpc:lock:mercy")
        assert await chat.press("vpc:lock:mercy", note)
        for shown in (chat.text(), chat.text(max(chat.messages))):
            assert "Locked: mercy" in shown and f"Not confirmed: {', '.join(his[2:])}, " in shown
            assert f" and {missing} more. Not reached from here: girni, lab0." in shown
            assert ("and 61 more. Not confirmed" in shown) == (page == "theirs")        # mercy and 20 names of each of the five
        for labels in (chat.labels(), chat.labels(max(chat.messages))):
            locks = [label for label in labels if label.startswith("Lock ")]
            assert locks[:7] == [f"Lock {name}" for name in his] and len(locks) == 40

    asyncio.run(run())


def test_a_long_reason_of_a_button_comes_whole(two):
    async def run():
        why = f"{'It broke. ' * 30}The browser is still let in at mercy."
        both(two, deny_web=RuntimeError(why))
        chat = Chat()
        ask = under(chat, "vpc:deny:mercy:req")
        assert await chat.press("vpc:deny:mercy:req", ask) == [why[:200]]
        assert chat.text(max(chat.messages)) == why and chat.labels(ask) == ["x", "OK"]

    asyncio.run(run())


def test_a_stranger_reaches_nothing_of_assist(two, monkeypatch):
    async def run():
        both(two)
        monkeypatch.setattr(ui, "ALLOWED", {7})
        chat = Chat()
        await chat.command("/lock")
        await chat.command("/status")
        assert await chat.press("vpc:lock:mercy", under(chat, "vpc:lock:mercy")) == [ui.DENY_TEXT]
        assert not two[0].asked and not two[1].asked and not two[0].calls

    asyncio.run(run())


def test_a_button_of_a_message_that_cannot_be_carried_out_keeps_it(two):
    async def run():
        both(two)
        del two[1].answers["vpc"]                                             # girni is switched off
        chat = Chat()
        ask = chat.root_says("girni\nA browser wants to control girni", Btn("Not me", callback_data="vpc:deny:girni:r1"))
        before = chat.text(ask)
        assert await chat.press("vpc:deny:girni:r1", ask) == ["girni does not answer. /start shows which PCs are online."]
        assert chat.text(ask) == before and chat.labels(ask) == ["Not me", "OK"]
        assert await chat.press("vpc:deny:nobody:r1", ask) == ["That PC is not in your list any more."]
        for bad in ("vpc:deny:mercy", "vpc:deny:mercy:" + "x" * 65, "vpc:off:mercy", "vpc:deny:mercy:a b", "vpc:lock:mercy:x",
                    "vpc:remove:mercy:../x", "vpc:notme:mercy:dev:x", "vpc:loginoff:mercy:a:b"):
            assert await chat.press(bad, ask) == ["That button is from before."], bad
        assert not two[0].asked

    asyncio.run(run())
