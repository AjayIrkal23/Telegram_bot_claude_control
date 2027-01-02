import { screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import { CommandSheet } from './commands/CommandSheet.tsx';
import { forgetTyped, placeFor, remember } from './commands/commands.ts';
import { answers, useFakes } from './testing/fakes.ts';

beforeEach(() => { useFakes(); forgetTyped(); });
afterEach(() => vi.unstubAllGlobals());

const FOLDER = '/home/mercy/CODE_FILES/face_detect';

it('says what "Run" sends where the sheet shows it nowhere', async () => {
  const place = await placeFor(FOLDER);
  const { link, rerender } = renderArea(<div />, { act: answers() });
  link.set({ ready: { ...link.get().ready!, prefs: { [place]: [{ name: 'Tests', text: 'npm test' }] } } });
  const draw = (line: string) => rerender(<CommandSheet folder={`${FOLDER}/src`} line={line} setLine={() => {}} onRun={() => {}} onClose={() => {}} />);
  remember('mercy', 'df -h');
  const sends = () => screen.queryByText(/^Run sends/)?.textContent ?? '';
  draw('rm -rf build');                        // typed into the line, which lies behind the sheet
  await screen.findByText('Tests');
  expect(sends()).toBe('Run sends rm -rf build');
  draw('npm test');                            // the row that he tapped says "again" and not the command
  expect(sends()).toBe('Run sends npm test');
  draw('df -h');                               // typed last: the row itself is the command
  expect(sends()).toBe('');
  draw('');
  expect(sends()).toBe('');
});
