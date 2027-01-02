// Where the program stands decides which page is drawn. What he answered is kept here, so that Back keeps it.
import { Closed, Said, get, open, post } from './api.js';
import { questionPage } from './ask.js';
import { h, say } from './dom.js';
import { brokenPage, menuPage, startPage } from './menu.js';
import { runPage } from './run.js';
import { removalPage, summaryPage } from './summary.js';

const page = document.getElementById('page');
const count = document.getElementById('count');
let beat = null;

export const app = {
  data: null,
  values: {},
  at: 0,
  started: false,
  turn: 0,
  unhooked: '',                                     // a webhook that was taken away, until a run starts

  // Draws a page; `name` is its data-page. Answers a number that is good while this page is shown.
  show(name, title, nodes) {
    this.turn += 1;
    page.dataset.page = name;
    const heading = h('h1', { tabindex: '-1' }, title);
    page.replaceChildren(heading, ...nodes.filter(Boolean));
    count.textContent = '';
    this.title(title);
    const fields = [...page.querySelectorAll('input[type="text"], input[type="password"]')];
    (fields.find((one) => one.offsetParent) || heading).focus();                 // the first that is not hidden
    window.scrollTo(0, 0);
    return this.turn;
  },

  title(text) {
    page.querySelector('h1').textContent = text;
    document.title = `${text} · Docketrun Assist`;
  },

  alive(turn) {
    return turn === this.turn;
  },

  number(text) {
    count.textContent = text;
  },

  route(data) {
    if (data) this.data = data;
    const { state, questions, facts } = this.data;
    if (state.at === 'menu' && facts.refused) return startPage(this);              // it belongs to another user
    if (state.at === 'menu') return menuPage(this);
    if (state.at === 'broken') return brokenPage(this);
    if (state.at !== 'questions') return runPage(this, state.kind);
    if (state.kind === 'new' && !this.started) return startPage(this);
    if (state.kind === 'remove') return removalPage(this);
    return this.at < questions.length ? questionPage(this) : summaryPage(this);
  },

  async choose(what, purge = false, at = 0) {
    try {
      const data = await post('choose', { what, purge });
      this.started = true;
      this.at = at;
      this.route(data);
    } catch (error) {
      this.fail(error);
    }
  },

  // Back from the first page of a change: the menu, else the start.
  leave() {
    if (this.data.installed) return menuPage(this);
    this.started = false;
    return startPage(this);
  },

  fail(error) {
    if (error instanceof Closed) return this.closed();
    let line = document.getElementById('result');
    if (!line) {
      line = h('p', { id: 'result', role: 'status' });
      page.append(line);
    }
    say(line, error instanceof Said ? error.message : 'Something went wrong here. Try again.', 'error');
    return undefined;
  },

  async end() {
    try {
      await post('end');
    } catch (error) {
      return this.fail(error);
    }
    beat?.terminate();
    this.turn += 1;
    return this.gone('closed', 'You can close this window.', [this.webhook()]);
  },

  closed(why) {
    beat?.terminate();
    return this.gone('closed', 'The setup program has ended', [
      h('p', {}, why || 'Open it again: “Set up Docketrun Assist” in your applications, or docketrun-assist-setup in a '
        + 'terminal.'),
      this.webhook(),
      h('p', { class: 'hint' }, 'A run that was started goes on without this page.'),
    ]);
  },

  webhook() {
    return this.unhooked
      ? h('p', { class: 'why' }, `The webhook at ${this.unhooked} was removed; nothing else was changed.`) : null;
  },

  gone(name, title, nodes) {
    this.show(name, title, nodes);
    this.data = null;
  },
};

async function boot() {
  try {
    const data = await open();
    // A worker keeps the sign of life steady: a hidden tab slows its own timers down to once a minute.
    beat = new Worker('/beat.js');
    watch();
    app.route(data);
  } catch (error) {
    app.closed(error instanceof Said ? error.message : '');
  }
}

async function watch() {
  while (app.data !== null || page.dataset.page === 'loading') {
    await new Promise((done) => setTimeout(done, 10000));
    try {
      await get('state');
    } catch {
      app.closed();
      return;
    }
  }
}

boot();
