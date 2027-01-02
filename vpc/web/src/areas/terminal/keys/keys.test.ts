import { describe, expect, it } from 'vitest';
import type { Pc } from '../../../core/index.ts';
import { systemOf } from '../../../core/system.ts';
import { asksSecret, EVERYWHERE, forgetTyped, lastTyped, placeFor, projectOf, readCommands, remember, withCommand } from '../commands/commands.ts';
import { added, bytesOf, keyOf, MORE, moved, ownText, readPages, USUAL } from './keys.ts';

const none = { ctrl: false, alt: false };

describe('the key row', () => {
  it('is moved, put on the other page, taken away and added to', () => {
    let pages = moved(USUAL, 'Tab', 'left');
    expect(pages.first.slice(0, 2)).toEqual(['Tab', 'Esc']);
    expect(moved(pages, 'Tab', 'left')).toBe(pages);
    pages = moved(pages, 'Tab', 'page');
    expect([pages.first.includes('Tab'), pages.second[0]]).toEqual([false, 'Tab']);
    pages = moved(pages, 'Tab', 'away');
    expect([...pages.first, ...pages.second]).not.toContain('Tab');
    pages = added(pages, 'F5') as typeof pages;
    expect(pages.first.at(-1)).toBe('F5');
    expect(added(pages, 'F5')).toMatch(/already/);
    const own = ownText('git status\\') as { id: string };
    pages = added(pages, own.id) as typeof pages;
    expect(bytesOf(keyOf(pages.first.at(-1)!)!, none, false)).toBe('git status\\');
    expect(readPages(JSON.parse(JSON.stringify(pages)))).toEqual(pages);
    expect(ownText('')).toMatch(/Write/);
    expect(ownText('x'.repeat(81))).toMatch(/80/);
  });

  it('comes back in its first order from anything that it cannot read', () => {
    for (const kept of [undefined, null, 5, 'x', {}, { first: [], second: [] }, { first: 'Esc', second: [] }, { first: ['nobody'], second: [7] }]) expect(readPages(kept)).toEqual(USUAL);
    expect(readPages({ first: ['Esc', 'Esc', 'gone', 'Tab'], second: ['Tab', '|'] })).toEqual({ first: ['Esc', 'Tab'], second: ['|'] });
  });

  it('sends the bytes of each key', () => {
    expect([...USUAL.first, ...USUAL.second, ...MORE.map(({ id }) => id)].every((id) => { const one = keyOf(id)!; return one.does || bytesOf(one, none, false); })).toBe(true);
    expect(MORE.slice(0, 5).map((one) => bytesOf(one, none, false).charCodeAt(0))).toEqual([3, 4, 26, 12, 18]);
    expect(bytesOf(keyOf('Up')!, none, true)).toBe('\x1bOA');
    expect(bytesOf(keyOf('/')!, { ctrl: false, alt: true }, false)).toBe('\x1b/');
  });
});

describe('saved commands', () => {
  it('belong to the project, however deep he is in it', async () => {
    const folders = { home: '/home/x', recent: [], projects: [{ name: 'a', path: '/home/x/C/a' }, { name: 'ab', path: '/home/x/C/ab' }] };
    const { path } = systemOf({ system: 'linux' } as Pc);
    expect(projectOf('/home/x/C/ab/src/deep', folders, path)).toBe('/home/x/C/ab');
    expect(projectOf('/var/log', folders, path)).toBe('/var/log');
    const place = await placeFor('/home/x/C/ab');
    expect(place).toMatch(/^term\.cmd\.[0-9a-f]{10}$/);
    expect(place).not.toBe(await placeFor('/home/x/C/a'));
    expect(EVERYWHERE).toBe('term.cmd.all');
  });

  it('are added and changed, and refused when they are too many or too long', () => {
    const list = withCommand([], { name: '', text: ' npm test \n' }) as { name: string; text: string }[];
    expect(list).toEqual([{ name: 'npm test', text: 'npm test' }]);
    expect(withCommand(list, { name: 'Tests', text: 'npm t' }, list[0])).toEqual([{ name: 'Tests', text: 'npm t' }]);
    expect(withCommand(list, { name: 'x', text: '  ' })).toMatch(/Write/);
    expect(withCommand(list, { name: 'x', text: 'x'.repeat(4000) })).toMatch(/too long/);
    expect(withCommand(Array.from({ length: 40 }, () => list[0]), { name: 'x', text: 'y' })).toMatch(/40/);
    expect(readCommands([{ name: 'a', text: 'b' }, { name: 5 }, null, 'x', { name: 'a', text: '' }])).toEqual([{ name: 'a', text: 'b' }]);
    expect(readCommands('nonsense')).toEqual([]);
  });

  it('know a question for something secret, also one that breaks over the rows of a phone or holds an address', () => {
    for (const screen of [
      '[sudo] password for mercy: ', "Password for 'https://x@github.com': ", 'Enter passphrase for key \'/home/mercy/.ssh/i\nd_ed25519\': ', 'Verification code:\n\n', 'Enter PIN:',
    ]) expect([screen, asksSecret(screen)]).toEqual([screen, true]);
    for (const screen of ['', 'mercy$ ', 'passwd: password updated successfully\nmercy$ ', 'Password:\nwrong\nmercy@mercy:~\nmercy$ ', 'Shopping list: ']) {
      expect([screen, asksSecret(screen)]).toEqual([screen, false]);
    }
  });

  it('the last typed ones are twenty, each once', () => {
    forgetTyped();
    for (let i = 0; i < 25; i += 1) remember('mercy', `echo ${i}`);
    remember('mercy', 'echo 24');
    remember('mercy', '   ');
    expect(lastTyped('mercy')).toHaveLength(20);
    expect(lastTyped('mercy')[0]).toBe('echo 24');
    expect(lastTyped('girni')).toEqual([]);
  });
});
