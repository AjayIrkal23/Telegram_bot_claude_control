// Every state of every page of the setup: how the program stands (`scene`, vpc/install/page/standin.py), and how a person
// gets there. vpc/install/page/look.mjs draws each and presses what can be pressed there. `way`: the picture is one of the
// row of the owner's own PC, `look`: nothing is pressed there. Who the owner is: page/owner-states.mjs. The summary, a run
// and what follows: page/after.mjs.
import { after } from '../../../install/page/after.mjs';
import { owner } from '../../../install/page/owner-states.mjs';
import { at, s, same } from '../../../install/page/state.mjs';
import { LABELS } from '../steps/setup.mjs';

const { LINE, TOKEN, PIN } = LABELS;
/** On the page: the text is typed, and what the check says is there. */
const typed = (page, label, text, says, said) => at(page, said, async (m) => {
  await m.type(label, text);
  if (says) await m.says(says);
});

const start = [
  s('start', 'new', at('start')),
  s('start-bot', 'bot', at('start'), { way: true }),
  ...['debian', 'nosudo', 'full', 'root', 'theirs'].map((one) => s(`refused-${one}`, one, (m) => m.on('refused'))),
];

const invite = [
  s('invite', 'new', at('invite'), { way: true }),
  s('invite-read', 'new', typed('invite', 'Invitation', '$invite', 'From girni')),
  s('invite-kept', 'new', at('name', { invite: '$invite' }, async (m) => {
    await m.press('Back');
    await m.on('invite');
  })),
  s('invite-line', 'new', typed('invite', 'Invitation', '$line-ok', 'This is the line')),
  s('invite-wrong', 'new', typed('invite', 'Invitation', 'good morning', 'This is not a line')),
  s('invite-ended', 'new', typed('invite', 'Invitation', '$invite-ended', 'ended at')),
  s('invite-join', 'set', async (m) => {
    await m.menu('Join your other PCs');
    await m.on('invite');
    await m.next();
    await m.says('Paste the invitation.');
  }),
  s('invite-gone','new', typed('invite', 'Invitation', '$invite-gone', 'has a new token')),
];

const name = [
  s('name', 'bot', at('name'), { way: true }),
  s('name-empty', 'alone', at('name', {}, async (m) => {
    await m.type('Name', '');
    await m.next();
    await m.sees('Type a name.');
  })),
  s('name-wrong', 'new', typed('name', 'Name', 'Office PC upstairs beside the window', '1 to 20')),
  s('invite-breaks', { scene: 'new', breaks: true }, typed('invite', 'Invitation', '$invite', 'Something went wrong here')),
  s('name-reserved','new', typed('name', 'Name', 'all', 'mean something else')),
  s('name-taken', 'new', typed('name', 'Name', 'girni', 'One of your PCs', { invite: '$invite' })),
];

const shared = [
  s('shared', 'bot', at('shared'), { way: true }),
  s('shared-same', 'bot', at('shared', {}, (m) => m.pick(same)), { way: true }),
  s('shared-alone', 'alone', at('shared')),
  s('shared-change', { scene: 'all', facts: { python: '3.10' } }, async (m) => {
    await m.menu('Who uses this PC');
    await m.on('shared');
    await m.pick(same);
    await m.next();
    await m.says('Tick that');
  }),
  s('from_shared', 'new', at('from_shared', { invite: '$invite', shared: /No, only me/ })),
];

const line = (id, does, says, more) => s(`server-${id}`, 'new', typed('server', LINE, does, says), more);
const server = [
  s('server', 'bot', at('server'), { way: true }),
  s('server-without', 'bot', at('server', {}, async (m) => {
    await m.press('Go on without an address');
    await m.sees('I have a line after all');
  }), { way: true }),
  s('server-empty', 'new', at('server', {}, async (m) => {
    await m.next();
    await m.sees('I have a line after all');
  })),
  s('server-found', 'bot', typed('server', LINE, '$line-ok', '✓ Your server'), { way: true }),
  line('cert', '$line-cert', 'not yours'), line('down', '$line-down', 'does not answer'),
  line('offline', '$line-offline', 'has no network'), line('limit', '$line-limit', 'within an hour'),
  line('full', '$line-full', '50 PCs'), line('blocked', '$line-blocked', 'blocked'), line('none', '$line-none', 'Get a new line'),
  line('command', '$line-named', 'At the PC'), line('runs', '$line-runs', 'belongs to a PC that is running'),
  line('bare', '$invite-bare', 'brings no server'), line('address', 'https://pc-m.example.org', 'This is the address of mercy'),
  line('front', 'pc-new.front.example.org', 'Your server is there'), line('words', 'my server', 'That is no address'),
  line('nobody', 'https://pc-new.nobody.example.org', 'No Docketrun Assist server'),
  s('server-kept', 'kept', at('server', {}, (m) => m.sees('The address this PC had'))),
  s('server-kept-other', 'kept', at('server', {}, (m) => m.pick(/Another address/))),
  s('server-kept-again', 'kept', at('server', {}, async (m) => {
    await m.pick(/Another address/);
    await m.pick(/The address this PC had/);
    await m.says('✓ The address');
  })),
  s('address-change', 'set', async (m) => {
    await m.menu('Address');
    await m.on('invite');
    await m.next();
    await m.on('server');
    await m.next();
    await m.says('To go on with the bot alone');
  }),
];

const token = (id, text, says, more = {}) => s(`bot-${id}`, more.scene ?? 'new', typed('bot', TOKEN, text, says, more.said), more);
const bot = [
  s('bot', 'new', at('bot')),
  s('bot-runs', 'bot', at('bot', { shared: same }, (m) => m.sees('The bot that runs on this PC: @')), { way: true }),
  s('bot-another', 'bot', at('bot', {}, (m) => m.pick(/Another bot/))),
  s('bot-missing', 'new', at('bot', {}, async (m) => {
    await m.next();
    await m.sees('Paste the token of the bot.');
  })),
  token('found', '$token-long', '✓ @'), token('named', '$token-named', 'stays as it is'),
  token('unknown', '$token-unknown', 'does not know this token'), token('silent', '$token-silent', 'does not answer from here'),
  token('hook', '$token-hook', 'Another service'),
  s('bot-slow', { scene: 'new', slow: 5 }, typed('bot', TOKEN, '$token-good', 'One moment'), { look: true }),
  s('bot-invite', 'new', at('bot', { invite: '$invite', shared: /No, only me/ })),
  s('bot-invite-shared', 'new', at('bot', { invite: '$invite', shared: same }, async (m) => {
    await m.pick(/The same bot as/);
    await m.has('Use a bot of its own');
  })),
  s('bot-invite-runs', 'bot', at('bot', { invite: '$invite' })),
  s('bot-invite-none', 'new', at('bot', { invite: '$invite-gone', shared: /No, only me/ }, async (m) => {
    await m.pick(/The same bot as/);
    await m.says('has a new token by now');
    await m.sees('Token of the bot');
  })),
  s('bot-invite-typed', 'new', at('bot', { invite: '$invite-gone', shared: /No, only me/ }, async (m) => {
    await m.pick(/The same bot as/);
    await m.says('has a new token by now');
    await m.type(TOKEN, '$token-good');
    await m.says('✓ @');
  })),
  s('bot-kept', 'new', at('owner', {}, async (m) => {
    await m.press('Back');
    await m.on('bot');
  })),
];

const add = (id, path, says, scene = 'new') => s(`folders-${id}`, scene, at('folders', {}, async (m) => {
  await m.type('Add a folder', path);
  await m.press('Add a folder');
  if (!says) return;
  await m.next();
  await m.says(says);
}));
const folders = [
  s('folders', 'bot', at('folders'), { way: true }), s('folders-none', 'alone', at('folders')),
  add('added', '/home/docketrun/a-folder-with-a-very-long-name-that-goes-on-and-on-and-on/projects'),
  add('missing', '/home/docketrun/CODE', 'There is no folder'), add('colon', '/home/docketrun/a:b', 'has a colon'),
  add('short', 'CODE_FILES', 'is no full path'), add('theirs', '/home/docketrun/bot.env', 'is no folder of yours'),
];

const pins = (id, first, again, says, said, scene = 'new') => s(`pin-${id}`, scene, at('pin', said, async (m) => {
  await m.type(PIN[0], first);
  await m.type(PIN[1], again);
  await m.next();
  await m.says(says);
}));
const pin = [
  s('pin', 'bot', at('pin', { shared: same }), { way: true }), s('pin-alone', 'alone', at('pin')),
  s('pin-missing', 'new', at('pin', {}, async (m) => {
    await m.next();
    await m.sees('Type a PIN');
  })),
  pins('differ', '$pin', '$password', 'The two are not the same.'), pins('short', '1234', '1234', '6 to 32'),
  pins('run', '123456', '123456', 'straight run'), pins('same', '777777', '777777', 'same character'),
  pins('pad', 'पासवर्ड', 'पासवर्ड', 'ordinary keyboard'),
  s('pin-stays', 'kept', at('pin')),
  s('pin-stored', 'new', at('login', {}, async (m) => {
    await m.press('Back');
    await m.on('pin');
  })),
];

const web = (id, user, one, two, says, said, scene = 'new') => s(`login-${id}`, scene, at('login', said, async (m) => {
  await m.pick(/Set it now/);
  await m.type('Name', user);
  await m.type('Password, at least 12 characters', one);
  await m.type('Password again', two);
  if (!says) return;
  await m.next();
  await m.sees(says);
}));
const login = [
  s('login', 'new', at('login')), s('login-without', 'new', at('login', { pin: null })),
  { ...web('shared', 'ajay', '$password', '$password', '', { shared: same }, 'bot'), way: true },
  web('differ', 'ajay', '$password', '$pin', 'The two are not the same.'), web('name', 'aj', '$password', '$password', '3 to 64'),
  web('no-name', '', '$password', '$password', 'Type a name for the web.'), web('none', 'ajay', '', '', 'Type a password.'),
  web('short', 'ajay', 'short', 'short', 'At least 12'), web('named', 'ajay', 'ajay is here now', 'ajay is here now', 'The name stands in it'),
  web('row', 'ajay', 'aaaaaaaaaaaaaa', 'aaaaaaaaaaaaaa', 'That is one character'),
  web('listed', 'ajay', 'passwordpassword', 'passwordpassword', 'on the lists'),
  web('long', 'ajay', 'long '.repeat(26), 'long '.repeat(26), 'At most 128'),
  web('belongs', 'ajay', '$password', '$password', 'which only you use', { invite: '$invite', shared: same }),
  s('login-join', 'new', at('login', { invite: '$invite', shared: /No, only me/ })),
];

export const states = [...start, ...invite, ...name, ...shared, ...server, ...bot, ...owner, ...folders, ...pin, ...login, ...after];
