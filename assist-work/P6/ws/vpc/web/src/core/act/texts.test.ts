import { expect, inject, test } from 'vitest';
import type { ActionMeta } from '../types/registry.ts';
import { holdText, questionFor } from './texts.ts';

const { pcs: [mercy, girni], actions } = inject('registry');
const meta = (over: Partial<ActionMeta>) => ({ title: 'Forget a network', before: '', ...over }) as ActionMeta;

test('question and button name the PC, also where the registry does not', () => {
  expect(questionFor(meta({ before: 'Forget {name}?' }), mercy, { name: 'Home?' })).toEqual({ title: 'Forget Home? on mercy?', does: 'Forget Home? on mercy', text: '' });
  expect(questionFor(meta({}), mercy).title).toBe('Forget a network on mercy?');
  expect(questionFor(meta({ before: 'Restart {pc}? It waits for its password.' }), mercy)).toEqual({ title: 'Restart mercy?', does: 'Restart mercy', text: 'It waits for its password.' });
});

test('a sentence before the question goes below it, and a PC that others use says so once', () => {
  expect(questionFor(meta({ before: 'A test uses {mb} MB. Run it?' }), girni, { mb: 90 })).toEqual({ title: 'Run it on girni?', does: 'Run it on girni', text: 'Colleagues work on girni. A test uses 90 MB.' });
  expect(questionFor(meta({ before: 'Stop {name}? Colleagues use it.' }), girni, { name: 'web' }).text).toBe('Colleagues use it.');
  expect(questionFor(meta({ before: 'Delete it? {pc} empties the trash.' }), mercy).text).toBe('mercy empties the trash.');       // the name as it is written
});

test('the held button says what it does', () => {
  expect(holdText('Restart girni')).toBe('Hold to restart girni');
  expect(holdText('Wi-Fi off on mercy for 10 min')).toBe('Hold: Wi-Fi off on mercy for 10 min');
});

test('switching on another PC names that one alone', () => {
  const wake = actions.mercy.find(({ id }) => id === 'power.wake')!;
  expect(questionFor(wake, mercy, { name: 'girni' })).toMatchObject({ title: 'Switch girni on?', does: 'Switch girni on' });
});

test('every other action of the registry that asks names its PC in the question', () => {
  for (const pc of [mercy, girni]) {
    for (const one of actions[pc.name].filter(({ id, ask }) => ask && id !== 'power.wake')) {
      const { title, does } = questionFor(one, pc);
      expect(title, one.id).toContain(pc.name);
      expect(does, one.id).toContain(pc.name);
      expect(title.match(/\?$/), one.id).toBeTruthy();
    }
  }
});
