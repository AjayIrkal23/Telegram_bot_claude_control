// A Bot API of the files scenario's own (the stack's fake Telegram takes no upload and hands out no file), and the settings
// that make a PC of the stack have a bot, as a set-up PC has.
import { execFile } from 'node:child_process';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { createServer, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import { join } from 'node:path';
import { folderOf, type World } from './pc.ts';

const REPO = join(import.meta.dirname, '../../../..');
const OWNER = 4711;                                   // the user of the stack (vpc/tests/e2e/fake_telegram.py)
const TOKEN = '99:e2e-token';

export type BotApi = { url: string; asked: string[]; posted: Buffer[]; files: Map<string, Buffer>; close: () => Promise<unknown> };

export async function botApi(): Promise<BotApi> {
  const asked: string[] = [];
  const posted: Buffer[] = [];
  const files = new Map<string, Buffer>();
  const server: Server = createServer((request, answer) => {
    const pieces: Buffer[] = [];
    request.on('data', (piece: Buffer) => pieces.push(piece));
    request.on('end', () => {
      const body = Buffer.concat(pieces);
      const [path, method] = [request.url!, request.url!.split('/').at(-1)!];
      asked.push(method);
      if (path.startsWith('/file/')) { answer.end(files.get(method)); return; }
      let result: unknown = { message_id: 1 };
      if (method === 'getFile') {
        const id = (JSON.parse(body.toString()) as { file_id: string }).file_id;
        result = { file_path: `documents/${id}`, file_size: files.get(id)?.length };
      } else if (method === 'sendDocument' || method === 'sendMediaGroup') posted.push(body);
      answer.end(JSON.stringify({ ok: true, result }));
    });
  });
  await new Promise<void>((done) => server.listen(0, '127.0.0.1', done));
  const url = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
  return { url, asked, posted, files, close: () => new Promise((done) => server.close(done)) };
}

/** Gives a PC the bot of this API and starts its programs anew. */
export async function withBot(world: World, api: BotApi, pc = 'mercy') {
  const dir = folderOf(world, pc);
  await world.off(pc);
  writeFileSync(join(dir, 'bot.env'), `TELEGRAM_BOT_TOKEN=${TOKEN}\nALLOWED_USER_IDS=${OWNER}\n`);
  const file = join(dir, 'agent.json');
  writeFileSync(file, JSON.stringify({ ...JSON.parse(readFileSync(file, 'utf8')), bot: { env: join(dir, 'bot.env') }, bot_api: api.url }));
  // What the PC can do is recorded for the stack; the agent says what is recorded, not what agent.json says.
  const caps = join(world.about.pcs[pc].fixtures, 'caps.json');
  if (existsSync(caps)) world.fixture(pc, 'caps.json', { ...JSON.parse(readFileSync(caps, 'utf8')), chat: true });
  await world.on(pc);
}

/** What the bot of `pc` asks its own program for, as it does when a file comes to it (agent.py). */
export function botAsks<T>(api: BotApi, pc: string, op: string, args: object): Promise<{ ok?: T; error?: string }> {
  const env = { ...process.env, TELEGRAM_API: api.url, TELEGRAM_BOT_TOKEN: TOKEN, PC_NAME: pc };
  return new Promise((done, fail) => {
    const child = execFile(join(REPO, 'vpc/.venv/bin/python'), [join(REPO, 'agent.py')], { env, cwd: REPO }, (error, out) => {
      const last = out.trim().split('\n').at(-1);
      if (last) done(JSON.parse(last)); else fail(error);
    });
    child.stdin!.end(JSON.stringify({ op, args }));
  });
}

export const CHAT = OWNER;
