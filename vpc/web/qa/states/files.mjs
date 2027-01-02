// The Files page in every state that can be. A scene of src/areas/files/scenes.mjs stands where one shows the state already.
export function states(from) {
  const full = from('home');
  return {
    'files:filled': full,
    'files:loading': from('loading'),
    'files:empty': from('empty'),
    'files:error': from('error'),
    'files:offline': from('offline'),
    'files:locked': from('locked'),
    'files:shared': from('home-girni'),
    // What the Files page offers does not depend on a desktop, but for "Open on {pc}" in the sheet of a file.
    'files:no-desktop': Object.assign(async () => {}, {
      set: { door: 'tg', path: ['mercy', 'files'], pcs: { mercy: { ...full.set.pcs.mercy, caps: { desktop: false } } } }, wait: 600,
    }),
  };
}

/** A press may lead to the page of another area, which asks for more than a scene of the files gives. */
export const answers = {
  // "Open as a project" and "Edit" lead to the editor, which the files only hand over to.
  'code.open': ({ path }) => ({ path, dir: true, project: { root: path, name: path.split('/').at(-1), git: false } }),
  'code.names': { names: [], more: false },
  'claude.projects': { root: '/home/mercy', names: [] },
};
