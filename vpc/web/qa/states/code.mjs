// The editor in every state. A scene of src/areas/code/scenes.mjs stands where one shows the state already; the names of the PCs
// are those of the stage.
import { pcOf } from '../../src/areas/code/scenes.mjs';
import { PLACES } from '../../src/areas/files/scenes.mjs';

/** What the PC answers to an action that a scene of the area has no answer for: a press may lead further. */
export const answers = {
  'files.mkdir': true, 'files.rename': true, 'files.trash': true, 'job.cancel': true, 'term.history': { text: '' }, 'term.paste': true, 'term.rename': true,
  'term.close': true, 'files.read': { text: 'first lines of a large file\n', size: 14_680_064, binary: false }, 'files.stat': { mtime: 1_766_480_000 },
  'files.places': { rows: PLACES }, 'files.download': { url: '/dl/T', name: 'x', id: 'd' },          // [Show in Files] and [Download] lead into Files
};

export function states(from) {
  const file = from('file');
  const on = (pc, more, then = async () => {}, wait = 600) => Object.assign((...args) => then(...args), {
    set: { door: 'tg', path: [pc, 'files', 'code', ...file.set.path.slice(3)], pcs: { [pc]: { ...pcOf({ anew: true }), ...more } } }, wait,
  });
  return {
    'files/code:filled': file,
    'files/code:loading': from('loading'),
    'files/code:empty': from('project-empty'),
    'files/code:error': from('not-there'),
    'files/code:offline': from('offline'),
    'files/code:locked': from('locked'),
    'files/code:shared': on('girni', {}),
    'files/code:no-desktop': on('mercy', { caps: { desktop: false, gnome: false } }),
  };
}
