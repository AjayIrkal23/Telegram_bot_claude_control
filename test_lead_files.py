"""What he sends while mercy's bot is down (a deploy, a crash, no network): files are kept, old taps are not carried out. The real application, with a
Telegram that holds updates until they are confirmed, as the real one does."""
import asyncio
import json

import pytest
from telegram.ext import Application

import bot
import files_ui
import lead
from fakechat import SESSION
from fakefiles import idle, pcs, waiting  # noqa: F401
from test_wire import CHAT, HIM, FakeTelegram

CONFLICT = (409, {"ok": False, "error_code": 409, "description": "Conflict: terminated by other getUpdates request"})
BROKEN = (502, {"ok": False, "error_code": 502, "description": "Bad Gateway"})


class Net(FakeTelegram):
    """updates: what waits. trouble: answers for the coming getUpdates, None for a good one. most: how many come at once."""

    def __init__(self, updates: list, trouble: tuple = (), most: int = 100):
        super().__init__()
        self.updates, self.trouble, self.most = updates, list(trouble), most

    async def do_request(self, url, method, request_data=None, *args, **kwargs):
        if not url.endswith("/getUpdates"):
            return await super().do_request(url, method, request_data, *args, **kwargs)
        if self.trouble and (answer := self.trouble.pop(0)):
            return answer[0], json.dumps(answer[1]).encode()
        offset = int(((request_data and request_data.parameters) or {}).get("offset") or 0)
        self.updates = [update for update in self.updates if update["update_id"] >= offset]
        return 200, json.dumps({"ok": True, "result": self.updates[:self.most]}).encode()


def message(number: int, **what) -> dict:
    return {"update_id": number, "message": {"message_id": number, "date": 1766460000, "chat": CHAT, "from": HIM, **what}}


def document(number: int) -> dict:
    return message(number, document={"file_id": f"f{number}", "file_unique_id": "u", "file_name": f"n{number}.pdf", "file_size": 2000})


STOP = {"update_id": 6, "callback_query": {"id": "1", "from": HIM, "chat_instance": "c", "data": "y:mercy:abc",
                                          "message": message(6, text="x")["message"]}}
START = message(7, text="/start", entities=[{"type": "bot_command", "offset": 0, "length": 6}])


@pytest.fixture
def leader(pcs, monkeypatch):
    """leader(net, check): runs `check(listener, started, net)` with the real application on mercy."""
    pcs[0].answers |= {"session": SESSION, "stop": None}
    heard = []

    async def beat(_):
        return heard
    monkeypatch.setattr(lead, "beat", beat)

    def run(net, check):
        async def inside():
            app, started = bot.build(Application.builder().token("1:x").request(net).get_updates_request(net)), []
            await app.initialize()
            await app.start()

            async def start_polling(self, **kw):
                started.append(kw["drop_pending_updates"])
            monkeypatch.setattr(type(app.updater), "start_polling", start_polling)
            await check(lead.Listener(app, list(pcs)), started)
            await asyncio.sleep(files_ui.GATHER + 0.1)
            await idle()
            await app.stop()
            await app.shutdown()
            assert not pcs[0].did("stop") and not net.calls("answerCallbackQuery")      # the old tap is not carried out
        asyncio.run(asyncio.wait_for(inside(), 20))
    return run


def files_kept() -> list[str]:
    return [f["file_id"] for q in waiting() for f in q["files"]]


def test_files_wait_beside_an_old_stop_tap(leader):
    net = Net([document(5), STOP, START, document(8)])

    async def check(listener, started):
        await listener.step()
        assert started == [False]
    leader(net, check)
    assert files_kept() == ["f5", "f8"]
    assert ["2 files" in sent["text"] for sent in net.calls("sendMessage")] == [True]    # one question, and no answer to the old /start


def test_the_other_pc_still_listens(leader):
    """Telegram answers with a conflict: mercy does not begin by throwing away what waits, it asks again with its next beat."""
    net = Net([document(5), STOP], trouble=(CONFLICT, BROKEN))

    async def check(listener, started):
        for _ in range(2):
            await listener.step()
            assert started == [] and len(net.updates) == 2 and not files_kept()
        await listener.step()
        assert started == [False]
    leader(net, check)
    assert files_kept() == ["f5"]


def test_the_line_breaks_halfway(leader):
    """What has been read is not read a second time, and nothing between is left out."""
    net = Net([document(5), document(6), STOP | {"update_id": 7}, document(8)], trouble=(None, CONFLICT), most=2)

    async def check(listener, started):
        await listener.step()
        assert started == []
        await listener.step()
        assert started == [False]
    leader(net, check)
    assert files_kept() == ["f5", "f6", "f8"]


def test_a_pc_that_takes_over_answers_everything(leader, pcs):
    """girni listens because mercy is silent: it leaves all that waits to the handlers, as before."""
    net = Net([document(5)])

    async def check(listener, started):
        listener.leads, listener.wanted = False, lambda: asyncio.sleep(0, True)
        await listener.step()
        assert started == [False] and len(net.updates) == 1
    leader(net, check)
