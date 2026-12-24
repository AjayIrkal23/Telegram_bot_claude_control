// Every page and state of the editor for fit.mjs and look.mjs, with a disk that compares and refuses like the PC.
import { createHash } from 'node:crypto';
import { VpcError } from '../../core/net/error.ts';
import { pc as shell, SHELL } from '../terminal/scenes.mjs';
import { AT, FakeDisk, files, GIT, HITS, list, LONG, OLD_APP, PROJECT, TERMS } from './testing/project.ts';

const sha = (text) => createHash('sha256').update(text).digest('hex');
const HOME = '/home/mercy';
const at = (name) => `${PROJECT.root}/${name}`;
const button = (page, name) => page.getByRole('button', { name, exact: true });
const never = () => new Promise(() => {});
const refused = (reason, msg, extra = {}) => () => { throw new VpcError(reason === 'gone' ? 'not_found' : 'refused', msg, { reason, ...extra }); };
const job = (more) => ({ id: 'j1', title: 'Search', kind: 'code.search', state: 'done', progress: 1, line: '1,284 files searched', started: 1, root: false, rows: [], ...more });

/** What a PC with this project answers. `disk` is there for whoever wants to be Claude. */
export function pcOf({ acts = {}, topics = {}, disk = new FakeDisk(files()), git = GIT, ...more } = {}) {
  const known = new Set(disk.files.keys());
  return {
    disk,
    topics: {
      git, terms: { rows: TERMS }, claude: { rows: [{ key: '0123456789', label: 'face_detect', folder: PROJECT.root, dead: false }] }, jobs: { rows: [] },
      code_files: () => { [...disk.files.keys()].forEach((path) => known.add(path)); return { rows: [...known].map((path) => (disk.files.has(path) ? { path, sha256: sha(disk.text(path)), size: 1, mtime: 1 } : { path, gone: true })) }; },
      ...topics,
    },
    acts: {
      'code.open': ({ path }) => disk.open(path), 'code.save': ({ path, text, sha256 }) => disk.save(path, text, sha256), 'files.list': list, 'code.names': { names: [...disk.files.keys()].map((path) => path.slice(PROJECT.root.length + 1)), more: false },
      'code.diff': ({ path }) => ({ old: path === AT ? OLD_APP : null, new: disk.text(path) ?? null }), 'code.search': { job: 'j1' }, 'job.cancel': true, 'term.attach': { ticket: 'T' }, 'term.new': { id: 't00000009' },
      'term.folders': { home: HOME, recent: [PROJECT.root], projects: ['agentic-mercy', 'face_detect', 'PPL_COUNT', 'rokotoko', 'SLR_VIDEOS', 'TokenEconomizer'].map((name) => ({ name, path: `${HOME}/CODE_FILES/${name}` })) },
      ...acts,
    },
    ...more,
  };
}

/** `path`: what the address names. `kept`: what this device remembers. `then` clicks on from there. */
const scene = (name, { path = AT, rest = [], kept, then, wait, pc = 'mercy', set = {}, ...answers } = {}) => ({
  name, wait,
  set: {
    door: 'tg', path: [pc, 'files', 'code', ...(path ? [path, ...rest] : [])], ...set,
    ...(kept ? { init: `if (!localStorage.getItem('vpc-code:${pc}')) localStorage.setItem('vpc-code:${pc}', ${JSON.stringify(JSON.stringify(kept))});` } : {}),
    get pcs() { return { [pc]: pcOf(answers) }; },
  },
  do: async (stage) => { await shell(stage.page, { shows: SHELL }); await then?.(stage); },
});
export const editor = (page) => page.locator('.cm-content').first();
const type = async (page, text) => { await editor(page).click(); await page.keyboard.type(text); };
/** The files, search and changes: beside the text, or in their sheet. */
const side = async (page, view) => {
  if (!await page.getByRole('tab', { name: 'Search', exact: true }).first().isVisible()) await page.getByRole('button', { name: /^Files$|files, search and changes|^Files, search/i }).first().click();
  if (view) await page.getByRole('tab', { name: view }).first().click();
};
const search = async (page, text) => { await side(page, 'Search'); await page.getByLabel(`Search in ${PROJECT.name}`).fill(text); await button(page, 'Search').last().click(); };
const claude = (pcs, text, path = AT) => pcs.mercy.options.disk.write(path, text);
const more = async (page) => { await button(page, 'More').first().click(); await page.getByRole('dialog').waitFor(); };
/** 15 minutes without a touch; he does not unlock at once. */
export const locks = async (page, pcs) => { pcs.mercy.lock('idle'); const close = page.locator('dialog[open]').getByRole('button', { name: 'Close' }); await close.click(); await close.waitFor({ state: 'detached' }); };
const phone = { size: 'phone' };
const desk = { size: 'desk', door: 'web' };
const changed = async ({ page, pcs }) => { await editor(page).waitFor(); await type(page, '// mine\n'); claude(pcs, `// by Claude\n${files()[AT]}`); await page.getByText(/was changed on mercy/).waitFor(); };
const MANY = Array.from({ length: 12 }, (_, i) => ({ path: at(i ? `src/part_${i}/index.ts` : 'src/app.ts'), line: 1 }));

export const scenes = [
  scene('file'), scene('file-line', { rest: ['27'] }),
  scene('unsaved', { then: async ({ page }) => { await editor(page).waitFor(); await type(page, 'const x = 1;'); } }),
  scene('tree', { then: async ({ page }) => { await editor(page).waitFor(); await side(page, 'Files'); await page.getByRole('treeitem', { name: 'guard.py' }).or(page.getByTitle(/^guard\.py/)).first().waitFor(); } }),
  scene('tree-entry', { then: async ({ page }) => { await editor(page).waitFor(); await side(page, 'Files'); await page.getByTitle(/^guard\.py/).first().click({ button: 'right' }); await page.getByText('Move to the trash').waitFor(); } }),
  scene('new-file', { set: phone, then: async ({ page }) => { await editor(page).waitFor(); await side(page, 'Files'); await button(page, `More for ${PROJECT.name}`).click(); await page.getByText('New file here').click(); await page.getByLabel(/^Name, in/).fill('second_camera.py'); } }),
  scene('changed-on-the-pc', { then: changed }),
  scene('compare', { then: async (stage) => { await changed(stage); await button(stage.page, 'Compare').click(); await stage.page.getByText(/green is yours/).waitFor(); } }),
  scene('gone', { then: async ({ page, pcs }) => { await editor(page).waitFor(); pcs.mercy.options.disk.files.delete(AT); await page.getByText('app.ts is gone on mercy.').waitFor(); } }),
  scene('close', { then: async ({ page }) => {
    await editor(page).waitFor(); await type(page, 'x');
    if (!await page.getByRole('button', { name: 'Close app.ts' }).first().isVisible()) await page.getByRole('button', { name: /files, search and changes$/ }).click();
    await page.getByRole('button', { name: 'Close app.ts' }).first().click(); await page.getByText('app.ts is not saved').waitFor();
  } }),
  scene('changes', { then: async ({ page }) => { await editor(page).waitFor(); await side(page, /^Changes/); await page.getByText('Staged', { exact: true }).waitFor(); } }),
  scene('difference', { then: async ({ page }) => { await editor(page).waitFor(); await side(page, /^Changes/); await page.getByRole('option', { name: /app\.ts/ }).click(); await page.locator('.cm-deletedChunk, .cm-mergeView').first().waitFor(); } }),
  scene('search', { topics: { jobs: { rows: [job({ rows: HITS })] } }, then: async ({ page }) => { await editor(page).waitFor(); await search(page, 'guard'); await page.getByText('Face guard').waitFor(); } }),
  scene('search-running', { topics: { jobs: { rows: [job({ rows: HITS.slice(0, 2), state: 'running', line: '' })] } }, then: async ({ page }) => { await editor(page).waitFor(); await search(page, 'guard'); await page.getByText('so far').waitFor(); } }),
  scene('search-none', { topics: { jobs: { rows: [job({})] } }, then: async ({ page }) => { await editor(page).waitFor(); await search(page, 'a_word_that_is_nowhere_in_this_project_and_that_is_longer_than_a_phone'); await page.getByText(/is in no file/).waitFor(); } }),
  scene('search-wrong', { acts: { 'code.search': () => { throw new VpcError('bad_args', 'This expression does not work: missing ), unterminated subpattern at position 0'); } }, then: async ({ page }) => { await editor(page).waitFor(); await search(page, '(a'); await page.getByText(/does not work/).waitFor(); } }),
  scene('find', { then: async ({ page }) => { await editor(page).waitFor(); await page.getByRole('button', { name: /^Find in this file/ }).click(); await page.getByLabel('Find', { exact: true }).fill('state'); await button(page, 'Replace and more').click(); } }),
  scene('find-file', { then: async ({ page }) => { await editor(page).waitFor(); await page.keyboard.press('Control+p'); await page.getByPlaceholder(/A part of the name/).fill('gua'); await page.getByRole('option').first().waitFor(); } }),
  scene('line', { then: async ({ page }) => { await editor(page).waitFor(); await page.keyboard.press('Control+g'); await page.getByLabel(/^Line, 1 to/).fill('27'); } }),
  scene('more', { then: async ({ page }) => { await editor(page).waitFor(); await more(page); } }),
  scene('keys', { set: desk, then: async ({ page }) => { await editor(page).waitFor(); await more(page); await page.getByRole('button', { name: 'Keys' }).click(); } }),
  scene('no-git', { git: { root: null, why: 'none' }, disk: Object.assign(new FakeDisk(files()), { project: { ...PROJECT, git: false } }), then: async ({ page }) => { await editor(page).waitFor(); await side(page); } }),
  scene('not-yours', { git: { root: null, why: 'not_yours' }, then: async ({ page }) => { await editor(page).waitFor(); await side(page, /^Changes/); await page.getByText(/belongs to somebody else/).waitFor(); } }),
  scene('secret', { path: at('.env'), get disk() { const disk = new FakeDisk(files()); disk.write(at('.env'), files()[at('.env')], { secret: true }); return disk; }, then: async ({ page }) => { await editor(page).waitFor(); await type(page, 'A=1\n'); await page.getByText(/No draft/).waitFor(); } }),
  scene('too-large', { acts: { 'code.open': refused('large', 'The editor takes up to 2 MB.', { size: 14_680_064 }) }, path: at('models/data.json') }),
  scene('no-text', { acts: { 'code.open': refused('binary', 'That is not text.') }, path: at('models/face.onnx') }),
  scene('not-allowed', { acts: { 'code.open': refused('permission', 'No permission.') }, path: '/etc/shadow' }),
  scene('not-there', { acts: { 'code.open': refused('gone', 'It is not there any more.') } }),
  scene('loading', { acts: { 'code.open': never }, wait: 700 }),
  scene('offline', { wait: 1500, then: async ({ page, pcs }) => { await editor(page).waitFor(); pcs.mercy.online = false; pcs.mercy.drop(); await page.waitForTimeout(200); await type(page, 'x'); } }),
  scene('locked', { unlocked: false }),
  scene('locked-at-work', { then: async ({ page, pcs }) => { await editor(page).waitFor(); await type(page, 'const x = 1;'); await locks(page, pcs); await page.getByText(/What you have not saved stays here/).waitFor(); } }),
  scene('locked-secret', { path: at('.env'), get disk() { const disk = new FakeDisk(files()); disk.write(at('.env'), files()[at('.env')], { secret: true }); return disk; }, then: async ({ page, pcs }) => { await editor(page).waitFor(); await type(page, 'A=1\n'); await locks(page, pcs); await page.getByText(/There is no draft of it/).waitFor(); } }),
  scene('as-root', { path: '/etc/nginx/nginx.conf', rest: ['', 'root'], acts: { 'rfiles.read': { text: 'user www-data;\nworker_processes auto;\n', size: 40, binary: false, sha256: 'a'.repeat(64) }, 'rfiles.stat': { mtime: 1_766_480_000 } }, then: async ({ page }) => { await editor(page).waitFor(); } }),
  scene('terminal', { kept: { terminal: true }, then: async ({ page }) => {
    await editor(page).waitFor();
    const alone = page.getByRole('tab', { name: 'Terminal', exact: true });                // on a phone it stands in the place of the text
    if (await alone.count()) await alone.click();
    await page.locator('.xterm-screen').first().waitFor(); await page.waitForTimeout(300);
  } }),
  scene('terminal-beside', { set: desk, kept: { terminal: true, way: 'beside', part: 0.45 }, then: async ({ page }) => { await page.locator('.xterm-screen').first().waitFor(); await page.waitForTimeout(300); } }),
  scene('two-files', { set: desk, then: async ({ page }) => { await editor(page).waitFor(); await side(page, 'Files'); await page.getByTitle(/^guard\.py/).first().click({ button: 'right' }); await page.getByText('Open beside').click(); await page.locator('.cm-content').nth(1).waitFor(); } }),
  scene('many-tabs', { path: '', kept: { files: MANY, active: AT, project: PROJECT }, then: async ({ page }) => { await editor(page).waitFor(); } }),
  scene('long-name', { path: at(`src/${LONG}`), then: async ({ page }) => { await editor(page).waitFor(); } }),
  scene('start', { path: '', kept: { recent: [PROJECT, { root: `${HOME}/CODE_FILES/DOCKETRUN_NVR_LAUNCHER/services/recording/migrations-to-the-new-database`, name: 'migrations-to-the-new-database', git: false }] }, then: async ({ page }) => { await page.getByText('Open last').waitFor(); } }),
  scene('project-empty', { path: PROJECT.root, then: async ({ page }) => { await page.getByText(/is open\.$/).waitFor(); } }),
  scene('windows', { path: 'C:\\Users\\x\\code\\app.ts', system: 'windows', get disk() {
    const disk = new FakeDisk({ 'C:\\Users\\x\\code\\app.ts': files()[AT] });
    disk.project = { root: 'C:\\Users\\x\\code', name: 'code', git: true };
    return disk;
  }, git: { ...GIT, root: 'C:\\Users\\x\\code' }, then: async ({ page }) => { await editor(page).waitFor(); } }),
];
