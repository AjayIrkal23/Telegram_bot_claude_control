"""A refusal that is still owed after a crash (contracts 26.2): its page is the one that the request would have got."""
from telegram.error import NetworkError

from fakepcs import entry, pcs
from listenrig import Rig, run, seed, until, world  # noqa: F401 - `world` is a fixture


def test_a_lock_command_that_is_owed_after_a_crash_is_still_a_lock_command(world):
    """`/lock` on a PC without the app, refused for the one that has it: the page says that nothing is locked, so the command has to stay,
    and nothing else of what he typed."""
    async def test(tg):
        def found():
            return pcs(entry("girni", since=1, host=""), entry("mercy", since=2), me="girni")

        seed(tg, found())
        girni = Rig(tg, found(), world).start()
        await until(lambda: girni.listener.board_read)
        real, ident, down = girni.listener.updates, tg.next, []

        async def updates(offset, timeout, limit=100):
            if down:
                raise NetworkError("the line stays down")
            if offset == ident + 1:
                down.append(1)
                tg.swallow("getupdates")                # Telegram confirms, and the answer is lost
            return await real(offset, timeout, limit)

        girni.listener.updates = updates
        tg.say("/lock now please")
        await until(lambda: girni.listener.refusals and tg.pending() == 0)
        await girni.kill()
        assert "please" not in girni.book.note("refusals")
        again = Rig(tg, found(), world).start()
        await until(lambda: again.absent)
        assert again.absent == [("/lock", "mercy")]
        await again.end()

    run(test)
