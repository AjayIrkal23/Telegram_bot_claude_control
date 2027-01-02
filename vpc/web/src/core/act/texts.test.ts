import { expect, inject, test } from 'vitest';
import type { ActionMeta } from '../types/registry.ts';
import { absent, holdText, questionFor } from './texts.ts';

const { pcs: [mercy, girni], actions } = inject('registry');
const meta = (over: Partial<ActionMeta>) => ({ title: 'Forget a network', before: '', ...over }) as ActionMeta;

test('the sentence with the question is title and button, the rest stands below; a "?" in a name changes nothing', () => {
  expect(questionFor(meta({ before: 'Forget {name} on {pc}?' }), mercy, { name: 'Home?' })).toEqual({ title: 'Forget Home? on mercy?', does: 'Forget Home? on mercy', text: '' });
  expect(questionFor(meta({ before: 'It waits for its password.' }), mercy)).toMatchObject({ title: 'Forget a network?', text: 'It waits for its password.' });
  expect(questionFor(meta({ before: 'Restart {pc}? It waits for its password.' }), mercy)).toEqual({ title: 'Restart mercy?', does: 'Restart mercy', text: 'It waits for its password.' });
});

test('a sentence before the question goes below it, and a PC that others use says so once', () => {
  expect(questionFor(meta({ before: 'A test uses {mb} MB. Run it on {pc}?' }), girni, { mb: 90 })).toEqual({ title: 'Run it on girni?', does: 'Run it on girni', text: 'Colleagues work on girni. A test uses 90 MB.' });
  expect(questionFor(meta({ before: 'Stop {name}? Colleagues use it.' }), girni, { name: 'web' }).text).toBe('Colleagues use it.');
  expect(questionFor(meta({ before: 'Delete it? {pc} empties the trash.' }), mercy).text).toBe('mercy empties the trash.');       // the name as it is written
});

test('a PC without a card for sound says so in the words of contracts 29, which are the agent\'s too', () => {
  expect([absent(['sound_out'], {}, mercy), absent(['sound_out'], {}, mercy, true)]).toEqual(['mercy has no sound card.', 'No sound card']);
});

test('the held button says what it does', () => {
  expect(holdText('Restart girni')).toBe('Hold to restart girni');
  expect(holdText('Wi-Fi off on mercy for 10 min')).toBe('Hold: Wi-Fi off on mercy for 10 min');
});

test('switching on another PC names that one alone', () => {
  const wake = actions.mercy.find(({ id }) => id === 'power.wake')!;
  expect(questionFor(wake, mercy, { name: 'girni' })).toMatchObject({ title: 'Switch girni on?', does: 'Switch girni on' });
});

/** Their words are fixed in contracts 27.6 and are about another PC; the sheet shows the PC that runs them in its head. */
const ABOUT_ANOTHER = ['vpc.pc.invite', 'vpc.pc.alone'];

test('an invitation and the word of another PC are asked in the words of contracts 27.6', () => {
  const by = (id: string) => actions.mercy.find((one) => one.id === id)!;
  expect(questionFor(by('vpc.pc.invite'), mercy, {}, { note: ' It holds the token of your bot.' })).toMatchObject({
    title: 'Make an invitation for one more PC?', text: 'Whoever has it within 24 hours can add a PC to yours. It holds the token of your bot.',
  });
  const alone = questionFor(by('vpc.pc.alone'), mercy, {}, { name: 'studio' });
  expect([alone.title, alone.text.replace(/\s+/g, ' ')]).toEqual(['Trust studio?', 'studio says that only you use it now. Then mercy trusts it like a PC of your own.']);
  expect(holdText(alone.does)).toBe('Hold to trust studio');
});

test('every other action of the registry that asks names its PC in the question; "Lock everything" is about all of them', () => {
  for (const pc of [mercy, girni]) {
    for (const one of actions[pc.name].filter(({ id, ask }) => ask && !['power.wake', 'vpc.lock_all', ...ABOUT_ANOTHER].includes(id))) {
      const { title, does } = questionFor(one, pc);
      expect(title, one.id).toContain(pc.name);
      expect(does, one.id).toContain(pc.name);
      expect(title.match(/\?$/), one.id).toBeTruthy();
    }
  }
});
