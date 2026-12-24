import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { renderArea } from '../../core/testing.tsx';
import { CommandSheet } from './commands/CommandSheet.tsx';
import { forgetTyped, placeFor, remember } from './commands/commands.ts';
import { History } from './history/History.tsx';
import { EditKeys } from './keys/EditKeys.tsx';
import { answers, useFakes } from './testing/fakes.ts';
import type { TermState } from './types/term.ts';

beforeEach(() => { useFakes(); forgetTyped(); });
afterEach(() => vi.unstubAllGlobals());

const WAITS: TermState = { alternate_on: false, mouse: false, command: 'bash', folder: '/home/mercy', dead: false, status: null };
const LONG = Array.from({ length: 10_000 }, (_, i) => (i % 500 === 0 ? `mercy@mercy:~$ make ${i}` : `line ${i} ${i % 1000 === 7 ? 'Error: broken' : 'ok'}`)).concat('mercy@mercy:~$').join('\n');

describe('the history', () => {
  const show = (more: Partial<Parameters<typeof History>[0]> = {}, text: unknown = LONG) => {
    const onClose = vi.fn();
    const asked: number[] = [];
    const view = renderArea(<History id="t1" root={false} title="build" state={WAITS} finding={false} onClose={onClose} {...more} />, {
      act: answers({ 'term.history': (args: any) => { asked.push(args.lines); return typeof text === 'function' ? text() : { text }; }, 'term.root.history': { text: 'of root' } }),
    });
    return { ...view, onClose, asked };
  };
  const rows = () => [...document.querySelectorAll<HTMLElement>('[data-line]')];
  const count = () => document.querySelector('output')!.textContent;
  const button = (name: string) => screen.getByRole('button', { name }) as HTMLButtonElement;

  it('draws only the rows on view of 10,000, and finds a word in all of them', async () => {
    const { asked } = show();
    await screen.findByText('line 1 ok');
    expect(rows().length).toBeLessThan(200);
    expect(asked[0]).toBe(1000);                                             // quick first; the rest when he looks for something
    fireEvent.change(screen.getByLabelText('Find in build'), { target: { value: 'ERROR' } });
    await waitFor(() => expect(count()).toBe('10 of 10'));
    expect(asked.at(-1)).toBe(10_000);
    const marked = () => document.querySelector('mark[data-now]')?.closest('[data-line]')?.getAttribute('data-line');
    expect(marked()).toBe('9007');                                           // the last one is the nearest, and it is on view
    fireEvent.click(button('Previous place'));
    expect([count(), marked()]).toEqual(['9 of 10', '8007']);
    fireEvent.click(button('Next place'));
    fireEvent.click(button('Next place'));
    expect([count(), marked()]).toEqual(['1 of 10', '7']);                   // round and round
    fireEvent.click(button('Capital letters count'));
    await waitFor(() => expect(count()).toBe('Nothing'));
    expect(button('Next place').disabled).toBe(true);
  });

  it('goes from command to command while the shell waits', async () => {
    show({ finding: true });
    await waitFor(() => expect(rows().length).toBeGreaterThan(0));
    const up = button('Command before');
    await waitFor(() => expect(up.disabled).toBe(false));
    fireEvent.click(up);
    expect(rows().some((one) => one.dataset.prompt && one.textContent?.startsWith('mercy@mercy'))).toBe(true);
  });

  it('greys the jump while a program runs, and says why', async () => {
    show({ state: { ...WAITS, command: 'make' } });
    await screen.findByText('line 1 ok');
    expect(screen.getByText('No prompts to jump to')).toBeTruthy();
    expect(button('Command before').disabled).toBe(true);
  });

  it('copies all of it, asks vpc-root for one of root, and goes back with Escape', async () => {
    const writeText = vi.fn(async () => {});
    vi.stubGlobal('navigator', Object.assign(Object.create(navigator), { clipboard: { writeText } }));
    const { onClose } = show({ root: true });
    await screen.findByText('of root');
    fireEvent.click(button('Copy all'));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith('of root'));
    fireEvent.keyDown(screen.getByRole('log'), { key: 'Escape' });
    expect(onClose).toHaveBeenCalledOnce();
  });

  it('says what went wrong, and tries again', async () => {
    let broken = true;
    show({}, () => { if (broken) throw new VpcError('failed', 'The terminal does not answer.'); return { text: 'here' }; });
    expect(await screen.findByText('The terminal does not answer.')).toBeTruthy();
    broken = false;
    fireEvent.click(button('Try again'));
    expect(await screen.findByText('here')).toBeTruthy();
  });

  it('shows text as text', async () => {
    show({}, '<img src=x onerror=alert(1)>');
    expect(await screen.findByText('<img src=x onerror=alert(1)>')).toBeTruthy();
    expect(document.querySelector('img')).toBeNull();
  });
});

describe('saved commands', () => {
  const FOLDER = '/home/mercy/CODE_FILES/face_detect';
  /** `draw(line)` shows the sheet with that text in the line; `kept` is what the PC has for this project. */
  async function open(kept?: unknown, refuse?: VpcError) {
    const [set, run] = [vi.fn(), vi.fn()];
    const place = await placeFor(FOLDER);
    const { link, rerender } = renderArea(<div />, { act: answers({ 'vpc.prefs.set': () => { if (refuse) throw refuse; return true; } }) });
    link.set({ ready: { ...link.get().ready!, prefs: { [place]: kept } } });
    const draw = (line: string) => rerender(<CommandSheet folder={`${FOLDER}/src`} line={line} setLine={set} onRun={run} onClose={() => {}} />);
    return { draw, set, run, place, saved: () => link.ran.filter(({ id }) => id === 'vpc.prefs.set').map(({ args }) => [args.key, JSON.parse(args.value)]) };
  }

  it('puts one into the line with a tap, and runs it with the second', async () => {
    const { draw, set, run } = await open([{ name: 'Tests', text: 'npm test' }]);
    draw('');
    fireEvent.click(await screen.findByText('Tests'));
    expect([set.mock.calls, run.mock.calls]).toEqual([[['npm test']], []]);
    draw('npm test');
    expect(screen.getByText('Tap again to run it')).toBeTruthy();
    fireEvent.click(screen.getByText('Tests'));
    expect(run).toHaveBeenCalledWith('npm test');
  });

  it('keeps one for this project and one for everywhere, on this PC', async () => {
    const { draw, place, saved } = await open();
    remember('mercy', 'docker compose up -d');
    draw('');
    expect(await screen.findByText('No commands saved for face_detect.')).toBeTruthy();
    expect(screen.getByText('docker compose up -d')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Save one' }));
    expect(screen.getByText('Kept as plain text on mercy. No passwords here.')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Command'), { target: { value: 'npm test' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(saved()).toEqual([[place, [{ name: 'npm test', text: 'npm test' }]]]));
    fireEvent.click(await screen.findByRole('tab', { name: 'Everywhere' }));
    expect(screen.getByText('No commands saved.')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Save one' }));
    fireEvent.change(screen.getByLabelText('Command'), { target: { value: 'df -h' } });
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Room' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(saved().at(-1)).toEqual(['term.cmd.all', [{ name: 'Room', text: 'df -h' }]]));
    fireEvent.click(await screen.findByRole('button', { name: 'Delete Room' }));
    await waitFor(() => expect(saved().at(-1)).toEqual(['term.cmd.all', null]));
  });

  it('says why one is not saved, and keeps what he wrote', async () => {
    const { draw, saved } = await open(null, new VpcError('refused', 'There are too many preferences already.'));
    draw('');
    fireEvent.click(await screen.findByRole('button', { name: 'Save one' }));
    const field = screen.getByLabelText('Command') as HTMLTextAreaElement;
    fireEvent.change(field, { target: { value: 'x'.repeat(4000) } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect((await screen.findByRole('alert')).textContent).toMatch(/too long/);
    expect(saved()).toEqual([]);
    fireEvent.change(field, { target: { value: 'ls' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await settle(async () => {});
    expect((screen.getByLabelText('Command') as HTMLTextAreaElement).value).toBe('ls');
  });
});

it('arranges the key row, and keeps it for all his devices', async () => {
  const { link } = renderArea(<EditKeys open onClose={() => {}} />, { act: answers() });
  const kept = () => JSON.parse(link.ran.filter(({ id, args }) => id === 'vpc.prefs.set' && args.key === 'term.keys').at(-1)!.args.value);
  fireEvent.click(screen.getByRole('button', { name: 'Tab forward' }));
  expect(kept().first.slice(0, 2)).toEqual(['Tab', 'Esc']);
  fireEvent.click(screen.getByRole('button', { name: 'Tab to the 2nd page' }));
  fireEvent.click(screen.getByRole('button', { name: 'Take Escape away' }));
  fireEvent.click(screen.getByRole('button', { name: 'Add Control C, stop' }));
  fireEvent.change(screen.getByLabelText('A text of your own'), { target: { value: 'git ' } });
  fireEvent.click(screen.getByRole('button', { name: 'Add' }));
  expect([kept().first[0], kept().first.slice(-2), kept().second[0]]).toEqual(['BackTab', ['^C', 'text:git '], 'Tab']);
  expect(screen.getByRole('button', { name: 'Add Escape' })).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Back to the first order' }));
  expect(kept()).toBeNull();
  expect(within(screen.getByRole('list')).getAllByRole('listitem')[0].textContent).toContain('Esc');
});
