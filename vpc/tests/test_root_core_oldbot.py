"""While the bot of before answers in the chat (after `--staging` and after `--bot-back`) it knows no button of ours:
no message of vpc-root carries one then, and one sentence says what works at the PC (contracts 16)."""
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from vpc.install import facts_bot
from vpc.root import notices, sayings
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootlogin import signed_in, with_login
from vpc.tests.fixtures.rootparts import Asking

NOBODY = "http://127.0.0.1:1"
ROOT = Path(__file__).resolve().parents[1] / "root"
DEVICE = "0123456789abcdef"
ENTRY = {"browser": "Chrome on Windows", "id": DEVICE, "login": {"round": 1}}
ASKS = {"req": "r1", "browser": "Firefox on Linux", "origin": "https://pc.example.test", "same": True, "others": 0}
# every message of vpc-root, and what its sentence has to name beside `sudo vpc lock`
EVERY = [("say", ("A job went back.",), ()), ("paired", ("Phone", "android"), ()),
         ("web_added", ("Chrome", DEVICE), (f"sudo vpc remove {DEVICE}",)), ("lockout", ("5 wrong PINs",), ()),
         ("signed_in", (ENTRY,), ("sudo vpc login off",)), ("login_changed", ({"what": "set", "round": 1},),
         ("sudo vpc login off",)), ("guessing", (), ("sudo vpc login off switches", "sudo vpc off shuts")),
         ("login_ended", ("lab",), ()), ("pin_set", ({"what": "set"},), ()),
         ("pc_joined", ("lab", "pc-lab.docketrun.in"), ()), ("pc_left", ("lab",), ()), ("locked_by", ("lab",), ()),
         ("pc_renamed", ("lab", "workbench"), ()), ("reverted", ("The firewall",), ()), ("code_changed", (), ()), ("damaged", (["pins.json"],), ()),
         ("forward", ("Mail", "New", "Hello", True), ())]
OLD = [{"staging": True}, {"bot_back": True}]


def note(it, **setup) -> None:
    (it.folder / "setup.json").write_text(json.dumps({"state": "done", **setup}))


def buttons(body: dict) -> list[dict]:
    return [one for row in body.get("reply_markup", {}).get("inline_keyboard", []) for one in row]


def data(body: dict) -> list[str]:
    return [one["callback_data"] for one in buttons(body) if "callback_data" in one]


@pytest.mark.parametrize("setup", OLD)
@pytest.mark.parametrize("name, args, commands", EVERY, ids=[one[0] for one in EVERY])
@scenario
async def test_no_button_of_ours_while_the_old_bot_answers(lab, setup, name, args, commands):
    async with lab() as it:
        note(it, **setup)
        getattr(it.core.notices, name)(*args)
        await it.settle(lambda: it.telegram.calls)
        body = it.telegram.calls[0][1]
        assert data(body) == ["k"]                  # OK: the bot of before takes such a message away too
        said = body["text"].rsplit("\n", 1)[1]
        assert said.startswith("At the PC: ") and said.endswith("sudo vpc lock locks this PC.")
        assert all(command in said for command in commands), said


@pytest.mark.parametrize("setup", OLD)
@scenario
async def test_the_question_about_a_browser_keeps_check_and_loses_not_me_also_when_it_changes(lab, setup):
    async with lab() as it:
        note(it, **setup)
        it.core.notices.asked(ASKS)
        await it.settle(lambda: it.telegram.calls)
        it.core.notices.asked({**ASKS, "req": "r2", "others": 1})
        await it.settle(lambda: len(it.telegram.calls) == 2)
        assert [method for method, _ in it.telegram.calls] == ["sendMessage", "editMessageText"]
        for _, body in it.telegram.calls:
            assert [one["text"] for one in buttons(body)] == ["Check"] and "web_app" in buttons(body)[0]
            assert body["text"].endswith(
                "\nAt the PC: sudo vpc login off switches the web login off, sudo vpc off shuts the whole app.")


# what the sentence can tell him to type, and what `vpc` then asks of vpc-root
TYPED = {"sudo vpc lock ": "lock_all", "sudo vpc login off ": "login_off", "sudo vpc off ": "off"}


@pytest.mark.parametrize("password", [True, False], ids=["signed in with the password", "a stranger"])
@scenario
async def test_what_the_question_says_to_type_sends_that_browser_away_for_good(lab, password):
    """A lock leaves a browser that signed in its entry and its right to look, and `login off` leaves a stranger
    waiting: the sentence has to name what ends both, as "Not me" does."""
    async with lab() as it:
        await with_login(it)
        who = await signed_in(it, "new") if password else None
        note(it, bot_back=True)
        await Asking(it, "new").ask()

        def question() -> str:
            return next((body["text"] for _, body in it.telegram.calls if "wants to control" in body["text"]), "")
        await it.settle(question)
        for words, cmd in TYPED.items():
            if words in question().rsplit("\n", 1)[1]:
                await it.admin(cmd)
        assert not it.core.web._waiting
        await refused(Asking(it, "other").ask(), "door_closed")
        if who:                                                 # its entry goes just after the answer
            await it.settle(lambda: who.device not in it.core.devices.all)
            await it.admin("on")                                # so also when he opens the app again
            await refused(who.auth(), "revoked")


@scenario
async def test_at_a_pc_that_takes_passes_the_question_names_the_whole_app(lab):
    async with lab() as it:
        note(it, bot_back=True)
        it.core.login.data["trusts"] = {"host": "pc-lab.docketrun.in", "key": "k", "round": 0}
        it.core.notices.asked(ASKS)
        await it.settle(lambda: it.telegram.calls)
        assert it.telegram.calls[0][1]["text"].endswith("\nAt the PC: sudo vpc off shuts the whole app.")


@pytest.mark.parametrize("passes, says", [
    (False, "At the PC: sudo vpc lock locks this PC."),
    (True, "At the PC: sudo vpc off shuts the whole app, sudo vpc lock locks this PC."),
], ids=["its own password", "takes passes"])
@scenario
async def test_a_login_that_was_switched_off_is_not_to_be_switched_off_again(lab, passes, says):
    async with lab() as it:
        note(it, bot_back=True)
        if passes:
            it.core.login.data["trusts"] = {"host": "pc-lab.docketrun.in", "key": "k", "round": 0}
        it.core.notices.login_changed({"what": "switched off", "round": 1})
        await it.settle(lambda: it.telegram.calls)
        assert it.telegram.calls[0][1]["text"].rsplit("\n", 1)[1] == says


OURS = (ROOT.parent / "systemd" / "claude-rc-bot.service").read_text("utf-8")
THEIRS = "[Service]\nWorkingDirectory=/home/tester/Documents/Telegram_bot\n"


@pytest.mark.parametrize("unit", [THEIRS, "", None], ids=["the bot of before", "masked", "no unit"])
@scenario
async def test_a_unit_that_does_not_run_ours_takes_the_buttons_though_no_flag_says_so(lab, unit):
    """A switch that was cut or went back, and the commands by hand, set neither `staging` nor `bot_back` (28.6)."""
    async with lab() as it:
        note(it, staging=False, bot_back=False)
        it.core.notices.bot_unit = it.folder / "claude-rc-bot.service"
        if unit is not None:
            it.core.notices.bot_unit.write_text(unit)
        it.core.notices.say("one")
        await it.settle(lambda: it.telegram.calls)
        assert data(it.telegram.calls[0][1]) == ["k"]


@scenario
async def test_with_our_unit_in_place_the_buttons_stay(lab):
    async with lab() as it:
        it.core.notices.bot_unit = it.folder / "claude-rc-bot.service"
        it.core.notices.bot_unit.write_text(OURS)
        it.core.notices.say("one")
        await it.settle(lambda: it.telegram.calls)
        assert data(it.telegram.calls[0][1]) == ["k", "vpc:lock:mercy"]


def test_a_real_vpc_root_looks_at_the_unit_that_the_setup_writes():
    """The lab gives none, so that no test reads the unit of the PC that runs it."""
    core = SimpleNamespace(config=SimpleNamespace(test=False, token="", bot_api=""), clock=None,
                           store=SimpleNamespace(state={"chat": []}))
    assert notices.Notices(core).bot_unit == Path("/") / facts_bot.UNIT
    core.config.test = True
    assert notices.Notices(core).bot_unit is None


@scenario
async def test_a_button_that_opens_the_app_stays(lab):
    async with lab() as it:
        note(it, bot_back=True)
        it.core.notices.guessing()
        it.core.notices.pc_joined("lab", "pc-lab.docketrun.in")
        await it.settle(lambda: len(it.telegram.calls) == 2)
        assert [[one["text"] for one in buttons(body)] for _, body in it.telegram.calls] == [
            ["Web login", "OK"], ["Take it off", "OK"]]


@scenario
async def test_at_a_pc_that_takes_passes_switching_its_own_login_off_would_not_help(lab):
    """There the password is another PC's: `vpc login off` leaves the trust, so the whole app is what can be shut."""
    async with lab() as it:
        note(it, bot_back=True)
        it.core.login.data["trusts"] = {"host": "pc-lab.docketrun.in", "key": "k", "round": 0}
        it.core.notices.login_changed({"what": "changed", "round": 0})
        await it.settle(lambda: it.telegram.calls)
        said = it.telegram.calls[0][1]["text"]
        assert "sudo vpc off shuts the whole app" in said and "login off" not in said


@scenario
async def test_one_that_was_waiting_when_the_old_bot_came_back_goes_without_them(lab):
    async with lab() as it:
        it.core.notices.api.waits = (60,)
        it.core.notices.api.config.bot_api = NOBODY
        it.core.notices.say("one")
        note(it, bot_back=True)
        await it.again()
        await it.settle(lambda: it.telegram.calls)
        assert data(it.telegram.calls[0][1]) == ["k"]


@scenario
async def test_with_our_bot_answering_the_buttons_are_there(lab):
    """After `--golive`, and on a PC whose setup.json says nothing of either."""
    async with lab() as it:
        note(it, staging=False, bot_back=False)
        it.core.notices.say("one")
        await it.settle(lambda: it.telegram.calls)
        body = it.telegram.calls[0][1]
        assert data(body) == ["k", "vpc:lock:mercy"] and body["text"] == "<b>mercy</b>\none"


def test_every_button_of_ours_has_its_words():
    """A new button without its command would go and leave nothing in its place."""
    source = (ROOT / "sayings.py").read_text("utf-8") + (ROOT / "notices.py").read_text("utf-8")
    assert set(re.findall(r'f"vpc:(\w+):', source)) == set(sayings.AT_THE_PC)
