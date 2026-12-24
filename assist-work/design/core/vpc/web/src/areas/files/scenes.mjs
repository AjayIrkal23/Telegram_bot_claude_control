// Every page and state of the files for fit.mjs and look.mjs, with a disk that answers like the PC.
import { hold } from '../../../scripts/scenes.mjs';
import { VpcError } from '../../core/net/error.ts';
import { diskOf, entry, HOME, PLACES } from './testing/disk.ts';

const LONG = 'A report about the migration of the recording server to the new database with all attachments and a name that no phone can show in one line (final, really final).pdf';
const DEEP = '/home/mercy/CODE_FILES/DOCKETRUN_NVR_LAUNCHER/services/recording/migrations/2025-12-23-new-database';
const CODE = ['agentic-mercy', 'face_detect', 'PPL_COUNT', 'rokotoko', 'SLR_VIDEOS', 'TokenEconomizer'];
const FOLDERS = {
  '/home/mercy': [...HOME, entry('Documents'), entry('Pictures'), entry('Videos'), entry('invoice-2025-12.pdf', { size: 88_120 }), entry('backup.tar.gz', { size: 6_420_000_000 }), entry('todo.md', { size: 1204 })],
  '/home/mercy/CODE_FILES': CODE.map((name) => entry(name)), '/home/mercy/Downloads': [entry('report.pdf')], '/home/mercy/empty': [],
  '/home/mercy/many': Array.from({ length: 20_000 }, (_, i) => entry(`camera-2025-12-23-${String(i).padStart(5, '0')}.jpg`, { size: 184_000 + i })),
  [DEEP]: [entry(`${LONG.slice(0, -4)}`, { type: 'dir' }), entry(LONG, { size: 1_234_567_890 }), entry('a_name_without_any_space_that_is_longer_than_every_phone_that_he_has_ever_had.json')],
  '/etc': [entry('ssh', { owner: 'root' }), entry('nginx', { owner: 'root' }), entry('hosts.conf', { owner: 'root', size: 312 }), entry('fstab.txt', { owner: 'root', size: 902 })],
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
/** The queue of uploads lives in the page: here the door takes the first bytes and then keeps still. */
const upload = async (page, files, answer) => {
  await page.route('**/up/**', (route) => (answer ? route.fulfill({ status: 200, contentType: 'application/json', headers: { 'Access-Control-Allow-Origin': '*' }, body: JSON.stringify(answer) }) : undefined));
  await page.locator('input[type=file]').setInputFiles(files.map((name) => ({ name, mimeType: 'application/octet-stream', buffer: Buffer.alloc(300_000, 1) })));
};

/** `at`: the folder on view, as the rest of the path. */
const scene = (name, { at = [], acts = {}, topics = {}, then, wait, pc = 'mercy', more: over = {}, set = {} } = {}) => ({
  name, wait,
  set: { door: 'tg', path: [pc, 'files', ...at], ...set, get pcs() {
    const { answer } = diskOf(FOLDERS, acts);
    const ids = ['files.places', 'files.list', 'files.stat', 'files.read', 'files.preview', 'files.search', 'files.du', 'files.trash_list', 'files.upload', 'rfiles.list', 'rfiles.stat', 'rfiles.read'];
    return { [pc]: { topics: { printers: { rows: PRINTERS }, drives: { rows: DRIVES }, ...topics }, acts: Object.fromEntries(ids.map((id) => [id, (args) => answer(id, args)])), ...over } };
  } },
  do: async (stage) => { await then?.(stage); },
});
const text = { 'files.read': { text: TEXT, size: 1_900_000, binary: false }, 'rfiles.read': { text: TEXT.slice(0, 4000), size: 4000, binary: false } };
const never = () => new Promise(() => {});

export const scenes = [
  scene('home'), scene('home-girni', { pc: 'girni' }), scene('folder-long', { at: ['at', DEEP] }), scene('folder-many', { at: ['at', '/home/mercy/many'] }), scene('empty', { at: ['at', '/home/mercy/empty'] }),
  scene('loading', { acts: { 'files.list': never }, at: ['at', '/home/mercy'], wait: 700 }), scene('gone', { at: ['at', '/home/mercy/old'] }),
  scene('denied', { at: ['at', '/root'], acts: { 'files.list': refused('permission', 'No permission.') } }),
  scene('error', { at: ['at', '/home/mercy'], acts: { 'files.list': () => { throw new VpcError('failed', 'The disk answers with an error.'); } } }),
  scene('locked', { more: { unlocked: false } }), scene('offline', { wait: 1800, then: async ({ page, pcs }) => { await page.getByRole('list', { name: /^Files in/ }).waitFor(); pcs.mercy.online = false; pcs.mercy.drop(); } }),
  scene('windows', { at: ['at', 'C:\\Users\\x\\code'], more: { system: 'windows' }, acts: { 'files.places': { rows: [{ id: 'home', name: 'Home', path: 'C:\\Users\\x' }, { id: 'trash', name: 'Recycle Bin' }, { id: 'root', name: 'C:', path: 'C:\\' }] } } }),
  scene('root', { at: ['root', '/etc'] }), scene('root-ask', { then: async ({ page }) => { await click(page, '/ as root'); await page.getByRole('dialog').waitFor(); } }),
  scene('marked', { then: async ({ page }) => mark(page, 'report.pdf', 'photos', 'notes.txt') }), scene('sort', { set: { size: 'phone' }, then: async ({ page }) => click(page, 'Sort') }),
  scene('folder-more', { then: async ({ page }) => click(page, 'More about this folder') }), scene('mkdir', { then: async ({ page }) => click(page, 'New folder') }),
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
  scene('sizes', { acts: { 'files.du': { job: 'd' } }, topics: { jobs: { rows: [job('d', { kind: 'files.du', state: 'done', rows: SIZES })] } }, then: async ({ page }) => { await click(page, 'More about this folder'); await page.getByRole('dialog').getByRole('button', { name: 'Folder sizes' }).click(); await page.getByText(/ in mercy$/).waitFor(); } }),
  scene('upload', { acts: { 'files.upload': { url: '/up/T', offset: 120_000 } }, then: async ({ page }) => { await page.getByRole('button', { name: 'Upload' }).waitFor(); await upload(page, [LONG, 'b.txt']); await page.getByText('and 1 more').waitFor(); } }),
  scene('upload-list', { acts: { 'files.upload': { url: '/up/T', offset: 120_000 } }, then: async ({ page }) => { await page.getByRole('button', { name: 'Upload' }).waitFor(); await upload(page, [LONG, 'b.txt', 'c.zip']); await page.getByText('and 2 more').click(); } }),
  scene('upload-taken', { acts: { 'files.upload': refused('exists', 'There is already something with that name.') }, then: async ({ page }) => { await page.getByRole('button', { name: 'Upload' }).waitFor(); await upload(page, [LONG, 'b.txt']); await page.getByRole('button', { name: 'Keep both' }).waitFor(); } }),
  scene('trash', { at: ['trash'], acts: { 'files.trash_list': { rows: TRASHED } }, then: async ({ page }) => mark(page, 'notes.txt') }), scene('trash-empty', { at: ['trash'], acts: { 'files.trash_list': { rows: [] } } }),
  scene('trash-ask', { at: ['trash'], acts: { 'files.trash_list': { rows: TRASHED } }, then: async ({ page }) => { await click(page, 'Empty the trash'); await page.getByRole('button', { name: 'Hold to confirm' }).waitFor(); } }),
  scene('drives', { at: ['drives'] }), scene('drives-none', { at: ['drives'], topics: { drives: { rows: [] } } }),
];
export { hold, PLACES };
