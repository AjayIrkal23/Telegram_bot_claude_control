"""The rows of what only the page does (test-machines.md 3) on the line and the live screen: the slow and the cut line first,
then the two edges he drags. Search, Home, the other PC, installing, a new version and no answer: page_shell.py."""
from vpc.tests.data.transfer.onmachine import fresh
from vpc.tests.machines.case import keep, sh, until
from vpc.tests.machines.cases.browser import TMUX, row, terminals
from vpc.tests.machines.machine import USER

NET = "$(ip -4 -o addr show scope global | awk '{print $2; exit}')"      # the machine has no default route
# loss and delay inside the machine (test-machines.md 3)
SLOW, FAST = f"tc qdisc add dev {NET} root netem delay 200ms loss 5%", f"tc qdisc del dev {NET} root 2>/dev/null; true"
# where the mouse of the desktop stands: what the machine got from the page
POINTER = r"""
export $(systemctl --user show-environment | grep -E '^(DISPLAY|XAUTHORITY)=')
python3 -c 'from ctypes import *; x = CDLL("libX11.so.6"); x.XOpenDisplay.restype = c_void_p; d = c_void_p(x.XOpenDisplay(None))
x.XDefaultRootWindow.restype = c_ulong; root = c_ulong(x.XDefaultRootWindow(d)); w = c_ulong(); n = [c_int() for _ in range(4)]; m = c_uint()
x.XQueryPointer(d, root, byref(w), byref(w), *map(byref, n), byref(m)); print(n[0].value, n[1].value)'
"""

SLOW_LINE = r"""
await connect();
await go([job.pc, 'terminal', job.args.ids.slow]); await unlock();
const began = Date.now();
await page.reload();
await page.getByRole('application', { name: `slow on ${job.pc}` }).waitFor({ timeout: 10000 });
const took = Date.now() - began;
await page.locator('.xterm-screen:visible').first().waitFor();
await shot(`the page over the slow line, open after ${took} ms`);
await page.waitForTimeout(1500);
if (finger) { await press(button('Type key by key')); await page.waitForTimeout(500); } else await page.locator('.xterm-screen:visible').first().click();
const words = 'the quick brown fox 0123456789 '.repeat(5);
await page.keyboard.type(`cat > ~/typed-${job.size}\n`, { delay: 30 });
await page.keyboard.type(`${words}\n`, { delay: 30 });
if (finger) { await press(button('Control for the next key')); await page.keyboard.type('d'); } else await page.keyboard.press('Control+d');
await ask('typed', `typed-${job.size}`, `${words}\n`);
const data = bytes(1 << 20);
await go([job.pc, 'files', 'at', job.args.folder]);
await press(page.getByRole('button', { name: /^Add files/ }).first());
await page.getByLabel('Files to send').setInputFiles({ name: `slow-${job.size}.bin`, mimeType: 'application/octet-stream', buffer: data });
await ask('whole', `slow-${job.size}.bin`, sha256(data));
await shot('the file has gone up whole');
"""

CUT_LINE = r"""
await connect();
let armed = false, waiting = null, asked = 0, cut = 0;
await page.routeWebSocket(/\/ws\/rpc$/, (socket) => {
  const server = socket.connectToServer();
  socket.onMessage((message) => {
    if (typeof message === 'string') {
      const said = JSON.parse(message);
      if (armed && said.act === 'term.new') { waiting = said.id; armed = false; }
      if (said.t === 'answer') asked += 1;
    }
    server.send(message);
  });
  server.onMessage((message) => {
    if (waiting !== null && typeof message === 'string') {
      const got = JSON.parse(message);
      if (got.t === 'res' && got.id === waiting) { waiting = null; cut += 1; server.close(); socket.close(); return; }
    }
    socket.send(message);
  });
});
await page.reload(); await go([job.pc, 'terminal']); await unlock();
armed = true;
await press(button('New terminal').first());
await press(page.getByRole('button', { name: /^Open( in .*)?$/ }));
await page.locator('.xterm-screen:visible').first().waitFor({ timeout: 30000 });
if (cut !== 1 || !asked) throw new Error(`the answer was cut ${cut} times and the page asked ${asked} times`);
await ask('count', 1);
await shot('the answer was lost: the page asked for it, the terminal is there once');
"""

EDGES = r"""
await open([job.pc, 'screen']);
await page.getByRole('img', { name: /, live$/ }).waitFor({ state: 'attached', timeout: 60000 });
await page.waitForTimeout(2500);
const mouse = job.args.edge === 'mouse';
const edge = page.getByRole('separator', { name: mouse ? 'Size of the mouse area' : 'Width of the controls' });
if (mouse !== finger) {
  if (await edge.count()) throw new Error(`there is a ${job.args.edge} edge at this size`);
  await shot('at this size there is no such area');
  return;
}
const at = async () => Number(await edge.getAttribute('aria-valuenow'));
const cdp = await context.newCDPSession(page);
const drag = async (dx, dy) => {
  const box = await edge.boundingBox();
  const x = box.x + box.width / 2, y = box.y + box.height / 2;
  if (finger) {
    const touch = (type, touchPoints) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints });
    await touch('touchStart', [{ x, y }]);
    for (let i = 1; i <= 10; i++) await touch('touchMove', [{ x: x + (dx * i) / 10, y: y + (dy * i) / 10 }]);
    await touch('touchEnd', []);
  } else {
    await page.mouse.move(x, y); await page.mouse.down(); await page.mouse.move(x + dx, y + dy, { steps: 10 }); await page.mouse.up();
  }
  await page.waitForTimeout(700);
};
const expect = (held, words) => { if (!held) throw new Error(words); };
const before = await ask('pointer');
const mark = sent.length;
const usual = await at();
await shot('the usual place');
if (mouse) {
  await drag(0, -120); const bigger = await at();
  expect(bigger > usual, `the edge did not go with the finger: ${usual} to ${bigger}`);
  await drag(0, 2000); expect(await at() === 0, 'it did not close');
  await shot('closed');
  await drag(0, -220); const open_ = await at(); expect(open_ > 0, 'it did not open again');
  const y1 = (await edge.boundingBox()).y; await drag(0, -80); const y2 = (await edge.boundingBox()).y;
  const perPercent = (y1 - y2) / ((await at()) - open_);
  await drag(0, -(50 - (await at())) * perPercent + 6);
  expect(await at() === 50, `near the half it did not snap: ${await at()}`);
  await page.setViewportSize({ width: 844, height: 390 }); await page.waitForTimeout(1500);
  const lying = await at(); await drag(-80, 0);
  expect(await at() !== lying, 'lying on its side it did not move');
  await page.setViewportSize({ width: 390, height: 844 }); await page.waitForTimeout(1500);
  expect(await at() === 50, `upright it is not where he put it: ${await at()}`);
} else {
  await drag(-100, 0); expect(await at() > usual, 'the panel did not grow');
  await drag(800, 0); expect(await at() === 240, `not the least: ${await at()}`);
}
const kept = await at();
await shot('where he put it');
expect(!sent.slice(mark).some((frame) => frame.to === '/ws/screen' && /"t":"(mv|btn|tap|wheel|key|text|paste)"/.test(frame.text)), 'the drag reached the PC as input');
expect(JSON.stringify(await ask('pointer')) === JSON.stringify(before), 'the pointer of the PC moved');
await page.reload(); await unlock();
await edge.waitFor({ timeout: 60000 }); await page.waitForTimeout(1500);
expect(await at() === kept, `after the page was loaded anew it stands at ${await at()}, not ${kept}`);
if (!mouse) { const box = await edge.boundingBox(); await page.mouse.dblclick(box.x + box.width / 2, box.y + box.height / 2); await page.waitForTimeout(500); expect(await at() === 312, `not the usual width: ${await at()}`); }
"""


async def _slow_before(world, size):
    args, asks = await terminals(world, "slow")
    folder = f"/home/tester/vpc cases/line-{size}"
    await sh(world.m, f"rm -rf '{folder}'; mkdir -p '{folder}'; rm -f ~/typed-{size}", USER)

    async def typed(name: str, words: str) -> None:
        async def look():
            return await sh(world.m, f"cat ~/{name} 2>/dev/null; true", USER) == words
        await until(f"{name} holds every key once", look, 40, 1)

    async def whole(name: str, wanted: str) -> None:
        async def look():
            return (await sh(world.m, f"sha256sum '{folder}/{name}' 2>/dev/null; true", USER)).split()[:1] == [wanted]
        await until(f"{name} arrives whole", look, 150, 2)
    await sh(world.m, SLOW)
    return args | {"folder": folder}, asks | {"typed": typed, "whole": whole}


async def _fast(world, *_):
    await sh(world.m, FAST)


async def _none(world, size):
    """No terminal before the cut: afterwards there is one."""
    return await terminals(world)


def _edge(which: str):
    async def before(world, size):
        await fresh(world)

        async def pointer():
            return (await sh(world.m, POINTER, USER)).split()
        return {"edge": which}, {"pointer": pointer}
    return before


async def _terms_kept(world, size, args, got):
    keep(world, f"{size}-terminals.txt", await sh(world.m, f"{TMUX} ls 2>/dev/null; true", USER))


async def _typed_kept(world, size, args, got):
    await _fast(world)
    keep(world, f"{size}-files.txt", await sh(world.m, f"cat ~/typed-{size}; sha256sum '{args['folder']}'/*", USER))


CASES = {
    "page.line.slow": row(SLOW_LINE, _slow_before, _typed_kept, undo=_fast, seconds=400),
    "page.line.cut": row(CUT_LINE, _none, _terms_kept),
    "page.screen.edge": row(EDGES, _edge("mouse")),
    "page.screen.panel": row(EDGES, _edge("panel")),
}
