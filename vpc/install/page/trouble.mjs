// A run that fails, is stopped or is put back (after.mjs joins it). Not shipped.
import { to } from '../../web/qa/steps/setup.mjs';
import { at, failed, ran, s } from './state.mjs';

/** Reasons of a run that did not work, in the words of aptcalls.py and run.py. */
const REASONS = {
  other: 'Ubuntu would have to change other packages: libavcodec58, libavutil56, libgstreamer1.0-0, libgstreamer-plugins-base1.0-0. '
    + 'Nothing was changed. Update this PC first, then start again.',
  unknown: "Ubuntu's package list does not have libspeexdsp1. Update this PC first.",
  half: 'Ubuntu has packages that are only half installed: linux-image-generic. Finish that first.',
  secret: 'Start the setup again: it has to ask for this once more.', shutdown: 'The PC is shutting down. Start the setup again to go on.',
  line: 'agent does not work.',
};
/** What did not all come back is said, with the log (the words of install/text.py). */
const partly = (m) => m.sees('Not everything could be put back. The log: /var/lib/vpc-setup/setup.log');

export const trouble = [
  ...Object.entries(REASONS).map(([id, reason]) => ran(`failed-${id}`, { reason, at: 7 },
    (m) => failed(m, 'Installing the packages', id === 'shutdown' ? null : true), { look: id !== 'other' })),
  ran('failed', {}, (m) => failed(m, 'Marking the exchange.'), { way: true }),
  // [Try again] after an ordinary failure keeps the answers. Only put-back-twice goes back to a question, and the
  // presses of expect/setup.json cannot tell the two apart.
  ran('failed-retry', {}, async (m) => {
    await failed(m, 'Marking the exchange.');
    await m.press('Try again');
    await m.on('summary');
  }, { look: true }),
  s('failed-again', 'broken', async (m) => {
    await m.press('Go on');
    await m.on('run');
    await failed(m, 'Telling you in the chat.');
  }, { look: true }),                               // [Try again] is refused here by setup.py: findings of look-setup
  ran('failed-partly', { at: 7, put_back: false }, async (m) => {
    await failed(m, 'Installing the packages', false);
    await partly(m);
  }),
  ran('stopped-partly', { put_back: false }, async (m) => {
    await m.tell('do stopped');
    await m.on('stopped');
    await partly(m);
  }),
  ran('failed-log', {}, async (m) => {
    await m.tell('do failed');
    await m.press('Show the log');
    await m.has('Hide the log');
  }),
  ran('stopped', {}, async (m) => {
    await m.tell('do stopped');
    await m.on('stopped');
  }, { way: true }),
  s('stopped-webhook', 'new', at('bot', {}, async (m) => {
    await m.type('Token of the bot', '$token-hook');
    await m.press('Take it over now');
    await m.on('owner');
    await to(m, 'run');
    await m.press('Stop');
    await m.page.locator('button.danger').click();
    await m.sees('Stopping');
    await m.tell('do stopped');
    await m.on('stopped');
  })),
  s('broken', 'broken', (m) => m.on('broken'), { way: true }),
  s('broken-putback', 'putback', (m) => m.on('broken')), s('broken-remove', 'unremoved', (m) => m.on('broken')),
  ...[['run-back', 'broken', 'Put everything back'], ['run-back-again', 'putback', 'Finish putting back']].map(([id, scene, label]) => (
    s(id, scene, async (m) => {
      await m.press(label);
      await m.sees('Putting back …');
    }, { way: id === 'run-back' }))),
  s('put-back', 'broken', async (m) => {
    await m.press('Put everything back');
    await m.sees('Putting back …');
    await m.tell('do back');
    await m.sees('Put back');
    await m.on('stopped');
  }, { way: true }),
  s('put-back-partly', { scene: 'broken', put_back: false }, async (m) => {
    await m.press('Put everything back');
    await m.sees('Putting back …');
    await m.tell('do back');
    await m.on('stopped');
    await partly(m);
  }),
  // The way back failed a second time: the reason of run.py names the log, and the page names it once.
  s('put-back-twice', { scene: 'broken', put_back: false, twice: true }, async (m) => {
    await m.press('Put everything back');
    await m.sees('Putting back …');
    await m.tell('do back');
    await m.on('failed');
    await m.sees('Not put back:');
    const text = await m.page.locator('main').innerText();
    if (text.split('setup.log').length !== 2) throw new Error('the log is not named exactly once');
  }),
  s('invite-staging', { scene: 'new', staging: true }, at('invite', {}, async (m) => {
    await m.type('Invitation', '$invite');
    await m.says('A test setup (--staging) joins no other PC.');
  })),
];
