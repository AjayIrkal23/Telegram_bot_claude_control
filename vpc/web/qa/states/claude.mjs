// Claude and the two logins in every state. A scene of src/areas/claude/scenes.mjs stands where one shows the state already;
// the names of the PCs are those of the stage.
import { pcOf } from '../../src/areas/code/scenes.mjs';

const ACCOUNT = { claude: 'ajay@docketrun.example (Max)', github: 'ajay' };

/**
 * What the PC answers to an action that a scene of the area has no answer for: the press of a row may lead further,
 * and [Code] leads into the editor, which needs the answers of a PC with a project.
 */
export const answers = { ...pcOf().acts, 'claude.account': ACCOUNT, 'claude.clear': true, 'claude.stop_older': { job: 'j2' } };

const offline = async (page, { pcs }) => {
  await page.waitForTimeout(500);
  for (const fake of Object.values(pcs)) { fake.online = false; fake.drop(); }
};

export function states(from) {
  const list = from('list');
  const open = (pc, place, more = {}, then = async () => {}, wait = 600) => Object.assign((...args) => then(...args), {
    set: { door: 'tg', path: [pc, 'settings', 'claude', ...(place ? [place] : [])], pcs: { [pc]: { ...list.set.pcs.mercy, ...more, acts: { ...list.set.pcs.mercy.acts, ...more.acts } } } },
    wait,
  });
  const answersWith = (value) => ({ acts: { 'claude.account': value } });
  return {
    'claude:filled': list,
    'claude:loading': from('list-loading'),
    'claude:empty': from('list-empty'),
    'claude:error': from('list-error'),
    'claude:offline': from('list-offline'),
    'claude:locked': from('list-locked'),
    'claude:shared': from('list-girni-long'),
    'claude:no-desktop': open('mercy', undefined, { caps: { desktop: false, gnome: false } }),
    'github:filled': open('mercy', 'github', answersWith(ACCOUNT)),
    'github:loading': open('mercy', 'github', answersWith(() => new Promise(() => {}))),
    'github:empty': open('mercy', 'github', answersWith({ claude: ACCOUNT.claude, github: '' })),
    'github:error': open('mercy', 'github', answersWith(() => { throw { code: 'timeout', msg: 'GitHub did not answer within 20 s.' }; })),
    'github:offline': open('mercy', 'github', answersWith(ACCOUNT), offline, 800),
    'github:locked': open('mercy', 'github', { unlocked: false }),
    'github:shared': from('github-code'),
    'github:no-desktop': open('mercy', 'github', { caps: { desktop: false, gnome: false }, acts: { 'claude.account': ACCOUNT } }),
  };
}
