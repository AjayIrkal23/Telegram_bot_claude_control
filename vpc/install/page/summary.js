// "This is what will be done." before [Install], and the page before [Remove].
import { post, Said } from './api.js';
import { actions, button, choice, h, say, words } from './dom.js';
import { runPage } from './run.js';

const PURGE = 'Also delete the address, PIN, paired devices, the log and the list of transfers.';
const WORDS = { update: 'Update', golive: 'Make it public', 'bot-back': 'Go back to your old bot' };   // else Install

const rows = (list) => h('ul', {}, ...list.map((one) => h('li', {}, one)));
const card = (group) => h('section', { class: 'card' }, h('h2', {}, group.title), rows(group.rows));

const small = (label, about, act) => h('button', { type: 'button', class: 'plain', 'aria-label': `${label} ${about}`,
  onclick: act }, label);

// What will be done about one thing, and the way to its question. A long list of names folds away behind its first
// sentence.
function line(group, change) {
  const [first, ...rest] = group.rows;
  if (!['Packages', 'Services'].includes(group.title) || !rest.length) {
    return h('section', { class: 'group' }, h('h2', {}, group.title),
      h('div', {}, ...group.rows.map((one) => h('p', {}, words(one)))), change ? small('Change', group.title, change) : null);
  }
  const names = h('p', { class: 'hint', hidden: true }, rest.join(', '));
  const show = small('Show', group.title, () => {
    names.hidden = !names.hidden;
    show.textContent = names.hidden ? 'Show' : 'Hide';
    show.setAttribute('aria-label', `${show.textContent} ${group.title}`);
    show.setAttribute('aria-expanded', String(!names.hidden));
  });
  show.setAttribute('aria-expanded', 'false');
  return h('section', { class: 'group' }, h('h2', {}, group.title), h('div', {}, h('p', {}, first), names), show);
}

let starting = false;                               // a second press must not ask for a second run

async function install(app, before) {
  if (starting) return;
  starting = true;
  // The window for the password may open behind this one, or the terminal asks for it.
  const said = document.getElementById('result');
  said.className = 'result';
  said.textContent = app.data.facts.terminal ? 'Type your password in the terminal window.'
    : 'Waiting for your password …';
  try {
    if (before) await before();
    await post('run');
  } catch (error) {
    app.fail(error);
    const main = document.querySelector('.actions > .main');
    if (main && error.code === 'password') main.textContent = 'Try again';       // adding-a-pc.md 6
    return;
  } finally {
    starting = false;
  }
  app.unhooked = '';                                // from here on the run says what was changed
  runPage(app, app.data.state.kind);
}

export async function summaryPage(app) {
  const shown = app.show('summary', 'This is what will be done.', [h('p', { class: 'hint' }, 'One moment …')]);
  const ids = app.data.questions.map((one) => one.id);
  const answers = Object.fromEntries(ids.filter((id) => id in app.values).map((id) => [id, app.values[id]]));
  const goTo = (id) => {
    app.at = ids.indexOf(id);
    app.route();
  };
  let plan;
  try {
    plan = await post('plan', { answers }, true);
  } catch (error) {
    if (error instanceof Said && ids.includes(error.code)) goTo(error.code);
    app.fail(error);
    if (app.alive(shown)) app.show('summary', 'This is what will be done.', [
      h('p', { id: 'result', class: 'result error', role: 'alert' }, error.message),
      actions(button('Back', () => back(app, ids)))]);
    return;
  }
  if (!app.alive(shown)) return;
  const updating = app.data.state.kind === 'update', stops = plan.stops || [];
  // --golive on a PC that is public already only brings the new bot back
  const back_again = app.data.state.kind === 'golive' && !app.data.installed?.staging;
  const word = back_again ? 'Switch to the new bot' : WORDS[app.data.state.kind] || 'Install';
  const news = updating && plan.changes.length
    ? h('section', { class: 'card' }, h('h2', {}, 'What is new'), rows(plan.changes)) : null;
  const pause = button('Wait', () => {
    pause.hidden = true;                            // it waits now; what is left is not to wait
    wait(app, turn).then(() => {
      pause.hidden = false;                         // only seen when it could not look
    });
  }, 'main');
  const turn = app.show('summary', 'This is what will be done.', [news,
    plan.groups.length ? h('div', { class: 'card' },
      ...plan.groups.map((group) => line(group, ids.includes(group.change) ? () => goTo(group.change) : null))) : null,
    ...(plan.notes || []).map((note) => h('p', { class: 'why' }, words(note))),
    stops.length ? h('p', { class: 'why' }, `These will stop: ${stops.join(', ')}.`) : null,
    h('p', { class: 'hint' }, 'Your PC asks for your password once.'),
    h('p', { id: 'result', class: 'result', role: 'status' }),
    actions(button('Back', () => back(app, ids)),
      stops.length ? pause : null,
      button(stops.length ? `${word} anyway` : word, () => install(app), stops.length ? '' : 'main'))]);
}

// adding-a-pc.md 4: looks again until nothing runs, then the page offers [Update]. It starts nothing by itself.
async function wait(app, turn) {
  document.getElementById('result').textContent = 'Waiting until they are done …';
  while (app.alive(turn)) {
    await new Promise((later) => setTimeout(later, 3000));
    if (!app.alive(turn)) return;
    try {
      if (!(await post('plan', { answers: {} })).stops?.length) break;
    } catch (error) {
      app.fail(error);
      return;
    }
  }
  if (app.alive(turn)) summaryPage(app);
}

function back(app, ids) {
  if (!ids.length) return app.leave();
  app.at = ids.length - 1;
  return app.route();
}

const HOLD = 'Hold the button for a second.';

// Held for a second. A screen reader presses without holding: then a second press counts.
function held(label, act) {
  let timer = null, pressed = false, armed = false;
  const made = button(label, null, 'danger');
  const down = () => {
    pressed = true;
    clearTimeout(timer);
    timer = setTimeout(() => {
      timer = null;
      act();
    }, 1000);
  };
  const up = () => {
    if (timer) say(document.getElementById('result'), HOLD);               // let go too early: nothing was done
    clearTimeout(timer);
    timer = null;
  };
  made.addEventListener('pointerdown', down);
  for (const type of ['pointerup', 'pointerleave', 'pointercancel']) made.addEventListener(type, up);
  made.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    event.preventDefault();
    if (!event.repeat) down();
  });
  made.addEventListener('keyup', (event) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      up();
    }
  });
  made.addEventListener('click', () => {
    if (pressed) {
      pressed = false;
      return;
    }
    if (armed) act();
    armed = true;
    made.textContent = `${label}: press again`;
  });
  return made;
}

export async function removalPage(app, purge = false, unticked = new Set()) {
  let plan;
  try {
    plan = await post('plan', { answers: {} });
  } catch (error) {
    app.fail(error);
    return;
  }
  const name = app.data.installed?.name || 'this PC';
  const keep = plan.packages.map((one) => {
    const box = choice('checkbox', 'package', one, '', !unticked.has(one), () => {
      if (box.input.checked) unticked.delete(one);
      else unticked.add(one);
    });
    return box;
  });
  const all = choice('checkbox', 'purge', PURGE, '', purge, async () => {
    try {
      app.data = await post('choose', { what: 'remove', purge: all.input.checked });
    } catch (error) {
      app.fail(error);
      return;
    }
    removalPage(app, all.input.checked, unticked);
  });
  const remove = () => install(app, plan.packages.length
    ? () => post('plan', { answers: { packages: plan.packages.filter((one) => !unticked.has(one)) } }) : null);
  app.show('remove', `Remove Docketrun Assist from ${name}?`, [
    ...plan.groups.map(card),
    keep.length ? h('fieldset', { class: 'card' }, h('legend', {}, 'Packages that came with it; they go too'), ...keep)
      : null,
    all,
    ...(plan.notes || []).map((note) => h('p', { class: 'why' }, words(note))),
    h('p', { class: 'hint' }, `${HOLD} Your PC asks for your password once.`),
    h('p', { id: 'result', class: 'result', role: 'status' }),
    actions(button('Back', () => app.leave()), held('Remove', remove))]);
}
