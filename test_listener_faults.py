"""Rules 4 to 8 of contracts 26.2 and what goes wrong: network, token, webhook, old taps and words, secrets, the lock. The real listener
against faketelegram (numbers made small); rules 1 to 3 are in `test_listener.py`."""
import asyncio
import json
import logging
import time

from telegram.error import TelegramError

import listen_tell
import listener
from fakepcs import entry, pcs
from listenrig import ABSENT, TOKEN, Rig, alone, application, both, run, seed, two, until, world  # noqa: F401


def test_rule_4_a_pc_alone_listens_at_once_and_one_of_two_stands_by(world):
    async def test(tg):
        rig = await alone(tg, world)
        await until(lambda: rig.listened[:1] == [True] and tg.listeners == 1, 2)
        state = json.loads(rig.alive.read_text())
        assert state["listening"] and state["state"] == "ok" and state["username"] == "fake_bot" and rig.alive.stat().st_mode & 0o077 == 0
        await rig.end()
        seed(tg, two("girni"))
        girni = Rig(tg, two("girni"), world).start()
        await asyncio.sleep(0.6)
        assert not girni.listening and girni.lefts

    run(test)


def test_rule_4_what_a_stop_broke_off_is_told_once_telegram_answers(world):
    async def test(tg):
        rig = await alone(tg, world)

        async def hangs(update):
            await asyncio.sleep(60)

        rig.listener.app.handlers[0][0].callback = lambda update, ctx: hangs(update)
        tg.tap("y:laptop:key:mark")
        await until(lambda: rig.book.broken())
        await rig.kill()
        again = Rig(tg, pcs(entry("laptop")), world).start()
        await until(lambda: "laptop stopped in the middle of: Stop a session. Look whether it was done." in tg.texts())
        await asyncio.sleep(0.3)
        assert again.done == [] and again.book.broken() == [] and sum("stopped in the middle" in t for t in tg.texts()) == 1

    run(test)


def test_rule_5_without_network_it_stands_by_and_listens_again_when_it_is_back(world, monkeypatch):
    async def test(tg):
        rig = await alone(tg, world)
        tg.quiet(True)
        await until(lambda: not rig.listening, 16)      # one long poll and one look, each to its read timeout
        assert json.loads(rig.alive.read_text())["state"] == "waiting" and not rig.task.done()
        monkeypatch.setattr(listen_tell, "ALIVE_EVERY", 0)
        written = rig.alive.stat().st_mtime_ns
        await asyncio.sleep(1)
        assert rig.alive.stat().st_mtime_ns == written     # nothing answers: no sign of life, however often it could be written
        tg.quiet(False)
        await until(lambda: rig.listening, 5)
        tg.say("back")
        await until(lambda: rig.done == ["back"])

    run(test)


def test_rule_5_a_token_that_is_revoked_and_a_webhook(world):
    async def test(tg):
        rig = await alone(tg, world)
        tg.webhook("https://hooks.example.test/x")
        await until(lambda: rig.listener.status == "webhook" and not rig.listening)
        await until(lambda: any("hooks.example.test" in t for t in tg.texts()))
        tg.webhook("")
        await until(lambda: rig.listening and rig.listener.status == "ok")
        assert sum("Another service" in t for t in tg.texts()) == 1
        tg.revoke(TOKEN)
        await until(lambda: rig.listener.status == "token")
        assert not rig.listening and json.loads(rig.alive.read_text())["state"] == "token"
        tg.revoked.clear()
        rig.wake.set()                                  # what SIGHUP does
        await until(lambda: rig.listener.status == "ok" and rig.listening)

    run(test)


def test_no_line_of_the_log_holds_the_token(world, caplog):
    async def test(tg):
        tg.revoke(TOKEN)
        app = application(tg.url, None)
        task = asyncio.create_task(listener.run(app, pcs(entry("laptop")), book=Rig(tg, pcs(entry("laptop")), world).book,
                                                wake=asyncio.Event(), on_listen=None, left=lambda app: None, absent=None))
        await until(lambda: "does not take the token" in caplog.text)
        try:
            await app.bot.initialize()                   # the text of this error holds the token
        except TelegramError:
            logging.getLogger("claude-rc-bot").exception("and as an exception, %s", TOKEN)
        task.cancel()
        await asyncio.wait({task})
        assert TOKEN not in caplog.text and "<token>" in caplog.text

    run(test)


def test_rule_6_taps_that_waited_over_a_start_are_not_done_except_those_that_take_away(world):
    async def test(tg):
        tg.tap("y:laptop:key:mark")
        tg.tap("vpc:remove:laptop:abc")
        tg.tap("x:laptop:key")
        rig = await alone(tg, world)
        await until(lambda: len(rig.done) == 2 and tg.answered)
        assert sorted(rig.done) == ["vpc:remove:laptop:abc", "x:laptop:key"]
        assert [a["text"] for a in tg.answered] == ["That tap waited while no PC was on. Tap again if it still matters."]

    run(test)


def test_more_than_fifty_old_words_are_all_named(world):
    async def test(tg):
        for n in range(60):
            tg.say(f"w{n}", date=int(time.time()) - 360)
        await alone(tg, world)
        await until(lambda: "w59" in "".join(tg.texts()))
        assert all(f"“w{n}”" in " ".join(tg.texts()) for n in range(60))

    run(test)


def test_what_telegram_does_not_take_is_said_later(world):
    async def test(tg):
        tg.bad = {"sendmessage"}
        rig = await alone(tg, world)
        tg.say("vpc1.abcdef")
        await until(lambda: rig.listener.unsaid)
        tg.bad = set()
        await until(lambda: tg.texts() == ["That looked like a secret. It was deleted here and not kept."])
        await asyncio.sleep(0.3)
        assert rig.listener.unsaid == [] and len(tg.texts()) == 1

    run(test)


def test_a_refusal_whose_confirming_lost_its_answer_is_still_shown(world):
    async def test(tg):
        seed(tg, two("girni"))
        girni = Rig(tg, two("girni"), world).start()
        real, lost = girni.listener.updates, []

        async def updates(offset, timeout, limit=100):
            if limit == 1 and offset == ident + 1 and not lost:
                lost.append(1)
                tg.swallow("getupdates")                # Telegram confirms, and the answer is lost
            return await real(offset, timeout, limit)

        girni.listener.updates = updates
        ident = tg.next
        tg.tap("y:mercy:key:mark")
        await until(lambda: girni.absent)
        await asyncio.sleep(0.5)
        assert lost and girni.absent == [("y:mercy:key:mark", "mercy")] and tg.pending() == 0

    run(test)


def test_old_words_are_named_and_telegrams_clock_counts(world):
    """This PC is 10 minutes behind Telegram. What is fresh there is fresh; what is 6 minutes old there is named."""
    async def test(tg):
        tg.skew = 600
        theirs = int(time.time()) + 600
        tg.say("old words", date=theirs - 360)
        tg.say("/projects", date=theirs - 360)
        tg.say("/lock", date=theirs - 360)
        tg.say("fresh")
        rig = await alone(tg, world)
        await until(lambda: len(rig.done) == 2)
        assert rig.done == ["/lock", "fresh"]
        await until(lambda: tg.texts())
        assert tg.texts() == ["While no PC was on you sent: “old words”, /projects. Send it again if it still matters."]

    run(test)


def test_secrets_are_deleted_and_a_stray_code_is_not_repeated(world):
    async def test(tg):
        rig = await alone(tg, world)
        kept = tg.say("vpc1.abcdef")
        tg.say("abcDEF123456789012#zyx987654321")
        await until(lambda: len(tg.sent) == 2)
        assert sorted(tg.texts()) == ["No login is waiting for a code here.", "That looked like a secret. It was deleted here and not kept."]
        assert rig.done == [] and [m for _, m, _ in tg.asked if m == "deletemessage"] and rig.book.known(kept)
        assert b"vpc1" not in (world / "laptop.sqlite").read_bytes() + (world / "laptop.sqlite-wal").read_bytes()

    run(test)


def test_rule_7_and_the_setup_of_a_pc_that_is_alone(world):
    """`/start setup-x` of an installer waits ABSENT, then is answered as `/start`; a tap after it is served."""
    async def test(tg):
        rig = await alone(tg, world)
        began = time.monotonic()
        tg.say("/start setup-abc123")
        await asyncio.sleep(ABSENT * 0.7)
        assert rig.done == [] and tg.pending() == 1 and not rig.listening
        await until(lambda: rig.done == ["/start setup-abc123"])
        assert time.monotonic() - began >= ABSENT
        tg.tap("x:laptop:key")
        await until(lambda: len(rig.done) == 2)
        assert tg.pending() == 0

    run(test)


def test_rule_8_a_line_says_that_another_pc_had_the_chat(world):
    async def test(tg):
        found = pcs(entry("girni", since=1), entry("mercy", since=2, listened=int(time.time())), me="girni")
        seed(tg, found)
        girni = Rig(tg, found, world).start()
        tg.say("gps")
        await until(lambda: girni.done == ["gps"] and tg.texts())
        assert tg.texts() == ["mercy had the chat and did not take this. If you had just started something there, look whether it was done."]
        await girni.end()
        tg.sent.clear()
        again = Rig(tg, found, world).start()
        again.listener.byes.add("mercy")                 # it gave the chat up
        tg.say("two")
        await until(lambda: again.done == ["two"])
        await asyncio.sleep(0.3)
        assert tg.texts() == []

    run(test)


def test_a_lock_runs_on_whoever_looks_and_goes_on_to_the_pc_it_names(world):
    async def test(tg):
        girni, mercy = await both(tg, world)
        tg.say("gps")
        await until(lambda: girni.listening)
        tg.tap("vpc:lock:mercy")                        # no peer link: girni locks what it reaches, and hands it over
        await until(lambda: mercy.done == ["vpc:lock:mercy"])
        assert girni.done == ["gps", "vpc:lock:mercy"]
        await until(lambda: tg.pending() == 0)

    run(test)
