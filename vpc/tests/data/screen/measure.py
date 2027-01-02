"""From a key press in a real browser to the changed picture in it, on a private desktop. Not a test: it prints
figures.

    vpc/.venv/bin/python vpc/tests/data/screen/measure.py [wayland|x11] [direct] [late=0.18] [codec=vp8] [maxw=1280]
        [kbit=1500] [line=800] [moving] [turns=40]

`late`: seconds that everything takes in each direction, as through the server. `line`: kbit/s that the way to the
browser carries. `moving`: the pointer moves all the time. Needs Chrome (installed, or the one that Playwright has
fetched; it runs without a window) and about 1 GB for half a minute."""
import asyncio
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parents[3])]
from test_screen_rtc import PARTS  # noqa: E402
from test_screen_world import CHILD, H264, PYTHON, XVFB, Desktop, until  # noqa: E402


def browser() -> str:
    fetched = sorted(Path.home().glob(".cache/ms-playwright/chromium-*/chrome-linux*/chrome"),
                     key=lambda path: path.stat().st_mtime)
    found = shutil.which("google-chrome") or shutil.which("chromium") or (str(fetched[-1]) if fetched else None)
    if not found:
        sys.exit("measure.py: no Chrome here")
    return found

given = dict(one.split("=") for one in sys.argv[1:] if "=" in one)
x11, direct = "x11" in sys.argv, "direct" in sys.argv
late, line = float(given.get("late", 0)), float(given.get("line", 0))


async def bridge(request, desk, window, result):
    """What the agent does, with a line of the wanted length and width in between."""
    ws = web.WebSocketResponse(max_msg_size=0)
    await ws.prepare(request)
    child = await asyncio.create_subprocess_exec(PYTHON, "-I", "-B", str(CHILD), env=desk.env, stdin=-1, stdout=-1,
                                                 limit=1 << 22)
    child.stdin.write(json.dumps({
        "backend": "x11" if x11 else "mutter", "monitor": "screen" if x11 else "Meta-0", "audio": False,
        "codecs": [given["codec"]] if "codec" in given else H264, "maxw": int(given.get("maxw", 1920)), "fps": 30,
        "kbit": int(given.get("kbit", 4000)), "view_only": False, "notice": False, "hold": False,
        "rtc": True}).encode() + b"\n")
    down: asyncio.Queue = asyncio.Queue()

    async def from_child():
        while True:
            size, kind = struct.unpack(">IB", await child.stdout.readexactly(5))
            await down.put((time.monotonic(), kind, await child.stdout.readexactly(size)))

    async def to_app():
        free = 0.0
        while True:
            when, kind, data = await down.get()
            free = max(free, when) + (len(data) / 125 / line if line else 0)
            await asyncio.sleep(max(0, free + late - time.monotonic()))
            if kind in (0, 1):
                await (ws.send_str(data.decode()) if kind == 0 else ws.send_bytes(data))
    works = [asyncio.ensure_future(one) for one in (from_child(), to_app())]
    try:
        async for message in ws:
            if message.data.startswith('{"t":"result"'):
                result.set_result(json.loads(message.data))
                break
            asyncio.get_running_loop().call_later(late, child.stdin.write, message.data.encode() + b"\n")
    finally:
        for one in works:
            one.cancel()
        child.stdin.close()
        await asyncio.wait_for(child.wait(), 5)
    return ws


async def measure(desk, window) -> dict:
    result, app = asyncio.get_running_loop().create_future(), web.Application()

    async def page(_):
        return web.FileResponse(HERE / "measure.html")
    app.add_routes([web.get("/", page), web.get("/ws", lambda request: bridge(request, desk, window, result))])
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port, profile = runner.addresses[0][1], tempfile.mkdtemp(prefix="vpcchrome")
    chrome = subprocess.Popen([browser(), "--headless=new", f"--user-data-dir={profile}", "--no-first-run",
                               "--disable-extensions", "--disable-gpu", "--disable-background-networking",
                               f"http://127.0.0.1:{port}/?turns={given.get('turns', 40)}{'&rtc=1' if direct else ''}"
                               f"{'&moving=1' if 'moving' in sys.argv else ''}"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        return await asyncio.wait_for(result, 90)
    finally:
        os.killpg(chrome.pid, 15)
        chrome.wait()
        await runner.cleanup()
        shutil.rmtree(profile, ignore_errors=True)


def main():
    how = {"x11": XVFB, "screen": "1920x1080"} if x11 else {"monitors": ["1920x1080"]}
    with tempfile.TemporaryDirectory() as cache, Desktop(env=PARTS | {"GST_REGISTRY": f"{cache}/gst"}, **how) as desk:
        window = desk.window()
        until(lambda: window.lines(ev="ready"))
        # as the agent does when it starts: GStreamer looks through all its parts once, which is no part of a viewer's wait
        subprocess.run([PYTHON, "-I", "-B", str(CHILD), "--rtc"], env=desk.env, capture_output=True, timeout=60)
        found = asyncio.run(measure(desk, window))
        print(json.dumps({"how": sys.argv[1:]} | {name: round(value, 1) if isinstance(value, float) else value
                                                 for name, value in found.items() if name != "t"}))
        errors = Path(desk.folder, "child.err")
        if errors.exists():
            print(errors.read_text()[-2000:])


if __name__ == "__main__":
    main()
