// The pages Transfers and "Files for the chat" in every state that can be. A scene of transfers/scenes.mjs stands where one shows the state already.
export function states(from) {
  const list = from('transfers');
  const chat = from('chat-files-until');
  const open = (full, pc, path, options, wait = 600) => Object.assign(async () => {}, {
    set: { door: 'tg', path: [pc, 'files', path], pcs: { [pc]: { ...full.set.pcs.mercy, ...options } } }, wait,
  });
  /** The topic was read and fails afterwards. */
  const fails = Object.assign(async (page, { pcs, settle }) => {
    await page.waitForTimeout(600);
    const sub = pcs.mercy.heard.findLast((message) => message.t === 'sub' && message.topic === 'transfers');
    pcs.mercy.send({ t: 'res', id: sub.id, ok: false, code: 'failed', msg: 'The list of transfers could not be read on mercy.' });
    await settle();
  }, { set: list.set, wait: list.wait });
  const offline = (full) => Object.assign(async (page, { pcs }) => {
    await page.waitForTimeout(600);
    pcs.mercy.online = false;
    pcs.mercy.drop();
  }, { set: full.set, wait: 2500 });
  /** A PC that takes the line and answers nothing, from the load on: the page goes on waiting. One that is offline would say so. */
  const waiting = Object.assign(async (page, { pcs: { mercy }, settle }) => {
    const { accept } = mercy;
    mercy.accept = (...args) => Object.assign(accept.apply(mercy, args), { receive: () => {} });
    await page.reload();
    await settle();
  }, { set: chat.set, wait: 700 });
  return {
    'files/transfers:filled': list,
    'files/transfers:loading': from('transfers-loading'),
    'files/transfers:empty': from('transfers-empty'),
    'files/transfers:error': fails,
    'files/transfers:offline': from('transfers-offline'),
    'files/transfers:locked': from('transfers-locked'),
    'files/transfers:shared': open(list, 'girni', 'transfers', {}),
    'files/transfers:no-desktop': open(list, 'mercy', 'transfers', { caps: { desktop: false } }),
    'files/chat-files:filled': chat,
    'files/chat-files:loading': waiting,
    'files/chat-files:empty': from('chat-files-none'),
    'files/chat-files:error': open(chat, 'mercy', 'chat-files', { acts: { ...chat.set.pcs.mercy.acts, 'chat.files': () => { throw { code: 'failed', msg: 'mercy could not say.' }; } } }),
    'files/chat-files:offline': offline(chat),
    'files/chat-files:locked': from('chat-files-locked'),
    'files/chat-files:shared': open(chat, 'girni', 'chat-files', {}),
    'files/chat-files:no-desktop': open(chat, 'mercy', 'chat-files', { caps: { chat: true, desktop: false } }),
  };
}

export const answers = {
  'code.open': { root: '/home/mercy', name: 'mercy' },
};
