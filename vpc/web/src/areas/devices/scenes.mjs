// The pages under Devices, their sheets and states, with the longest texts that can come (ui-shell.md 2.1).
import { girniNet, net } from '../network/scene-data.mjs';
import { bt, cameras, drives, drivesOpen, media, pieces, printers, sound } from './scene-data.mjs';

// a grey picture of 8x6 pixels: the shape in which a camera sends one, enough to see the frame it stands in
const JPEG = '_9j_4AAQSkZJRgABAQAAAQABAAD_2wBDABsSFBcUERsXFhceHBsgKEIrKCUlKFE6PTBCYFVlZF9VXVtqeJmBanGQc1tdhbWGkJ6jq62rZ4C8ybqmx5moq6T_wAALCAAGAAgBAREA_8QAFAABAAAAAAAAAAAAAAAAAAAAAf_EABgQAAIDAAAAAAAAAAAAAAAAAAABAwQh_9oACAEBAAA_AGrCsP_Z';
const acts = {
  'cam.snapshot': { jpeg: JPEG },
  'files.places': { rows: [{ id: 'home', path: '/home/mercy' }] },
  'files.list': ({ path }) => {
    if (path?.endsWith('Invoices 2026')) throw { code: 'refused', msg: 'No permission.', extra: { reason: 'permission' } };
    return {
      path: '/home/mercy/Documents/a-folder-with-a-very-long-name-that-goes-on-and-on', parent: '/home/mercy/Documents', total: 205,
      entries: [{ name: 'Invoices 2026', type: 'dir' }, { name: 'a-very-long-file-name-of-a-scanned-invoice-from-december-2026-final-final.pdf', type: 'file' }, { name: 'link-to-the-scans', type: 'link' }],
    };
  },
};
const topics = { bt, sound, media, printers, cameras, drives };
/** A PC that can talk, with names as long as the sound system gives them. */
const talk = {
  mics: [{ ref: 'mic', name: 'USB Camera Analog Stereo' }, { ref: 'mic2', name: 'Ryzen HD Audio Controller Analog Stereo, the socket at the front' }],
  speakers: [{ ref: 'spk', name: 'Ryzen HD Audio Controller Analog Stereo' }, { ref: 'hdmi', name: 'GA107 High Definition Audio Controller Digital Stereo (HDMI)' }],
  chosen: { mic: null, speaker: 'hdmi' }, auto: { mic: 'USB Camera Analog Stereo', speaker: 'Ryzen HD Audio Controller Analog Stereo' },
};
const empty = {
  bt: { ...bt, devices: [] }, sound: { ...sound, sinks: [], sources: [], streams: [], cards: [] }, media: { players: [] }, printers: { rows: [] }, cameras: { rows: [] }, drives: { rows: [] },
};
const girni = {
  caps: { sound_out: false, bluetooth: false, camera: false },
  topics: {
    bt: { present: false, powered: false, discoverable: false, pairable: false, scanning: false, devices: [] },
    sound: { ...sound, sinks: [{ ...sound.sinks[0], name: 'Dummy Output', hardware: false, ports: [] }], sources: [], streams: [], cards: [] },
    media: { players: [] }, printers, cameras: { rows: [] }, drives,
  }, acts,
};
const pcs = (over = {}) => ({ mercy: { topics, acts, caps: { bluetooth: true, sound_out: true, camera: true }, ...over.mercy }, girni: { ...girni, ...over.girni } });
const at = (pc, id, over) => ({ door: 'tg', path: [pc, 'settings', id], pcs: pcs(over) });
const button = (page, name) => page.getByRole('button', { name, exact: typeof name === 'string' }).first();
const tap = (name) => async ({ page }) => { await button(page, name).click(); await page.waitForTimeout(400); };
const gone = (name) => async ({ page, pcs: fakes }) => { await tap(name)({ page }); fakes.mercy.online = false; fakes.mercy.drop(); };
const caps = { bluetooth: true, sound_out: true, camera: true };
const none = { topics: empty, acts, caps };
const broken = (topic, msg) => async ({ page, pcs: fakes }) => {
  await page.waitForTimeout(400);
  Object.defineProperty(fakes.mercy.options.topics, topic, { configurable: true, get() { throw { code: 'failed', msg, extra: {} }; } });
  fakes.mercy.drop();
  await page.waitForTimeout(900);
};

const pages = ['bluetooth', 'sound', 'media', 'printers', 'cameras', 'drives'];
export const scenes = [
  ...pages.map((id) => ({ name: id, set: at('mercy', id) })),
  ...pages.map((id) => ({ name: `${id}-empty`, set: at('mercy', id, { mercy: none }) })),
  ...['bluetooth', 'sound', 'printers', 'drives'].map((id) => ({ name: `${id}-girni`, set: at('girni', id) })),
  { name: 'sound-loading', set: at('mercy', 'sound', { mercy: { topics: { ...topics, sound: undefined }, acts } }) },
  { name: 'sound-error', set: at('mercy', 'sound'), do: broken('sound', 'The sound system does not answer, and says why in a long line of its own words.'), wait: 1200 },
  { name: 'drives-offline', set: at('mercy', 'drives'), wait: 1800, do: async ({ page, pcs: fakes }) => { await page.waitForTimeout(600); fakes.mercy.online = false; fakes.mercy.drop(); } },
  { name: 'device-sheet', set: at('mercy', 'bluetooth'), do: tap(/^A headset/) },
  { name: 'print-file', set: at('mercy', 'printers'), do: tap('Print a file') },
  { name: 'print-file-refused', set: at('mercy', 'printers'), do: async ({ page }) => { await tap('Print a file')({ page }); await tap(/Invoices 2026/)({ page }); } },
  { name: 'drives-open-parts', set: at('mercy', 'drives', { mercy: { topics: { ...topics, drives: drivesOpen } } }) },
  { name: 'settings-list', set: { door: 'tg', path: ['mercy', 'settings'], pcs: pcs() }, wait: 900 },
  { name: 'drives-locked', set: at('mercy', 'drives', { mercy: { topics, acts, caps: { bluetooth: true, sound_out: true, camera: true }, unlocked: false } }), wait: 900 },
  { name: 'print-file-locked', set: at('mercy', 'printers', { mercy: { topics, acts, caps: { bluetooth: true, sound_out: true, camera: true }, unlocked: false } }), do: tap('Print a file') },
  { name: 'picture', set: at('mercy', 'cameras'), do: tap('Take a picture') },
  { name: 'unlock-drive', set: at('mercy', 'drives'), do: tap('Unlock') },
  { name: 'unlock-drive-wrong', set: at('mercy', 'drives', { mercy: { topics, caps, acts: { ...acts, 'drive.unlock': () => { throw { code: 'failed', msg: 'That is not the passphrase, or the drive cannot be read.', extra: {} }; } } } }),
    do: async ({ page }) => { await tap('Unlock')({ page }); await page.getByLabel('Passphrase').fill('wrong'); await page.getByRole('dialog').getByRole('button', { name: 'Unlock', exact: true }).click(); } },
  // At the web door: inside Telegram the question is a popup of Telegram's own, which no picture shows.
  { name: 'bluetooth-off-question', set: { ...at('mercy', 'bluetooth'), door: 'web' }, do:async ({ page }) => { await page.getByRole('switch', { name: 'Bluetooth' }).click(); await page.waitForTimeout(400); } },
  { name: 'sound-windows', set: at('mercy', 'sound', { mercy: { topics, acts, caps: { sound_out: true }, system: 'windows' } }) },
  { name: 'printers-no-service', set: at('mercy', 'printers', { mercy: { topics, acts, caps: { ...caps, printing: false } } }) },
  // The choice of the devices for talking stands on Sound only when the PC can talk.
  { name: 'sound-talk', set: at('mercy', 'sound', { mercy: { topics: { ...topics, talk }, acts: { ...acts, 'talk.devices': {} }, caps: { ...caps, talk: true } } }) },
  ...pages.map((id) => ({ name: `${id}-pieces`, set: at('mercy', id, { mercy: { topics: { ...topics, ...pieces }, acts, caps } }) })),
  { name: 'device-sheet-offline', set: at('mercy', 'bluetooth'), do: gone(/^A headset/), wait: 1800 },
  { name: 'print-file-offline', set: at('mercy', 'printers'), do: gone('Print a file'), wait: 1800 },
  { name: 'unlock-drive-offline', set: at('mercy', 'drives'), do: gone('Unlock'), wait: 1800 },
  { name: 'print-file-error', set: at('mercy', 'printers', { mercy: { topics, caps, acts: { ...acts, 'files.places': () => { throw { code: 'failed', msg: 'The home folder cannot be read just now.', extra: {} }; } } } }), do: tap('Print a file') },
  { name: 'print-file-nothing', set: at('mercy', 'printers', { mercy: { topics, caps, acts: { ...acts, 'files.list': { path: '/run/user/1000', parent: '/run/user', total: 1, entries: [{ name: 'bus', type: 'other' }] } } } }), do: tap('Print a file') },
  { name: 'cameras-error', set: at('mercy', 'cameras', { mercy: { topics: { ...topics, cameras: Object.assign(new Error(), { code: 'failed', msg: 'The cameras cannot be read just now.', extra: {} }) }, acts, caps } }) },
  { name: 'printer-remove-question', set: { ...at('mercy', 'printers', { mercy: { topics: { ...topics, ...pieces }, acts, caps } }), door: 'web' }, do: tap('Remove') },
  // The quick switches stand on the overview:these two need it in the build, `node scripts/fit.mjs network devices overview`.
  { name: 'quick-overview', set: { door: 'tg', path: ['mercy', 'overview'], pcs: pcs({ mercy: { topics: { ...topics, net }, acts, caps: { bluetooth: true, sound_out: true, wifi: true } } }) }, wait: 900 },
  { name: 'quick-overview-girni', set: { door: 'tg', path: ['girni', 'overview'], pcs: pcs({ girni: { ...girni, topics: { ...girni.topics, net: girniNet } } }) }, wait: 900 },
];
