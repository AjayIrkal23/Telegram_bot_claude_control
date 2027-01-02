// One browser of the end-to-end test of talking (vpc/tests/e2e/talk_world.py): a line of JSON in, a line of JSON out.
// Its sound server is the one of its environment, and it reaches no host but this machine. It ends with its input.
import { chromium } from '@playwright/test';
import { createInterface } from 'node:readline';
import { chrome } from './chrome.mjs';

const { port, hosts, mic, direct } = JSON.parse(process.argv[2]);
const server = await chromium.launchServer({
  ...chrome, headless: true, ignoreDefaultArgs: ['--mute-audio'],
  args: [
    ...(mic ? ['--use-fake-ui-for-media-stream'] : []),
    `--host-resolver-rules=${hosts.map((host) => `MAP ${host} 127.0.0.1:${port}`).join(', ')}, MAP * ~NOTFOUND, EXCLUDE 127.0.0.1`,
    '--ignore-certificate-errors',
  ],
});
const browser = await chromium.connect(server.wsEndpoint());
const context = await browser.newContext({
  ignoreHTTPSErrors: true, serviceWorkers: 'block', viewport: { width: 412, height: 915 }, permissions: mic ? ['microphone'] : [],
});
if (!direct) await context.addInitScript(() => { window.RTCPeerConnection = undefined; });

// The line of the conversation: what gets through it, and how fast.
const line = { binary: true, rate: null, counted: { up: 0, down: 0 }, free: { up: 0, down: 0 }, present: null };
await context.routeWebSocket(/\/ws\/talk/, (ws) => {
  const far = ws.connectToServer();
  const own = line.present = { held: false };
  const pass = (way, message, send) => {
    const text = typeof message === 'string';
    if (own.held || (!line.binary && !text)) return;
    const size = Buffer.byteLength(message);
    line.counted[way] += size;
    const go = () => { try { send(message); } catch { /* the socket is gone */ } };
    if (!line.rate) { go(); return; }
    // A slow line delays and keeps the order: each message leaves when the one before it has gone through.
    const at = line.free[way] = Math.max(Date.now(), line.free[way]) + (size / line.rate[way]) * 1000;
    setTimeout(go, at - Date.now());
  };
  const close = (end, code, reason) => { try { void end.close(code === 1005 || code === 1006 ? {} : { code, reason }); } catch { /* gone */ } };
  ws.onMessage((message) => pass('up', message, (one) => far.send(one)));
  far.onMessage((message) => pass('down', message, (one) => ws.send(one)));
  ws.onClose((code, reason) => close(far, code, reason));
  far.onClose((code, reason) => { if (!own.held) close(ws, code, reason); });
});

const page = await context.newPage();
const logs = [];
page.on('console', (message) => logs.push(`${message.type()}: ${message.text()}`.slice(0, 300)));
page.on('pageerror', (error) => logs.push(`pageerror: ${error.message}`.slice(0, 300)));

const commands = {
  goto: ({ url }) => page.goto(url).then(() => null),
  // `last`: of two buttons of one name, the one in the sheet above the page. `begins`: a row, whose name goes on.
  click: ({ name, timeout = 8000, last = false, begins = false }) => page
    .getByRole('button', { name: begins ? new RegExp(`^${name}`) : name, exact: true })[last ? 'last' : 'first']().click({ timeout }),
  fill: ({ label, value }) => page.getByLabel(label).fill(value),
  type: async ({ text }) => { await page.keyboard.type(text); await page.keyboard.press('Enter'); },
  wait: ({ text, timeout }) => page.getByText(text).first().waitFor({ timeout }),
  text: () => page.locator('body').innerText(),
  eval: ({ js }) => page.evaluate(js),
  disabled: ({ name }) => page.getByRole('button', { name, exact: true }).first().isDisabled(),
  logs: () => logs.splice(0).slice(-40),
  // `binary`: whether voice gets through the socket; `rate`: bytes a second per way; `hold`: the present socket carries nothing more.
  line: ({ binary, rate, hold }) => {
    if (binary !== undefined) line.binary = binary;
    if (rate !== undefined) line.rate = rate;
    if (hold && line.present) line.present.held = true;
  },
  counts: () => { const found = line.counted; line.counted = { up: 0, down: 0 }; return found; },
  kill: () => { server.process().kill('SIGKILL'); },
};

const end = async () => { await server.close().catch(() => {}); process.exit(0); };
process.on('SIGTERM', end);
const input = createInterface({ input: process.stdin });
input.on('close', end);
console.log(JSON.stringify({ ready: server.process().pid }));
for await (const text of input) {
  const { do: what, ...more } = JSON.parse(text);
  let answer;
  try { answer = { value: await commands[what](more) ?? null }; } catch (error) { answer = { error: String(error.message ?? error).slice(0, 900) }; }
  console.log(JSON.stringify(answer));
}
