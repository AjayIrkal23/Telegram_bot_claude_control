// The terminals in every state. The scenes of src/areas/terminal/scenes.mjs show them, and play the PC's side of /ws/term there.
import { go } from '../../src/areas/terminal/scenes.mjs';
import { finger } from './login.mjs';

const FILE = { path: '/home/mercy/CODE_FILES/face_detect/src/app.ts', type: 'file', size: 18432 };

/** What a PC answers to the actions that no scene of the area has an answer for: a press leads further than the scene does. */
export const answers = {
  'term.new': { id: 't00000009' }, 'term.root.new': { id: 't00000009' }, 'term.close': {}, 'term.root.close': {}, 'term.rename': {}, 'term.root.rename': {},
  'term.paste': {}, 'term.root.paste': {}, 'vpc.prefs.set': {}, 'rfiles.stat': FILE,
  // "Show in Files" leads to the page of the files.
  'files.places': { rows: [{ id: 'home', name: 'Home', path: '/home/mercy' }] },
  'files.list': ({ path }) => ({ path, parent: null, entries: [], total: 0, page_size: 100 }),
};

const risen = async (page) => { await page.getByRole('dialog').first().waitFor(); await page.waitForTimeout(400); };
const button = (page, name) => page.getByRole('button', { name, exact: true });

export function states(from) {
  /** A scene of the area that goes on from where it stands. `acts`: what mercy answers there instead. */
  const further = (name, then, acts) => {
    const base = from(name);
    const mercy = base.set.pcs.mercy;
    const set = { ...base.set, pcs: { ...base.set.pcs, mercy: { ...mercy, acts: { ...mercy.acts, ...acts } } } };
    return Object.assign(async (page, world) => { await base(page, world); await then?.(page); }, { set });
  };
  const more = async (page) => { await button(page, 'More').first().click(); await risen(page); };
  /** With the fingerprint on, the hold alone answers the question of root: then a press can send it. A phone only has one. */
  const byFinger = (id, topics) => {
    const base = from('list-locked');
    const mercy = { ...base.set.pcs.mercy, ...(topics ? { topics } : {}) };
    return Object.assign(async (page, world) => {
      await base(page, world);
      await finger(page);
      if (!id) return;
      await go(page, ['mercy', 'terminal', id]);
      await page.locator('.xterm-screen').first().waitFor({ state: 'attached' });
      await page.waitForTimeout(400);
    }, { set: { ...base.set, size: 'phone', pcs: { ...base.set.pcs, mercy } }, again: true });
  };
  return {
    'terminal:filled': from('list'),
    'terminal:loading': from('list-loading'),
    'terminal:empty': from('list-empty'),
    'terminal:error': from('list-error'),
    'terminal:offline': from('list-offline'),
    'terminal:locked': from('list-locked'),
    'terminal:shared': from('list-girni'),
    'terminal:no-desktop': from('list-server'),
    // What a sheet or a moment shows that no scene stops at.
    // Without terminals: everything of the list is pressed again in this state, and two buttons are all it needs.
    'terminal:finger': byFinger(null, { terms: { rows: [] } }),
    'terminal:finger-root': byFinger('t00000002'),
    'terminal:claude-more': further('claude-phone', more),
    'terminal:ended-more': further('ended', more),
    'terminal:command-picked': further('commands', async (page) => { await page.getByRole('dialog').getByText('df -h').first().click(); }),
    'terminal:history-error': further('shell', async (page) => {
      await button(page, 'History').first().click();
      await button(page, 'Try again').waitFor();
    }, { 'term.history': () => { throw { code: 'failed', msg: 'The history could not be read on mercy.', extra: {} }; } }),
    'terminal:choose-new': further('desk-choose', async (page) => { await button(page, 'New terminal').last().click(); await risen(page); }),
    'terminal:locked-closed': further('locked', async (page) => { await risen(page); await page.keyboard.press('Escape'); await button(page, 'Unlock mercy').first().waitFor(); }),
    // The way to try again comes only after ten seconds without an answer.
    'terminal:attaching': further('shell', async (page) => { await button(page, 'Try again').waitFor({ timeout: 15_000 }); }, { 'term.attach': () => new Promise(() => {}) }),
    'terminal:line-typed': Object.assign(further('line-of-many'), { again: true }),
  };
}
