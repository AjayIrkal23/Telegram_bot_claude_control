"""What happens while mercy and girni both listen: today's lead.py of the running bot, python-telegram-bot, two PCs that do not reach each other."""
import asyncio, collections, logging, random, sys, time
RUNNING = "/home/mercy/CODE_FILES/Telegram_bot_claude_control"
sys.path[:0] = [RUNNING, sys.path[0]]; sys.dont_write_bytecode = True
import os; os.environ.update(PCS="mercy,girni", PC_NAME="mercy", TELEGRAM_BOT_TOKEN="1:x", ALLOWED_USER_IDS="7", HOME="/nonexistent")
import lead; from pathlib import Path
from telegram.ext import Application, TypeHandler
from telegram import Update
from standin import Telegram
STEP = float(sys.argv[1]); lead.STEP_BACK = STEP; lead.beat = lambda pcs: asyncio.sleep(0, []); lead.silent_for = lambda: float("inf")
class Pc:
    def __init__(s, name, here): s.name, s.here = name, here
async def main():
    tg = Telegram(delay=0.12); port = await tg.start(); got = collections.defaultdict(list); conflicts = []; begin = time.monotonic(); tasks = []
    for me in ("mercy", "girni"):
        app = Application.builder().token("1:x").base_url(f"http://127.0.0.1:{port}/bot").concurrent_updates(True).build()
        async def seen(update, ctx, me=me): got[update.update_id].append((me, time.monotonic()))
        app.add_handler(TypeHandler(Update, seen)); listener = lead.Listener(app, [Pc("mercy", me == "mercy"), Pc("girni", me == "girni")])
        real = listener.on_error; listener.on_error = lambda e, me=me, real=real: (conflicts.append((round(time.monotonic() - begin, 1), me)), real(e))
        async def loop(app=app, listener=listener):
            await app.initialize(); await app.start()
            try:
                while True: await listener.step(); await asyncio.sleep(lead.BEAT if listener.leads else lead.CHECK)
            finally: await (app.updater.stop() if app.updater.running else asyncio.sleep(0)); await app.stop(); await app.shutdown()
        tasks.append(asyncio.ensure_future(loop()))
        if me == "mercy": first = (app, listener)
    await asyncio.sleep(12); sent = {}; gave = []
    if len(sys.argv) > 3:                               # "mercy lets go": for so many seconds it does not listen, then it takes the chat back
        async def let_go():
            await asyncio.sleep(15); real = first[1].wanted; gave.append(time.monotonic() - begin)
            async def no(): return False
            first[1].wanted = no; await asyncio.sleep(float(sys.argv[3])); first[1].wanted = real; gave.append(time.monotonic() - begin)
        tasks.append(asyncio.ensure_future(let_go()))
    while time.monotonic() - begin < float(sys.argv[2]):
        i = tg.push(callback_query={"id": "1", "from": {"id": 7, "is_bot": False, "first_name": "A"}, "chat_instance": "1", "data": "x"}); sent[i] = time.monotonic(); await asyncio.sleep(random.uniform(.2, .5))
    await asyncio.sleep(8); [t.cancel() for t in tasks]; await asyncio.gather(*tasks, return_exceptions=True)
    count = collections.Counter(tuple(sorted(m for m, _ in got[i])) for i in sent); late = sorted(got[i][0][1] - t for i, t in sent.items() if got[i])
    girni = sorted(round(t - begin) for i in sent for m, t in got[i] if m == "girni")
    print("sent", len(sent), {"+".join(k) or "nobody": v for k, v in count.items()}); print("wait median %.2f s, longest %.2f s" % (late[len(late) // 2], late[-1])); print("conflicts", conflicts); print("girni got updates at second", sorted(set(girni))); print("mercy let go from, to", [round(g) for g in gave]); print("nobody had, sent at second", sorted({round(t - begin) for i, t in sent.items() if not got[i]}))
logging.disable(logging.CRITICAL); asyncio.run(main())
