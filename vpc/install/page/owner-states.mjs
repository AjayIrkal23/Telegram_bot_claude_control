// The states of the question who the owner is (vpc/web/qa/states/setup.mjs has the other questions). Not shipped.
import { LABELS } from '../../web/qa/steps/setup.mjs';
import { at, s, same } from './state.mjs';

const tapped = (id, given, says, more = {}) => s(`owner-${id}`, more.scene ?? 'new', at('owner', { bot: given, ...more.said }, async (m) => {
  await m.page.locator('svg.qr').waitFor();
  await m.tell('do tap');
  await m.says(says);
  await more.then?.(m);
}), more);
const sent = async (m, id = '12345678') => {
  await m.type('Your Telegram number', id);
  await m.press('Send me a number');
};
const byHand = (then) => at('owner', {}, async (m) => {
  await m.pick(/No, somebody else/);
  await then(m);
});

export const owner = [
  s('owner', 'new', at('owner', {}, (m) => m.page.locator('svg.qr').waitFor())),
  s('owner-late', 'new', at('owner', {}, async (m) => {
    await m.page.locator('svg.qr').waitFor();
    await m.page.clock.fastForward(61000);
    await m.sees('Nothing came?');
  }), { clock: true }),
  tapped('found', '$token-good', 'is the owner'), tapped('mercy', '$token-mercy', 'This bot has mercy already'),
  s('owner-mercy-change', 'botonly', async (m) => {
    await m.menu('Bot');
    await m.on('bot');
    await m.pick(/Another bot/);
    await m.type(LABELS.TOKEN, '$token-mercy');
    await m.next();
    await m.on('owner');
    await m.page.locator('svg.qr').waitFor();
    await m.tell('do tap');
    await m.says('This bot has mercy already');
  }),
  tapped('laptop', '$token-laptop', 'This bot is on laptop too', { said: { shared: same } }),
  tapped('foreign', '$token-foreign', 'Another program is answering'),
  tapped('taken', '$token-taken', 'Another of your PCs is called studio.'),
  tapped('renamed', '$token-taken', 'Another of your PCs is called studio.', { then: async (m) => {
    await m.type('Name of this PC', 'lab');
    await m.page.keyboard.press('Enter');
    await m.says('is the owner');
  } }),
  s('owner-is-that-you', 'bot', at('owner'), { way: true }),
  s('owner-which', 'bots', at('owner', {}, async (m) => {
    await m.next();
    await m.says('Say which one is you.');
  })),
  s('owner-hand', 'bot', byHand((m) => m.sees('Type your Telegram number.'))),
  s('owner-sent', 'bot', byHand(async (m) => {
    await sent(m);
    await m.says('Enter the number');
  })),
  s('owner-no-start', 'bot', byHand(async (m) => {
    await sent(m, '999');
    await m.says('first, then try again');
  })),
  s('owner-no-number', 'bot', byHand(async (m) => {
    await sent(m, 'ajay');
    await m.says('It has only digits');
  })),
  s('owner-wrong-number', 'bot', byHand(async (m) => {
    await sent(m);
    await m.says('Enter the number');
    await m.type('Number that the bot sent', '1');
    await m.next();
    await m.says('That is not the number.');
  })),
  s('owner-nobody', 'nobody', at('owner', {}, (m) => m.sees('Type your Telegram number.'))),
];
