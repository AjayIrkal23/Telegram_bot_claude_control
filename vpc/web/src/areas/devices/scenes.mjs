// The pages under Devices, their sheets and states, with the longest texts that can come (ui-shell.md 2.1).
import { girniNet, net } from '../network/scene-data.mjs';
import { bt, cameras, drives, media, printers, sound } from './scene-data.mjs';

// a 2x1 pixel picture: enough to see the frame it stands in
const JPEG = '_9j_4AAQSkZJRgABAQEASABIAAD_2wBDAAMCAgMCAgMDAwMEAwMEBQgFBQQEBQoHBwYIDAoMDAsKCwsNDhIQDQ4RDgsLEBYQERMUFRUVDA8XGBYUGBIUFRT_wAALCAABAAIBAREA_8QAFAABAAAAAAAAAAAAAAAAAAAACf_EABQQAQAAAAAAAAAAAAAAAAAAAAD_2gAIAQEAAD8AVN__2Q';
const acts = {
  'cam.snapshot': { jpeg: JPEG },
  'files.places': { rows: [{ id: 'home', path: '/home/mercy' }] },
  'files.list': { path: '/home/mercy/Documents/a-folder-with-a-very-long-name-that-goes-on-and-on', parent: '/home/mercy/Documents', total: 205, entries: [{ name: 'Invoices 2026', type: 'dir' }, { name: 'a-very-long-file-name-of-a-scanned-invoice-from-december-2026-final-final.pdf', type: 'file' }] },
};
const topics = { bt, sound, media, printers, cameras, drives };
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
const none = { topics: empty, acts, caps: { bluetooth: true, sound_out: true, camera: true } };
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
  { name: 'picture', set: at('mercy', 'cameras'), do: tap('Take a picture') },
  { name: 'unlock-drive', set: at('mercy', 'drives'), do: tap('Unlock') },
  { name: 'bluetooth-off-question', set: at('mercy', 'bluetooth'), do: async ({ page }) => { await page.getByRole('switch', { name: 'Bluetooth' }).click(); await page.waitForTimeout(400); } },
  { name: 'sound-windows', set: at('mercy', 'sound', { mercy: { topics, acts, caps: { sound_out: true }, system: 'windows' } }) },
  // The quick switches stand on the overview: these two need it in the build, `node scripts/fit.mjs network devices overview`.
  { name: 'quick-overview', set: { door: 'tg', path: ['mercy', 'overview'], pcs: pcs({ mercy: { topics: { ...topics, net }, acts, caps: { bluetooth: true, sound_out: true, wifi: true } } }) }, wait: 900 },
  { name: 'quick-overview-girni', set: { door: 'tg', path: ['girni', 'overview'], pcs: pcs({ girni: { ...girni, topics: { ...girni.topics, net: girniNet } } }) }, wait: 900 },
];
