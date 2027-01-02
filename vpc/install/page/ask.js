// The frame of one question: its title, Back and Next, and the check of what he put in (contracts 28.3). Next is never
// grey; pressed too early it goes to what is missing.
import { post } from './api.js';
import { actions, button, h, say } from './dom.js';
import { folders, from_shared, invite, name, shared } from './kinds.js';
import { owner } from './owner.js';
import { login, pin } from './secrets.js';
import { bot, server } from './server.js';

const KINDS = { invite, name, shared, from_shared, server, bot, owner, folders, pin, login };
const SECRET = new Set(['invite', 'server', 'bot', 'pin', 'login']);
const TITLES = { invite: 'Do you have an invitation?', server: 'Public address', bot: 'Your bot' };

export function questionPage(app) {
  const q = app.data.questions[app.at];
  const result = h('p', { id: 'result', class: 'result', role: 'status' });
  const offers = h('div', { class: 'offers' });
  const next = h('button', { type: 'submit', class: 'main' }, 'Next');
  let checked = null, turn = 0, timer = null, busy = false, ui = null, shown = 0;

  const forward = () => {
    app.at = app.data.questions.findIndex((one) => one.id === q.id) + 1;
    app.route();
  };
  const go = (id) => {
    const at = app.data.questions.findIndex((one) => one.id === id);
    if (at >= 0) {
      app.at = at;
      app.route();
    }
  };
  const back = () => {
    const typed = ui.read();                        // what was typed stays for the way back to this page
    if (typed !== undefined) app.values[q.id] = typed;
    if (app.at === 0) return app.leave();
    app.at -= 1;
    return app.route();
  };
  const count = () => app.number(`${app.data.questions.findIndex((one) => one.id === q.id) + 1} of `
    + `${app.data.questions.length}`);
  const relabel = () => {
    next.textContent = ui.nextLabel?.() || 'Next';
    next.hidden = Boolean(ui.asks?.());             // a box on the page has the two ways on
  };
  // What is wrong stands right below its field; what holds for the whole answer below all of them.
  const tell = (text, level, at) => {
    if (at) at.append(result);
    else offers.before(result);
    say(result, text, level);
  };

  async function check(value) {
    const mine = ++turn;
    // Telegram and his server may take ten seconds; nothing is said about an answer that comes at once.
    const slow = setTimeout(() => mine === turn && app.alive(shown) && tell('One moment …'), 400);
    const found = await post('check', { id: q.id, value }, SECRET.has(q.id)).finally(() => clearTimeout(slow));
    if (mine !== turn || !app.alive(shown)) return null;
    // A sentence that the page shows already is not shown again, and Next does not wait for it to be read.
    if (found.level === 'note' && ui.nodes.some((node) => node?.textContent.includes(found.text))) {
      found.level = 'ok';
      found.text = '';
    }
    checked = { json: JSON.stringify(value), found };
    tell(found.text, found.level === 'ok' ? '' : found.level);
    if (found.found?.unhooked) app.unhooked = found.found.unhooked;
    if (found.ok) {
      app.values[q.id] = value;
      if (found.questions) app.data.questions = found.questions;
      // Another bot: the program forgot who owns it, so the page forgets it too.
      if (found.questions?.some((one) => one.id === 'owner' && one.value === undefined)) delete app.values.owner;
      count();
    }
    ui.invalid?.(found.level === 'error', found.text);
    offers.replaceChildren(...(ui.offers?.(found, value) || []));
    return found;
  }

  // The same for a button: when the program cannot say, the page says so and nothing comes back.
  const look = (value) => check(value).catch((error) => app.fail(error));

  // What he typed changed: what was said about the old value goes, and it is looked at again 500 ms later.
  function changed() {
    turn += 1;
    checked = null;
    tell('');
    ui.invalid?.(false);
    offers.replaceChildren();
    relabel();
    clearTimeout(timer);
    if (!ui.live) return;
    timer = setTimeout(() => {
      const value = ui.read();
      if (value !== undefined && value !== '' && app.alive(shown)) look(value);
    }, 500);
  }

  async function submit(event) {
    event?.preventDefault();
    if (busy) return;
    const value = ui.read();
    if (value === undefined) {
      ui.missing?.();
      return;
    }
    clearTimeout(timer);
    if (checked && checked.json === JSON.stringify(value) && checked.found.ok) {
      forward();
      return;
    }
    busy = true;
    try {
      const found = await check(value);
      if (found?.ok && found.level !== 'note') forward();
      else if (found && !found.ok) ui.focus?.();
    } catch (error) {
      app.fail(error);
    } finally {
      busy = false;
    }
  }

  const ctx = { app, q, changed, check: look, forward, go,
    value: q.id in app.values ? app.values[q.id] : q.value,
    say: (text, level = 'error', at = null) => tell(text, level, at) };
  ui = KINDS[q.id](ctx);
  relabel();
  const form = h('form', { novalidate: true, onsubmit: submit }, ...ui.nodes, result, offers, ...(ui.after || []),
    actions(button('Back', back), next));
  shown = app.show(q.id, TITLES[q.id] || q.text, [form]);
  count();
  ui.ready?.(shown);
}
