// Every page and state of the files for fit.mjs and look.mjs, with a disk that answers like the PC.
import { held, hold } from '../../../scripts/scenes.mjs';
import { madeUp } from '../../../scripts/stagePcs.mjs';
import { VpcError } from '../../core/net/error.ts';
import { diskOf, entry, HOME, PLACES } from './testing/disk.ts';
import { transferScenes } from './transfers/scenes.mjs';

const LONG = 'A report about the migration of the recording server to the new database with all attachments and a name that no phone can show in one line (final, really final).pdf';
const DEEP = '/home/mercy/CODE_FILES/DOCKETRUN_NVR_LAUNCHER/services/recording/migrations/2025-12-23-new-database';
const CODE = ['agentic-mercy', 'face_detect', 'PPL_COUNT', 'rokotoko', 'SLR_VIDEOS', 'TokenEconomizer'];
const FOLDERS = {
  '/home/mercy': [...HOME, entry('Documents'), entry('Pictures'), entry('Videos'), entry('invoice-2025-12.pdf', { size: 88_120 }), entry('backup.tar.gz', { size: 6_420_000_000 }), entry('todo.md', { size: 1204 })],
  '/home/mercy/CODE_FILES': CODE.map((name) => entry(name)), '/home/mercy/Downloads': [entry('report.pdf')], '/home/mercy/empty': [],
  '/home/mercy/Documents': [entry('.notes.txt.1a2b3c4d.vpc-part', { type: 'file', size: 812, kept: { of: 'notes.txt', title: 'Your text of 14:31' } }), entry('notes.txt', { size: 812 })],
  '/home/mercy/many': Array.from({ length: 20_000 }, (_, i) => entry(`camera-2025-12-23-${String(i).padStart(5, '0')}.jpg`, { size: 184_000 + i })),
  [DEEP]: [entry(`${LONG.slice(0, -4)}`, { type: 'dir' }), entry(LONG, { size: 1_234_567_890 }), entry('a_name_without_any_space_that_is_longer_than_every_phone_that_he_has_ever_had.json')],
  '/etc': [entry('ssh', { owner: 'root' }), entry('nginx', { owner: 'root' }), entry('hosts.conf', { owner: 'root', size: 312 }), entry('fstab.txt', { owner: 'root', size: 902 })],
  // What the designer has drawn (design2/pages/w-files-*.html).
  '/home/mercy/NVR-Exports/Gate_5': [['Cam_1', 4096], ['Cam_2', 4096], ['9AM - 10AM.mp4', 1.5e9], ['10AM - 11AM.mp4', 1.6e9], ['11AM - 12PM.mp4', 1.4e9], ['gate5-counts.csv', 217_000], ['camera positions and the angles of gate 5, final.pdf', 2.2e6],
    ['gate5-overview.jpg', 4e6], ['count_rules.py', 9216], ['november.zip', 19.5e9], ['handover-notes.txt', 4096], ['october.zip', 18.9e9], ['gate5-map.png', 1.15e6], ['september.zip', 18.1e9], ['august.zip', 18.4e9]]
    .map(([name, size], i) => entry(name, { size, mtime: Math.round(Date.now() / 1000) - 3600 * [1, 1, 2, 3, 4, 5, 30, 90, 140, 500, 600, 1200, 1700, 2100, 2900][i] })),
  'C:\\Users\\x\\code': [entry('face_detect'), entry('report.pdf')],
};
const TEXT = Array.from({ length: 900 }, (_, i) => (i % 40 === 3 ? `2025-12-23 09:${String(i % 60).padStart(2, '0')} Error: the camera did not answer within 30 seconds, tried 3 times, waiting for the next round` : `2025-12-23 09:${String(i % 60).padStart(2, '0')} frame ${i} ok`)).join('\n');
// A drawn page in place of a preview: lines of text on paper.
const PAGE = `data:image/svg+xml;base64,${Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="595" height="842"><rect width="595" height="842" fill="#fff"/><rect x="60" y="60" width="300" height="26" fill="#223"/>${
  Array.from({ length: 34 }, (_, i) => `<rect x="60" y="${120 + i * 19}" width="${[470, 450, 465, 300][i % 4]}" height="7" fill="#99a"/>`).join('')}</svg>`).toString('base64')}`;
const refused = (reason, msg) => () => { throw new VpcError('refused', msg, { reason }); };
const job = (id, more) => ({ id, title: 'Search', kind: 'files.search', state: 'running', progress: null, line: '', started: 1, root: false, rows: [], ...more });
const FOUND = [
  { path: `${DEEP}/guard.py`, type: 'file', size: 2048, mtime: 1_766_400_000 }, { path: '/home/mercy/CODE_FILES/face_detect/guard', type: 'dir', size: 4096, mtime: 1_766_300_000 },
  { path: `/home/mercy/CODE_FILES/face_detect/tests/${LONG}`, type: 'file', size: 912_000, mtime: 1_756_300_000 },
];
const LINES = FOUND.filter(({ type }) => type === 'file').map((row, i) => ({ ...row, line: 42 + i * 1180, text: 'def guard(frame, limit=30):  # looks whether a face is there, and says who it is when it is known' }));
const SIZES = [...CODE.map((name, i) => ({ path: `/home/mercy/${name}`, bytes: 48e9 / 3 ** i })), { path: '/home/mercy', bytes: 73e9 }];
const TRASHED = [
  { uri: 'trash:///1', name: LONG, path: `${DEEP}/${LONG}`, type: 'file', size: 88, deleted: '2025-12-23T09:00:00' }, { uri: 'trash:///2', name: 'old build', path: '/home/mercy/CODE_FILES/old build', type: 'dir', size: 0, deleted: '2025-11-02T18:20:00' },
  { uri: 'trash:///3', name: 'notes.txt', path: '/home/mercy/notes.txt', type: 'file', size: 88, deleted: '2025-10-01T08:00:00' },
];
const DRIVES = [
  { id: 'nvme0n1p3', name: 'System', size: 1.8e12, mounted_at: '/', removable: false, locked: false }, { id: 'sda1', name: 'Recordings of all cameras since 2023', size: 8e12, mounted_at: '/media/mercy/Recordings', removable: false, locked: false },
  { id: 'sdb1', name: 'STICK', size: 32e9, mounted_at: null, removable: true, locked: false }, { id: 'sdc1', name: 'Safe', size: 64e9, mounted_at: null, removable: true, locked: true },
];
const PRINTERS = [{ name: 'HP_LaserJet_Pro_MFP_M428fdw_in_the_office', state: 'idle', reason: 'none', default: true, jobs: [] }, { name: 'Home', state: 'stopped', reason: 'media-empty', default: false, jobs: [] }];

const click = (page, name, exact = true) => page.getByRole('button', { name, exact }).first().click();
const mark = async (page, ...names) => { for (const name of names) await page.getByRole('checkbox', { name: `Select ${name}` }).first().click(); };
const more = async (page, ...names) => { await mark(page, ...names); await click(page, 'More'); await page.getByRole('dialog').waitFor(); };

const IDS = ['files.places', 'files.list', 'files.stat', 'files.read', 'files.preview', 'files.search', 'files.du', 'files.trash_list', 'files.upload', 'files.download', 'files.room', 'files.trash', 'files.move',
  'chat.folder', 'chat.files', 'rfiles.list', 'rfiles.stat', 'rfiles.read'];
// What a press may ask beyond what its scene is about; a scene's own answer comes first.
// As the PC answers for an archive: its bytes are no text, and no picture is made of it.
const ARCHIVE = /\.(zip|gz)$/;
const ALSO = {
  'files.read': ({ path }) => (ARCHIVE.test(path) ? { b64: 'UEsDBAo=', size: 18e9, binary: true } : { text: '', size: 0, binary: false }),
  'files.preview': ({ path }) => { if (ARCHIVE.test(path)) throw new VpcError('refused', 'There is nothing to see of this kind of file.', { reason: 'none' }); },
'files.search': { job: 's' }, 'files.du': { job: 'd' }, 'files.trash_list': { rows: TRASHED },
  'files.download': { url: '/dl/T', name: 'x', id: 'd' }, 'files.upload': { url: '/up/T', offset: 0, id: 'x' }, 'files.room': { free: 1.2e12, total: 2e12 }, 'chat.files': { until: null },
  'files.trash': {}, 'files.move': {}, 'chat.folder': { folders: [] },
};
const pcOf = ({ acts = {}, topics = {}, ...over }) => {
  const { answer } = diskOf(FOLDERS, { ...ALSO, ...acts });
  return { topics: { printers: { rows: PRINTERS }, drives: { rows: DRIVES }, ...topics }, acts: Object.fromEntries(IDS.map((id) => [id, (args) => answer(id, args)])), ...over };
};
/** `at`: the folder on view, as the rest of the path. `both`: the other PC has folders too, and what stands here; `third`: a third PC.
 * `whole`: the press run presses all that stands here, also what it has pressed in another scene. */
const scene = (name, { at = [], acts, topics, then, wait, pc = 'mercy', more: over = {}, both, third, set = {}, whole } = {}) => ({
  name, wait, again: whole,
  set: { door: 'tg', path: [pc, 'files', ...at], ...set, ...(third ? { list: ['mercy', 'girni', madeUp('attic')] } : {}), get pcs() { return { [pc]: pcOf({ acts, topics, ...over }), ...(both ? { girni: pcOf(both) } : {}), ...(third ? { attic: pcOf(third) } : {}) }; } },
  do: async (stage) => { await then?.(stage); },
});
const text = { 'files.read': { text: TEXT, size: 1_900_000, binary: false }, 'rfiles.read': { text: TEXT.slice(0, 4000), size: 4000, binary: false } };
const never = () => new Promise(() => {});
const broken = () => { throw new VpcError('failed', 'The disk answers with an error.'); };
/** After ten seconds of nothing the page says so and offers "Try again". */
const retry = async ({ page }) => page.getByRole('button', { name: 'Try again' }).first().waitFor({ timeout: 15_000 });
/** Takes a stage or a page. */
const again = async (from) => (from.page ?? from).getByRole('button', { name: 'Try again' }).first().waitFor();

/** A scene that is pressed `whole` would press the page and all that it opens anew, for longer than the run gives a scene: of its buttons only those that `left`
 * names stay, and a button that has to be held, on the page and in every sheet that opens. The others are greyed for the press run. Telegram's own popup lies
 * outside the body and stays whole. */
const keep = (page, ...left) => page.evaluate((names) => {
  const spare = () => document.body.querySelectorAll('button, a[href]').forEach((one) => {
    const said = (one.getAttribute('aria-label') ?? one.innerText).split('\n')[0];
    if (!names.includes(said) && !said.startsWith('Hold to')) one.setAttribute('aria-disabled', 'true');
  });
  spare();
  new MutationObserver(spare).observe(document.body, { childList: true, subtree: true });
}, left);
const toMove = async (page, folder) => { await more(page, 'report.pdf'); await click(page, 'Move'); await page.getByRole('dialog').getByRole('button', { name: `${folder}, folder` }).click(); };
/** The test browser has no sheet for sharing. */
function canShare() {
  Object.defineProperty(navigator, 'canShare', { value: () => true });
  Object.defineProperty(navigator, 'share', { value: async () => {} });
}
const CHAT = { caps: { chat: true } };
const jobs = (...made) => ({ jobs: { rows: made } });

/** Stands behind a button that another scene has pressed, or shows only in a state of its own. */
const behind = [
  scene('folder-item', { then: async ({ page }) => more(page, 'CODE_FILES') }),
  scene('chat-send', { at: ['at', '/home/mercy/Downloads'], more: CHAT, set: { init: canShare }, whole: true, then: async ({ page }) => {
    await page.route('**/dl/**', (route) => route.fulfill({ headers: { 'Access-Control-Allow-Origin': '*' }, body: 'x' }));
    await mark(page, 'report.pdf');
    await keep(page, 'More', 'Share…', 'Send to chat', 'Close');
  } }),
  scene('chat-save', { at: ['at', '/home/mercy/empty'], more: CHAT, whole: true, then: async ({ page }) => keep(page, 'More about this folder', 'Allow the chat to save here', 'Close') }),
  scene('marked-root', { at: ['root', '/etc'], whole: true, then: async ({ page }) => { await mark(page, 'hosts.conf'); await keep(page, 'Delete', 'Delete on mercy', 'Cancel'); } }),
  scene('mode-root', { at: ['root', '/etc'], whole: true, then: async ({ page }) => { await more(page, 'hosts.conf'); await keep(page, 'Permissions', 'Change', 'Close'); } }),
  scene('marked-refused', { acts: { 'files.trash': refused('gone', 'It is not there any more.') }, whole: true, then: async ({ page }) => { await mark(page, 'report.pdf'); await keep(page, 'Trash'); } }),
  scene('mkdir-typed', { then: async ({ page }) => { await click(page, 'Add files or a folder'); await click(page, 'New folder'); await page.getByRole('textbox', { name: 'Name' }).fill('reports'); } }),
  scene('rename-typed', { then: async ({ page }) => { await more(page, 'report.pdf'); await click(page, 'Rename'); await page.getByRole('textbox', { name: 'Name' }).fill('report-2.pdf'); } }),
  scene('move-into', { acts: { 'files.move': { job: 'm' } }, topics: jobs(job('m', { kind: 'files.move', state: 'done' })), then: async ({ page }) => toMove(page, 'CODE_FILES') }),
  scene('move-into-gone', { then: async ({ page }) => { await toMove(page, 'photos'); await page.getByRole('button', { name: 'Open the folder above' }).waitFor(); } }),
  scene('move-into-broken', { acts: { 'files.list': (args) => (args.path === '/home/mercy/CODE_FILES' ? broken() : diskOf(FOLDERS).answer('files.list', args)) }, then: async ({ page }) => { await toMove(page, 'CODE_FILES'); await again(page); } }),
  scene('sizes-failed', { acts: { 'files.du': broken }, then: async ({ page }) => { await click(page, 'More about this folder'); await page.getByRole('dialog').getByRole('button', { name: 'Folder sizes' }).click(); await again(page); } }),
  scene('picture-second', { acts: { 'files.preview': { data_url: PAGE, pages: 12 } }, then: async ({ page }) => { await click(page, 'report.pdf'); await click(page, 'Next page'); await page.getByRole('img', { name: /page 2/ }).waitFor(); } }),
  scene('web-folder', { at: ['at', DEEP], set: { door: 'web', size: 'phone' } }),
  scene('send-picked', { whole: true, then: async ({ page }) => {
    page.on('filechooser', (chooser) => chooser.setFiles({ name: 'notes-2.txt', mimeType: 'text/plain', buffer: Buffer.from('x') }).catch(() => {}));   // a chooser of a folder takes no made file
    await page.route('**/up/**', never);
    await keep(page, 'Add files or a folder', 'Photos and videos', 'Camera', 'Files', 'A folder', 'Close');
  } }),
  // The press run takes the rows of the kit for one row and presses three of them (qa/kinds.mjs `handed`): these two leave two of the folder's sheet each.
  ...[['folder-rows-copy', ['Copy path', 'Folder sizes']], ['folder-rows-more', ['Properties', 'Transfers']]]
    .map(([name, titles]) => scene(name, { at: ['at', '/home/mercy/Downloads'], whole: true, then: async ({ page }) => keep(page, 'More about this folder', ...titles, 'Close') })),
  // The edge between the two halves is 1 px wide and so no target of the press run; held it is 2.
  scene('side-by-side-held', { set: { size: 'desk' }, both: {}, then: async ({ page }) => {
    await page.getByRole('list', { name: /^Files in/ }).nth(1).waitFor();
    await page.getByRole('separator', { name: 'Width of the lists' }).dispatchEvent('pointerdown', { pointerId: 1, pointerType: 'mouse' });
  } }),
  scene('three-pcs', { set: { size: 'desk' }, both: {}, third: {}, then: async ({ page }) => page.getByRole('list', { name: /^Files in/ }).nth(1).waitFor() }),
  scene('side-by-side-places-error', { set: { size: 'desk' }, both: { acts: { 'files.places': broken } }, then: again }),
  scene('side-by-side-places-slow', { set: { size: 'desk' }, both: { acts: { 'files.places': never } }, whole: true, then: async (stage) => { await retry(stage); await keep(stage.page, 'Try again'); } }),
];

/** The press run does a scene in one go and has 900 s for it, and the first scene that opens a sheet presses all that stands in it and behind it.
 * So the two large sheets, that of a folder and that of a file, have scenes of one size each, ahead of the others. */
const sized = (name, at) => ['phone', 'desk'].map((size) => scene(`${name}-${size}`, { at: ['at', at], set: { size } }));

export const scenes = [
  ...sized('sheets-of-a-folder', '/home/mercy/empty'), ...sized('sheet-of-a-file', '/home/mercy/Downloads'),
  scene('home'), scene('home-girni', { pc: 'girni' }), scene('folder-long', { at: ['at', DEEP] }), scene('folder-many', { at: ['at', '/home/mercy/many'] }), scene('empty', { at: ['at', '/home/mercy/empty'] }),
  scene('loading', { acts: { 'files.list': never }, at: ['at', '/home/mercy'], wait: 700 }), scene('gone', { at: ['at', '/home/mercy/old'] }),
  scene('denied', { at: ['at', '/root'], acts: { 'files.list': refused('permission', 'No permission.') } }),
  scene('error', { at: ['at', '/home/mercy'], acts: { 'files.list': broken } }),
  scene('kept', { at: ['at', '/home/mercy/Documents'], acts: { 'files.read': { text: 'What he wrote while the file was changed on the PC.\n', size: 812, binary: false } }, then: async ({ page }) => click(page, 'Your text of 14:31, of notes.txt') }),
  scene('sizes-running', { acts: { 'files.du': { job: 'd' } }, topics: { jobs: { rows: [job('d', { kind: 'files.du', rows: SIZES })] } }, then: async ({ page }) => { await click(page, 'More about this folder'); await page.getByRole('dialog').getByRole('button', { name: 'Folder sizes' }).click(); await page.getByRole('button', { name: 'Stop counting' }).waitFor(); } }),
  scene('locked', { more: { unlocked: false } }), scene('offline', { wait: 3500, then: async ({ page, pcs }) => { await page.getByRole('list', { name: /^Files in/ }).waitFor(); pcs.mercy.online = false; pcs.mercy.drop(); } }),
  scene('windows', { at: ['at', 'C:\\Users\\x\\code'], more: { system: 'windows' }, acts: { 'files.places': { rows: [{ id: 'home', name: 'Home', path: 'C:\\Users\\x' }, { id: 'trash', name: 'Recycle Bin' }, { id: 'root', name: 'C:', path: 'C:\\' }] } } }),
  scene('root', { at: ['root', '/etc'] }), scene('root-ask', { then: async ({ page }) => { await click(page, '/ as root'); await page.getByRole('dialog').waitFor(); } }),
  scene('marked', { then: async ({ page }) => mark(page, 'report.pdf', 'photos', 'notes.txt') }),
  // On a computer the columns sort, and the sheet has no row for it.
  scene('sort', { set: { size: 'phone' }, then: async ({ page }) => { await click(page, 'More about this folder'); await page.getByRole('dialog').waitFor(); const sort = page.getByRole('dialog').getByRole('button', { name: /^Sort/ }); if (await sort.count()) await sort.click(); } }),
  scene('folder-more', { then: async ({ page }) => click(page, 'More about this folder') }), scene('folder-deep-more', { at: ['at', DEEP], then: async ({ page }) => click(page, 'More about this folder') }),
  scene('mkdir', { then: async ({ page }) => { await click(page, 'Add files or a folder'); await click(page, 'New folder'); } }), scene('clips', { pc: 'girni', at: ['at', '/home/mercy/NVR-Exports/Gate_5'] }),
  scene('actions-of-three', { then: async ({ page }) => more(page, 'report.pdf', 'photos', 'notes.txt') }), scene('actions-of-root', { at: ['root', '/etc'], acts: text, then: async ({ page }) => more(page, 'hosts.conf') }),
  scene('picture', { acts: { 'files.preview': { data_url: PAGE, pages: 12 } }, then: async ({ page }) => { await click(page, 'report.pdf'); await page.getByRole('img', { name: /page 1/ }).waitFor(); } }),
  scene('text', { acts: text, then: async ({ page }) => { await click(page, 'notes.txt'); await page.getByRole('log').waitFor(); await page.getByPlaceholder('Find in this text').fill('error'); await page.locator('mark[data-now]').waitFor(); } }),
  scene('no-preview', { acts: { 'files.read': { b64: 'AA', size: 9, binary: true }, 'files.preview': refused('none', 'There is no picture of this kind of file.') }, then: async ({ page }) => click(page, 'backup.tar.gz') }),
  scene('delete', { then: async ({ page }) => { await more(page, 'report.pdf', 'photos'); await click(page, 'Delete for good'); } }),
  scene('permissions', { then: async ({ page }) => { await more(page, 'photos'); await click(page, 'Permissions'); await page.getByLabel('As a number').waitFor(); await page.getByRole('switch', { name: 'Everything inside too' }).click(); } }),
  scene('owner', { at: ['root', '/etc'], then: async ({ page }) => { await more(page, 'ssh'); await click(page, 'Owner'); await page.getByRole('textbox', { name: 'Group' }).waitFor(); } }),
  scene('properties', { at: ['at', DEEP], then: async ({ page }) => { await more(page, LONG); await click(page, 'Properties'); await page.getByText('neither').or(page.getByText('read and change')).waitFor(); } }),
  scene('move', { then: async ({ page }) => { await more(page, 'report.pdf'); await click(page, 'Move'); await page.getByRole('dialog').getByRole('listitem').first().waitFor(); } }),
  scene('print', { then: async ({ page }) => { await more(page, 'report.pdf'); await click(page, 'Print'); } }),
  scene('find', { acts: { 'files.search': { job: 'j' } }, topics: { jobs: { rows: [job('j', { rows: FOUND })] } }, then: async ({ page }) => { await click(page, 'Search here'); await page.getByRole('searchbox').fill('guard'); await click(page, 'Start the search'); await page.getByText('3 so far').waitFor(); } }),
  scene('find-content', { acts: { 'files.search': { job: 'j' } }, topics: { jobs: { rows: [job('j', { state: 'done', line: 'The first 1000. Look for something longer to see fewer.', rows: LINES })] } }, then: async ({ page }) => {
    await click(page, 'Search here'); await page.getByRole('searchbox').fill('guard'); await page.getByRole('tab', { name: 'Content' }).click(); await click(page, 'Start the search'); await page.getByText(/^The first/).waitFor();
  } }),
  scene('find-nothing', { acts: { 'files.search': { job: 'j' } }, topics: { jobs: { rows: [job('j', { state: 'done' })] } }, then: async ({ page }) => { await click(page, 'Search here'); await page.getByRole('searchbox').fill('guard'); await click(page, 'Start the search'); await page.getByText('Nothing found.').waitFor(); } }),
  scene('sizes', { acts: { 'files.du': { job: 'd' } }, topics: { jobs: { rows: [job('d', { kind: 'files.du', state: 'done', rows: SIZES })] } }, then: async ({ page }) => { await click(page, 'More about this folder'); await page.getByRole('dialog').getByRole('button', { name: 'Folder sizes' }).click(); await page.getByText(/ in Home$/).waitFor(); } }),
  scene('trash', { at: ['trash'], acts: { 'files.trash_list': { rows: TRASHED } }, then: async ({ page }) => mark(page, 'notes.txt') }), scene('trash-empty', { at: ['trash'], acts: { 'files.trash_list': { rows: [] } } }),
  scene('trash-ask', { at: ['trash'], acts: { 'files.trash_list': { rows: TRASHED } }, then: async ({ page }) => { await click(page, 'Empty the trash'); await held(page).waitFor(); } }),
  scene('drives', { at: ['drives'] }), scene('drives-none', { at: ['drives'], topics: { drives: { rows: [] } } }),
  // Its "as root" is that of the home page, which is pressed there: only here the page itself opens the sheet.
  scene('drives-root', { at: ['drives'], whole: true, then: async ({ page }) => { await page.getByRole('button', { name: '/ as root' }).waitFor(); await keep(page, '/ as root', 'Close', 'Cancel'); } }),
  // What fails or keeps still, and both halves of a computer.
  scene('slow', { at: ['at', '/home/mercy'], acts: { 'files.list': never }, then: retry }), scene('places-error', { acts: { 'files.places': broken } }), scene('places-slow', { acts: { 'files.places': never }, then: retry }),
  scene('trouble', { then: async ({ page, pcs }) => { await page.getByRole('list', { name: /^Files in/ }).waitFor(); pcs.mercy.options.acts['files.list'] = broken; pcs.mercy.drop(); await again(page); } }),
  scene('trash-error', { at: ['trash'], acts: { 'files.trash_list': broken } }), scene('trash-slow', { at: ['trash'], acts: { 'files.trash_list': never }, whole: true, then: async (stage) => { await retry(stage); await keep(stage.page, 'Try again'); } }),
  scene('trash-old', { at: ['trash'], acts: { 'files.trash_list': { rows: TRASHED } }, then: async ({ page, pcs }) => { await page.getByRole('button', { name: 'Restore notes.txt' }).waitFor(); pcs.mercy.options.acts['files.trash_list'] = broken; await click(page, 'Restore notes.txt'); await again(page); } }),
  scene('side-by-side', { set: { size: 'desk' }, both: {}, then: async ({ page }) => page.getByRole('list', { name: /^Files in/ }).nth(1).waitFor() }),
  scene('side-by-side-error', { set: { size: 'desk' }, both: { acts: { 'files.list': broken } }, then: again }),
  scene('side-by-side-slow', { set: { size: 'desk' }, both: { acts: { 'files.list': never } }, then: retry }),
  ...behind,
  ...transferScenes({ scene, refused, LONG }),
];
export { hold, PLACES };
