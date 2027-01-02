// The live screen in every state that can be. A scene of src/areas/screen/scenes.mjs stands where one shows the state already.
const none = (from, rows) => {
  const full = from('live');
  return Object.assign(async () => {}, {
    set: { door: 'tg', path: ['mercy', 'screen'], pcs: { mercy: { ...full.set.pcs.mercy, topics: { monitors: rows }, caps: { rtc: false } } } }, wait: 600,
  });
};
/** The list of monitors that was asked for and failed: the page has nothing to show but what went wrong. */
const failed = (from) => Object.assign(async (page, { pcs }) => {
  await page.waitForTimeout(600);
  const sub = pcs.mercy.heard.findLast((message) => message.t === 'sub' && message.topic === 'monitors');
  pcs.mercy.send({ t: 'res', id: sub.id, ok: false, code: 'failed', msg: 'The monitors of mercy cannot be read. The log of vpc-agent says why.' });
}, { set: none(from, undefined).set, wait: 600 });

export function states(from) {
  return {
    'screen:filled': from('live'),
    'screen:loading': from('loading'),
    'screen:empty': none(from, { rows: [] }),
    'screen:error': failed(from),
    'screen:offline': from('offline'),
    'screen:locked': from('app-locked-no'),
    'screen:shared': from('live-girni'),
    'screen:no-desktop': from('nobody'),
  };
}
