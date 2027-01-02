"""What the rows of the page share (test-machines.md 3): the page of the machine's app in the installed Chrome on this PC
(web/scripts/chrome.mjs), through the real front and door, at the phone's size with a finger and at the computer's with a
mouse. A row works the page with a piece of JavaScript that one driver runs, takes pictures into
out/<column>/pictures.json (contracts 30.6) and is proven by what the machine says after."""
import asyncio
import fcntl
import json
import re
import shlex
from pathlib import Path

from vpc.tests.data.transfer.onmachine import fresh
from vpc.tests.machines.case import Case, keep, sh, until
from vpc.tests.machines.cases.overview import act
from vpc.tests.machines.machine import USER

TMUX = "tmux -L vpc-term"
WEB = Path(__file__).resolve().parents[3] / "web"
ONE_BROWSER = Path(__file__).resolve().parents[1] / "out" / ".browser.lock"
SIZES = ("phone", "computer")
CASES: dict = {}                                    # every module of cases/ is read for rows; this one has none

# The driver. A row's body has these names: page, context, job, finger, ask (something of the machine, done by Python),
# button, press, shot, go, open, connect, unlock, text, sent (what the page sent over its sockets), bytes and sha256.
DRIVER = r"""
import { createHash, randomBytes } from 'node:crypto';
import { createRequire } from 'node:module';
import { createInterface } from 'node:readline';
import { connect as connect_tls } from 'node:tls';
const job = JSON.parse(process.argv[1]);
const { chromium } = createRequire(`${job.web}/package.json`)('playwright');
const { chrome } = await import(`${job.web}/scripts/chrome.mjs`);
const { misfits } = await import(`${job.web}/scripts/misfits.mjs`);
const finger = job.size === 'phone';
const [width, height] = finger ? [390, 844] : [1440, 900];
// the page takes a phone for one by its name, as e2e/world.ts gives it
const userAgent = 'Mozilla/5.0 (Linux; Android 16; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Mobile Safari/537.36';
const hosts = [job.host, ...(job.args.hosts ?? [])];
// The stand-in's certificates are trusted by their keys, as e2e/world.ts does: with every error waved through Chrome would
// hold the page for unsafe, and install no app and no service worker.
const keyOf = (host) => new Promise((done, fail) => {
  const line = connect_tls({ host: '127.0.0.1', port: job.port, servername: host, rejectUnauthorized: false }, () => {
    done(createHash('sha256').update(line.getPeerX509Certificate().publicKey.export({ type: 'spki', format: 'der' })).digest('base64'));
    line.end();
  }).on('error', fail);
});
const context = await chromium.launchPersistentContext(job.profile, {
  ...chrome, headless: true, viewport: { width, height }, hasTouch: finger, isMobile: finger, ignoreHTTPSErrors: true, ...(finger ? { userAgent } : {}),
  args: [`--host-resolver-rules=${hosts.map((host) => `MAP ${host} 127.0.0.1:${job.port}`).join(', ')}`,
    `--ignore-certificate-errors-spki-list=${(await Promise.all(hosts.map(keyOf))).join(',')}`],
});
const page = context.pages()[0] ?? (await context.newPage());
const said = [], sent = [], pictures = [], fit = [];
// not ERR_NETWORK_CHANGED: Chrome says it when another test machine of this PC brings a network card up
page.on('console', (message) => message.type() === 'error' && !message.text().includes('ERR_NETWORK_CHANGED') && said.push(`${message.text()} ${message.location().url}`.trim()));
page.on('pageerror', (error) => said.push(String(error.stack ?? error)));
page.on('websocket', (socket) => socket.on('framesent', ({ payload }) => sent.push({
  to: new URL(socket.url()).pathname, text: typeof payload === 'string' ? payload : payload.toString('latin1'), bytes: typeof payload !== 'string',
})));
const answers = [];
const input = createInterface({ input: process.stdin }).on('line', (line) => answers.shift()(JSON.parse(line)));
const bytes = (count) => randomBytes(count);
const sha256 = (data) => createHash('sha256').update(data).digest('hex');
const ask = (name, ...args) => new Promise((done, fail) => {
  answers.push(({ value, error }) => (error ? fail(new Error(error)) : done(value)));
  process.stdout.write(`@@${JSON.stringify({ ask: name, args })}\n`);
});
const button = (name) => page.getByRole('button', { name, exact: true });
const press = (target) => (finger ? target.tap() : target.click());
const text = async () => (await page.locator('body').innerText({ timeout: 5000 }).catch(() => '')).replace(/\s+/g, ' ').trim().slice(0, 300);
const shot = async (what) => {
  await page.waitForTimeout(400);
  const file = `${job.row}/${job.size}-${pictures.length + 1}.png`;
  await page.screenshot({ path: `${job.out}/${file}` });
  pictures.push({ file, place: `${job.row}, ${job.size} ${width}x${height}`, text: await text(), what });
  fit.push(...(await page.evaluate(misfits, false)).map((one) => `${what}: ${one}`));
};
const go = (path) => page.evaluate((to) => {
  const state = { path: to, depth: 1 };
  history.pushState(state, '');
  dispatchEvent(new PopStateEvent('popstate', { state }));
}, path);
const connect = async () => {
  await page.goto(`https://${job.host}/`);
  const code = page.getByRole('textbox', { name: 'Pairing code' });
  // over a slow line the page takes long: until it asks for the code, or shows what a browser that it knows sees
  await code.or(button('Lock everything')).or(page.getByRole('dialog')).first().waitFor({ timeout: 40000 });
  await page.waitForTimeout(1500);
  if (await code.isVisible()) {
    await code.fill(await ask('code'));
    await press(button('Connect'));
    await code.waitFor({ state: 'hidden', timeout: 20000 });
  }
};
const unlock = async () => {
  await page.waitForTimeout(1000);
  const locked = button(`Unlock ${job.pc}`).first();
  if (!(await page.getByRole('dialog').first().isVisible()) && (await locked.isVisible())) await press(locked);
  if (await page.getByRole('dialog').first().isVisible()) {
    await page.keyboard.type(job.pin, { delay: 60 });
    await page.keyboard.press('Enter');
    const later = button('Not now');                // the offer of a passkey lies over the page being unlocked
    await later.waitFor({ timeout: 8000 }).then(() => press(later), () => {});
    await page.getByRole('dialog').first().waitFor({ state: 'hidden', timeout: 10000 });
  }
};
const open = async (path) => {
  await connect(); await go(path); await unlock(); await page.waitForTimeout(500);
  // on a busy PC the page is not yet listening when the path is pushed, and it stays on the first screen
  const there = await page.evaluate((count) => (history.state?.path ?? []).slice(0, count).join('/'), path.length);
  if (there !== path.join('/')) { await go(path); await page.waitForTimeout(500); }
};
const kit = { page, context, job, finger, ask, button, press, shot, go, open, connect, unlock, text, sent, bytes, sha256, fit, said };
try {
  const Run = Object.getPrototypeOf(async () => {}).constructor;
  const out = await new Run(...Object.keys(kit), job.body)(...Object.values(kit));
  console.log(`@@${JSON.stringify({ done: { out: out ?? null, said, fit }, pictures })}`);
} catch (error) {
  await shot('where it failed').catch(() => {});
  const alerts = await page.locator('[role=alert]').allInnerTexts().catch(() => []);
  const why = `${error.message.split('\n').slice(0, 5).join(' ')}; the page says: ${alerts.join(' ') || (await text())}; console: ${said.slice(0, 3)}`;
  console.log(`@@${JSON.stringify({ failed: why, pictures })}`);
} finally {
  await context.close();
  input.close();
  process.stdin.destroy();
}
"""


async def clear(world) -> None:
    """Unlocked, and no terminal of a row before."""
    await fresh(world)
    await world.m.run(f"for s in $({TMUX} ls -F '#{{session_name}}'); do {TMUX} kill-session -t =$s; done", user=USER)


async def seen(world, ident: str) -> str:
    return await sh(world.m, f"{TMUX} capture-pane -p -S - -J -t ={ident}:", USER)


async def terminals(world, *titles) -> tuple[dict, dict]:
    """Fresh terminals of these names; what a body finds and may ask about them."""
    await clear(world)
    ids = {title: (await act(world, "term.new", {"title": title, "cols": 80, "rows": 24}))["id"] for title in titles}

    async def said(title: str, pattern: str) -> str:
        shown = ""

        async def look():
            nonlocal shown
            shown = await seen(world, ids[title])
            return shown if re.search(pattern, shown) else None
        try:
            return await until(f"{pattern!r} in the terminal {title}", look, 30, 0.5)
        except AssertionError as error:
            raise AssertionError(f"{error}; it shows {shown[-300:]!r}") from None

    async def say(title: str, command: str) -> None:
        await sh(world.m, f"{TMUX} send-keys -t ={ids[title]}: {shlex.quote(command)} Enter", USER)

    async def size(title: str) -> list[int]:
        found = await sh(world.m, f"{TMUX} display -p -t ={ids[title]}: '#{{pane_width}} #{{pane_height}}'", USER)
        return [int(word) for word in found.split()]

    async def count(wanted: int) -> None:
        async def look():
            return len((await sh(world.m, f"{TMUX} ls", USER)).split("\n")) - 1 == wanted
        await until(f"{wanted} terminals", look, 30, 0.5)

    async def wider(title: str, before: int) -> None:
        async def look():
            return (await size(title))[0] > before
        await until(f"the terminal {title} is wider than {before} columns", look, 20, 0.5)

    return {"ids": ids}, {"said": said, "say": say, "size": size, "count": count, "wider": wider}


def listed(folder: Path, row: str, size: str, pictures: list[dict]) -> None:
    """The pictures of a row and size take the place of those of the run before."""
    path = folder / "pictures.json"
    with open(folder / ".pictures.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            old = json.loads(path.read_text())
        except (FileNotFoundError, ValueError):
            old = []
        path.write_text(json.dumps([one for one in old if not one["file"].startswith(f"{row}/{size}-")] + pictures, indent=1))


async def _talk(node, asks: dict) -> dict:
    while line := await node.stdout.readline():
        if not line.startswith(b"@@"):
            continue
        said = json.loads(line[2:])
        if "ask" not in said:
            return said
        try:
            reply = {"value": await asks[said["ask"]](*said["args"])}
        except Exception as error:
            reply = {"error": f"{said['ask']}: {error!r}"[:800]}
        node.stdin.write(json.dumps(reply).encode() + b"\n")
        await node.stdin.drain()
    raise AssertionError(f"the browser ended without a word: {(await node.stderr.read()).decode(errors='replace')[-1500:]}")


async def browse(world, size: str, body: str, args: dict, asks: dict, seconds: float = 240) -> dict:
    """One run of the driver at one size. A new pair code ends the one before, so one is asked for only when the page shows its field."""
    from vpc.tests.machines.bench import pair_code
    job = {"web": str(WEB), "host": world.s.who["host"], "port": world.s.front.port, "pc": world.s.who["pc"], "size": size,
           "pin": world.s.who["pin"], "profile": str(world.s.out / "chrome-page" / args.get("profile", "") / size),
           "out": str(world.out.parent), "row": world.out.name, "body": body, "args": args}
    asks = {"code": lambda: pair_code(world.m)} | asks
    ONE_BROWSER.parent.mkdir(parents=True, exist_ok=True)
    with open(ONE_BROWSER, "w") as lock:
        await asyncio.to_thread(fcntl.flock, lock, fcntl.LOCK_EX)
        node = await asyncio.create_subprocess_exec(
            "node", "--input-type=module", "--eval", DRIVER, "--", json.dumps(job), cwd=WEB, limit=1 << 22,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            found = await asyncio.wait_for(_talk(node, asks), seconds)
            await node.wait()
        finally:
            if node.returncode is None:
                node.kill()
                await node.wait()
    listed(world.out.parent, world.out.name, size, found["pictures"])
    if "failed" in found:
        raise AssertionError(f"{size}: {found['failed']}")
    return found["done"]


def row(body: str, before=None, after=None, sizes: tuple = SIZES, undo=None, breaks: bool = False,
        needs: str = "tree", seconds: float = 240) -> Case:
    """`before(world, size)` -> (what the body finds in job.args, what it may ask of the machine);
    `after(world, size, args, got)` asks the machine what has happened and asserts it."""
    async def do(world):
        found = {}
        for size in sizes:
            args, asks = await before(world, size) if before else ({}, {})
            found[size] = await browse(world, size, body, args, asks, seconds)
            if after:
                await after(world, size, args, found[size])
        return found

    async def proof(world, found):
        keep(world, "page.json", found)
        for size, got in found.items():
            assert not got["said"], f"{size}: the console says {got['said'][0][:200]}"
            assert not got["fit"], f"{size}: the fit check finds {got['fit'][0][:200]}"
    return Case(do, proof, undo=undo, breaks=breaks, needs=needs)
