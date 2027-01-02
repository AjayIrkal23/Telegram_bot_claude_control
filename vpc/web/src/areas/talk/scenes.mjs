// Every state of talking for fit.mjs and look.mjs: the button, the page, the line above the tabs and the choice of devices. No PC, no sound.
// The browser's microphone and encoder are stand-ins, and `/ws/talk` is played here. The names begin with `talk-`, by which they are picked.
import { sound } from '../devices/scene-data.mjs';

const NAME = 'Jabra Speak 510 USB conference speakerphone of the meet room';       // 60 characters
const JABRA = { ref: 'jabra', name: NAME };
const OTHER = { ref: 'other', name: 'USB Camera Analog Stereo' };
const talk = (over) => ({
  ready: true, why: null, mic: JABRA, speaker: JABRA, auto: { mic: NAME, speaker: NAME }, mics: [JABRA, OTHER], speakers: [JABRA, OTHER],
  chosen: { mic: null, speaker: null }, since: null, by: null, ...over,
});
const off = (why) => talk({ ready: false, why, mic: null, speaker: null, mics: [], speakers: [] });
const ago = () => Date.now() / 1000 - 133;

/** Runs in the page before the app. `mic`: 'ok', 'wait' (the question is not answered), 'old' (no encoder) or the name of the error. */
function stand(mic, idleSoon) {
  let refuse = mic !== 'ok' && mic !== 'old' && mic !== 'wait' ? mic : '';
  const tracks = [];
  navigator.mediaDevices.getUserMedia = async () => {
    if (mic === 'wait') return new Promise(() => {});
    if (refuse) throw Object.assign(new Error(refuse), { name: refuse });
    const { stream } = new AudioContext().createMediaStreamDestination();
    tracks.push(...stream.getAudioTracks());
    return stream;
  };
  window.takeMicrophone = () => { refuse = 'NotFoundError'; for (const track of tracks) { track.stop(); track.dispatchEvent(new Event('ended')); } };
  // What the system does to a track on its own: an iPhone mutes it in the background and gives it back.
  window.muteMicrophone = (on) => { for (const track of tracks) track.dispatchEvent(new Event(on ? 'mute' : 'unmute')); };
  // Chrome fetches a worklet past Playwright's routes, so the stage cannot serve it: a plain node stands in its place.
  AudioWorklet.prototype.addModule = async () => {};
  window.AudioWorkletNode = function (context) { return Object.assign(context.createGain(), { port: (window.micPort = { close() {} }) }); };
  window.AudioEncoder = mic === 'old' ? undefined : class {
    static isConfigSupported = async () => ({ supported: true });
    state = 'unconfigured';
    configure() { this.state = 'configured'; }
    encode() {}
    close() { this.state = 'closed'; }
  };
  if (!idleSoon) return;
  const real = window.setTimeout.bind(window);
  window.setTimeout = (run, ms, ...rest) => real(run, ms === 14 * 60_000 ? 1500 : ms, ...rest);       // "Still there?" after 1.5 s
}

/** The PC's side of `/ws/talk`: says what the scene wants, then a sign of life every second, so that the line stays. */
async function room(page, say) {
  await page.routeWebSocket(/\/ws\/talk$/, (socket) => {
    page.talkLine = socket;                                             // a step of the check closes it from the PC's side
    const tell = (message) => socket.send(JSON.stringify(message.t === 'state' ? { ...message, since: ago() } : message));
    socket.onMessage((text) => {
      if (typeof text !== 'string' || !JSON.parse(text).ticket) return;
      say.forEach(tell);
      const beat = setInterval(() => tell({ t: 'heard', seq: 0, lost: 0, via: 'relay' }), 1000);
      beat.unref();
      socket.onClose(() => clearInterval(beat));
    });
  });
}

const go = (page, path) => page.evaluate((to) => { window.dispatchEvent(new PopStateEvent('popstate', { state: { path: to, depth: 1 } })); }, path);
const button = (page, name) => page.getByRole('button', { name, exact: true }).first();
const state = (phase, more = {}) => ({ t: 'state', phase, room: 'on', weak: false, ...more });       // `since` is set when it is sent
const volume = (muted = false) => ({ t: 'volume', value: 0.6, muted });

const pcs = (data, more = {}) => ({ girni: { caps: { talk: true, sound_out: true }, topics: { talk: data }, acts: { 'talk.open': { ticket: 'T' } }, ...more } });
const at = (path, data, more, set = {}) => ({ door: 'tg', path: ['girni', ...path], pcs: pcs(data, more), ...set });
const overview = (name, data) => ({ name, set: at(['overview'], data), wait: 400 });

/** He taps "Talk" on the overview; `then` goes on from the page. */
const call = (name, { say = [], mic = 'ok', idleSoon = false, data = talk(), until, then, door = 'tg', frame } = {}) => ({
  name,
  wait: 300,
  set: at(['overview'], data, undefined, { door, frame, init: { content: `(${stand})(${JSON.stringify(mic)}, ${idleSoon})` } }),
  do: async (stage) => {
    const { page } = stage;
    await room(page, say);
    await button(page, 'Talk').click();
    if (until) await page.getByText(until).first().waitFor();
    await then?.(stage);
  },
});
const open = (name, how = {}) => call(name, { say: [volume(), state('open')], until: 'You and the room can hear each other.', ...how });
const says = (name, message, until, how) => call(name, { say: [volume(), message], until, ...how });
const closed = (name, reason, until, how) => call(name, { say: [volume(), state('open'), { t: 'closed', reason }], until, ...how });
/** The speaker goes away when the scene says so; each window has a fake PC of its own. */
const unplugging = {
  data: (fake) => (fake.unplugged ? off('no_speaker') : talk()),
  then: async ({ page, pcs: fakes }) => { fakes.girni.unplugged = true; await page.getByText('This PC has no speaker.').waitFor(); },
};
const sounds = { caps: { talk: true, sound_out: true }, topics: { sound, talk: talk({ chosen: { mic: null, speaker: 'unplugged' } }) } };
const soundPage = (name, then) => ({
  name,
  set: at(['settings', 'sound'], null, sounds),
  do: async (stage) => {
    await stage.page.getByRole('heading', { name: 'Talking' }).evaluate((heading) => heading.scrollIntoView({ block: 'center' }));
    await then?.(stage);
  },
});

export const scenes = [
  overview('talk-button', talk()),
  overview('talk-button-none', off('none')),
  overview('talk-button-no-mic', off('no_mic')),
  overview('talk-button-no-speaker', off('no_speaker')),
  overview('talk-button-nobody', off('nobody')),
  overview('talk-button-in-use', talk({ since: ago(), by: 'another' })),
  overview('talk-button-waiting', undefined),
  open('talk-button-running', { then: async ({ page }) => { await go(page, ['girni', 'overview']); await page.getByText('Talking with girni').waitFor(); } }),
  { name: 'talk-page-idle', set: at(['overview', 'talk'], talk()), wait: 400 },
  { name: 'talk-page-grey', set: at(['overview', 'talk'], off('none')), wait: 400 },
  call('talk-asking', { mic: 'wait', until: 'Allow the microphone to talk.' }),
  call('talk-calling', { until: 'Calling girni…' }),
  says('talk-ringing', state('ringing'), 'The tone is ringing at girni.'),
  open('talk-open'),
  // On Android the voice goes through two connections of the page itself, so that the phone's echo canceller hears it.
  open('talk-android', { frame: 'android' }),
  open('talk-weak', { say: [volume(), state('open', { weak: true })] }),
  open('talk-muted', { then: async ({ page }) => { await button(page, 'Mute my microphone').click(); } }),
  says('talk-room-muted', state('open', { room: 'muted' }), 'The room has switched its microphone off.'),
  says('talk-mic-off', state('open', { room: 'mic_off' }), 'The microphone of girni is muted there.'),
  says('talk-unseen', state('open', { room: 'unseen' }), 'cannot show the notice'),
  call('talk-speaker-muted', { say: [volume(true), state('open')], until: 'They cannot hear you.' }),
  call('talk-both-off', { say: [volume(true), state('open', { room: 'muted' })], until: 'Neither side hears the other.' }),
  says('talk-interrupted', state('waiting'), 'The line is interrupted.'),
  open('talk-still-there', { idleSoon: true, then: async ({ page }) => { await page.getByRole('alert').waitFor(); } }),
  closed('talk-ended', 'ended', 'The conversation is over.'),
  closed('talk-ended-here', 'ended_here', 'It was ended at girni.'),
  closed('talk-ended-unplugged', 'device', 'was unplugged.', unplugging),
  says('talk-ended-error', { t: 'error', code: 'failed', msg: 'The sound of girni could not be started, and says why in a long line of its own words.' }, 'could not be started'),
  call('talk-refused', { mic: 'NotAllowedError', until: 'Telegram did not allow the microphone.' }),
  call('talk-refused-browser', { mic: 'NotAllowedError', until: 'The microphone is blocked', door: 'web' }),
  call('talk-no-microphone', { mic: 'NotFoundError', until: 'This device has no microphone.' }),
  call('talk-old-browser', { mic: 'old', until: 'This browser cannot send your voice.' }),
  open('talk-microphone-gone', { then: async ({ page }) => { await page.evaluate(() => window.takeMicrophone()); await page.getByText('took the microphone away').waitFor(); } }),
  open('talk-strip', { then: async ({ page }) => { await go(page, ['girni', 'settings']); await page.getByText('Talking with girni').waitFor(); } }),
  open('talk-strip-still-there', { idleSoon: true, then: async ({ page }) => { await go(page, ['girni', 'settings']); await page.getByText('Still there?').waitFor(); } }),
  soundPage('talk-devices'),
  soundPage('talk-devices-choice', async ({ page }) => { await page.getByRole('button', { name: /Speaker for talking/ }).click(); await page.waitForTimeout(400); }),
];
