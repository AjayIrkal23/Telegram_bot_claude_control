"""The stand-in for Telegram as a case meets it (the bot's number, a quiet line, two polls of one token), and a machine
that is used for the next row. No machine, and nothing is built."""
import asyncio

from vpc.tests.machines import bench, standin
from vpc.tests.machines.case import Case


def test_the_stand_in_bot_has_the_number_of_the_token_it_is_asked_with():
    async def ask():
        async with standin.Telegram() as told:
            return [(await told.answer(token, "getme", {}, None))["id"] for token in ("1000001:a", "1000002:b")]
    assert asyncio.run(ask()) == [1000001, 1000002]          # "the same bot" is what the setup asks with these


def test_a_quiet_telegram_hands_nothing_to_a_poll_that_already_waits():
    """What is sent while Telegram is away is still there afterwards, also for a bot that was asking just then."""
    async def ask():
        async with standin.Telegram() as told:
            waiting = asyncio.ensure_future(told.answer("1000001:a", "getupdates", {"timeout": 1}, asyncio.StreamReader()))
            await asyncio.sleep(0.05)
            told.quiet(True)
            told.say("/status", user=7)
            done, _ = await asyncio.wait({waiting}, timeout=0.3)
            waiting.cancel()
            return bool(done), told.pending()
    assert asyncio.run(ask()) == (False, 1)


def test_a_409_is_between_two_that_ask_for_one_bot_alone():
    """Telegram refuses a second long poll for the same token; a second bot is not in the way of the first."""
    async def ask(second: str) -> str:
        async with standin.Telegram() as told:
            idle = asyncio.StreamReader()
            first = asyncio.ensure_future(told.answer("1000001:a", "getupdates", {"timeout": 2}, idle))
            await asyncio.sleep(0.05)
            look = asyncio.ensure_future(told.answer(second, "getupdates", {"timeout": 1}, asyncio.StreamReader()))
            done = await asyncio.gather(first, look, return_exceptions=True)
            return "409" if any(isinstance(one, Exception) for one in done) else "both"
    assert asyncio.run(ask("1000001:a")) == "409"
    assert asyncio.run(ask("1000001:another-secret")) == "409"
    assert asyncio.run(ask("1000002:b")) == "both"


def test_the_bot_with_a_new_secret_gets_what_the_owner_sends():
    async def ask():
        async with standin.Telegram() as told:
            await told.answer("1000001:a", "getupdates", {"timeout": 0}, asyncio.StreamReader())
            told.say("/start", user=7)
            got = await told.answer("1000001:another-secret", "getupdates", {"timeout": 1}, asyncio.StreamReader())
            return [one["message"]["text"] for one in got]
    assert asyncio.run(ask()) == ["/start"]


def test_a_bot_with_a_chat_of_its_own_shares_nothing_with_the_first():
    """`join.bots`: what one bot is told and what it draws never turns up at the other."""
    async def ask():
        async with standin.Telegram() as told:
            other = told.bot("1000002:b")
            await told.answer("1000001:a", "getupdates", {"timeout": 0}, asyncio.StreamReader())
            other.say("/start", user=7)
            got = await told.answer("1000002:another-secret", "getupdates", {"timeout": 1}, asyncio.StreamReader())
            await told.answer("1000002:b", "sendmessage", {"chat_id": 7, "text": "studio"}, None)
            await told.answer("1000002:b", "setmydescription", {"description": "its board"}, None)
            return ([one["message"]["text"] for one in got], told.pending(), told.texts(), other.texts(),
                    told.profile, other.profile)
    assert asyncio.run(ask()) == (["/start"], 0, [], ["studio"], {}, {"description": "its board"})


def test_a_machine_that_is_used_again_gets_a_phone_that_is_connected_anew(monkeypatch, tmp_path):
    asked = []

    async def again(world, **_):
        asked.append(world.d)
    monkeypatch.setattr(bench, "again", again)
    made = bench.Bench("22.04-x11", tmp_path)
    made.needs, made.m, made.d, made.s = "tree", object(), object(), object()
    world = asyncio.run(made.world(Case(None, None), tmp_path))
    assert asked == [made.d] and world.d is made.d
