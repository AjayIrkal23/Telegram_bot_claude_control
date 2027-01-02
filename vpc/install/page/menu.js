// The first page: of a new PC, of one that is set up, and of one whose setup was broken off.
import { actions, button, h } from './dom.js';

export function startPage(app) {
  const { facts } = app.data;
  const nodes = [
    h('p', { class: 'lead' }, 'It lets you use this PC from your phone or any browser: screen, terminal, files, '
      + 'settings, and your Claude sessions in Telegram.'),
    h('p', { class: 'hint' }, facts.line),
    facts.keeps ? h('p', {}, facts.keeps) : null,
  ];
  if (facts.refused) {
    app.show('refused', 'Set up Docketrun Assist on this PC', [...nodes, h('p', { class: 'why' }, facts.refused),
      actions(button('Close', () => app.end(), 'main'))]);
    return;
  }
  app.show('start', 'Set up Docketrun Assist on this PC', [...nodes,
    h('p', {}, 'Nothing is changed before you press Install.'),
    actions(button('Start', () => {
      app.started = true;
      app.at = 0;
      app.route();
    }, 'main'))]);
}

export function menuPage(app) {
  const { installed } = app.data;
  const [name, ...rest] = installed.line.split(' · ');
  const rows = installed.menu.map((row) => h('button', { type: 'button', onclick: () => app.choose(row.what) },
    row.title, row.text ? h('span', { class: 'hint' }, row.text) : null));
  const about = rest.join(' · ');
  app.show('menu', name, [h('p', { class: 'hint' }, `${about.slice(0, 1).toUpperCase()}${about.slice(1)}`),
    h('div', { class: 'menu' }, ...rows), actions(button('Close', () => app.end()))]);
}

export function brokenPage(app) {
  const { state } = app.data;
  const removing = state.kind === 'remove', back = state.direction === 'back';
  const what = `The ${removing ? 'removal' : 'setup'} was broken off at step ${state.step} of ${state.of}, `
    + `'${state.say}'.`;
  const buttons = removing ? [button('Finish removing', () => app.choose('resume'), 'main')]
    : back ? [button('Finish putting back', () => app.choose('resume'), 'main')]
      : [button('Put everything back', () => app.choose('back')), button('Go on', () => app.choose('resume'), 'main')];
  app.show('broken', what, [actions(...buttons)]);
}
