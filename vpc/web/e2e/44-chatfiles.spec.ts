// Scenario 20 (tests.md 2): files from the chat land in "From Telegram" of the PC and overwrite nothing, one that is too
// large is not even asked for; without his yes in the app the chat sees no folder; with it a marked file arrives in the
// chat; after Lock everything the next tap is refused. The stack has no listening bot, so what the bot asks its program
// for is asked here; that three files make one question is held by the bot's own tests (test_send_ui.py).
import { randomBytes } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { botApi, botAsks, CHAT, withBot, type BotApi } from './work/botapi.ts';
import { confirm, expect, go, into, sha256, test, type World } from './work/pc.ts';

test.use({ pcs: ['mercy', 'girni'] });

type Shown = { until: number | null; rows?: { id: string; name: string; type: string }[]; sent?: number };
const tap = (world: World, args: object) => world.chat<Shown>('mercy', 'chat_files', args);
let api: BotApi;

test.beforeEach(async () => { api = await botApi(); });
test.afterEach(async () => { await api.close(); });

test('files from the chat are kept beside what is there, and none that is too large is asked for', async ({ world, home }) => {
  const from = join(home, 'Downloads', 'From Telegram');
  mkdirSync(from, { recursive: true });
  writeFileSync(join(from, 'note.txt'), 'what was there');
  const { ok: targets } = await botAsks<{ key: string; label: string }[]>(api, 'girni', 'targets', {});
  expect(targets![0].label).toBe('From Telegram');
  const sent = [['one', 'note.txt', 'new note'], ['two', 'photo.jpg', 'x'.repeat(5000)], ['three', 'sheet.csv', 'a,b\n1,2\n']];
  for (const [id, name, text] of sent) {
    api.files.set(id, Buffer.from(text));
    const got = await botAsks<{ name: string }>(api, 'girni', 'receive', { file: { file_id: id, name, size: text.length, message: 1 }, target: targets![0].key });
    expect(got.ok?.name).toBe(name === 'note.txt' ? 'note (2).txt' : name);
  }
  expect(readFileSync(join(from, 'note.txt'), 'utf8')).toBe('what was there');
  expect(readFileSync(join(from, 'note (2).txt'), 'utf8')).toBe('new note');
  expect(readFileSync(join(from, 'sheet.csv'), 'utf8')).toBe('a,b\n1,2\n');

  const before = api.asked.length;
  const large = await botAsks(api, 'girni', 'receive', { file: { file_id: 'big', name: 'big.bin', size: 21 << 20, message: 2 }, target: targets![0].key });
  expect(large.error).toContain('larger than 20 MB');
  expect(api.asked.length).toBe(before);
});

test('the chat sees nothing before his yes, takes a file after it, and nothing after Lock everything', async ({ world, home }) => {
  const data = randomBytes(30_000);
  writeFileSync(join(home, 'send me.bin'), data);
  await withBot(world, api);
  expect(await tap(world, { do: 'open' })).toEqual({ until: null });

  const page = await into(world);
  await go(page, 'mercy', 'files', 'chat-files');
  await expect(page.getByRole('status').first()).toContainText('The chat takes no files of mercy.');
  await page.getByRole('button', { name: 'Allow it for 15 minutes', exact: true }).click();
  await confirm(world, page, async () => (await tap(world, { do: 'open' })).until !== null);
  await expect(page.getByRole('status').first()).toContainText('The chat may take files of mercy until');

  const places = await tap(world, { do: 'open' });
  const inHome = await tap(world, { do: 'open', id: places.rows!.find(({ name }) => name === 'Home')!.id });
  const file = inHome.rows!.find(({ name }) => name === 'send me.bin')!;
  await tap(world, { do: 'mark', id: file.id });
  expect((await tap(world, { do: 'send', chat: CHAT })).sent).toBe(1);
  expect(api.posted).toHaveLength(1);
  const start = api.posted[0].indexOf(data.subarray(0, 64));
  expect(start).toBeGreaterThan(0);
  expect(sha256(api.posted[0].subarray(start, start + data.length))).toBe(sha256(data));

  await tap(world, { do: 'mark', id: file.id });
  await page.getByRole('button', { name: 'Lock everything', exact: true }).first().click();
  await page.getByRole('dialog').getByRole('button', { name: /^Lock/ }).first().click();
  await expect.poll(async () => (await tap(world, { do: 'open' })).until).toBeNull();
  expect(await tap(world, { do: 'send', chat: CHAT })).toEqual({ until: null });
  expect(api.posted).toHaveLength(1);
});
