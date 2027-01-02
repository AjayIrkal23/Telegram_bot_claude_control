// The page "Talk" in every state that can be (SPEC talk 4.2 and 5.5). A scene of src/areas/talk/scenes.mjs stands where one shows
// the state already. The PC of these scenes is girni, which is shared.
const page = (from, over = {}, more = {}, then = async () => {}) => {
  const idle = from('talk-page-idle').set;
  return Object.assign((...args) => then(...args), {
    set: { ...idle, ...over, pcs: { girni: { ...idle.pcs.girni, ...more } } }, wait: 600,
  });
};

/** The list of devices that was asked for and failed, before any was there: one that fails later keeps what it had and looks filled. */
const failed = async (shown, { pcs }) => {
  await shown.waitForTimeout(400);
  const sub = pcs.girni.heard.findLast((message) => message.t === 'sub' && message.topic === 'talk');
  pcs.girni.send({ t: 'res', id: sub.id, ok: false, code: 'failed', msg: 'The sound of girni cannot be read. The log of vpc-agent says why.' });
};

const gone = async (shown, { pcs }) => {
  await shown.waitForTimeout(400);
  pcs.girni.online = false;
  pcs.girni.drop();
};

export function states(from) {
  return {
    'overview/talk:filled': from('talk-open'),
    'overview/talk:loading': page(from, {}, { topics: { talk: undefined } }),
    'overview/talk:empty': from('talk-page-grey'),
    'overview/talk:error': page(from, {}, { topics: { talk: undefined } }, failed),
    'overview/talk:offline': page(from, {}, {}, gone),
    'overview/talk:locked': page(from, {}, { unlocked: false }),
    'overview/talk:shared': from('talk-page-idle'),
    'overview/talk:no-desktop': page(from, {}, { caps: { talk: true, desktop: false, gnome: false }, topics: { talk: { ready: false, why: 'nobody', mic: null, speaker: null, auto: { mic: null, speaker: null }, mics: [], speakers: [], chosen: { mic: null, speaker: null }, since: null, by: null } } }),
  };
}
