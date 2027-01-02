// The run: one line for each step, [Stop], and how it ended. Closing the page does not stop it.
import { get, post } from './api.js';
import { endPage } from './end.js';
import { actions, button, copy, field, h, say, words } from './dom.js';

const MARKS = { done: '✓', running: '○', failed: '✕', back: '‹', waiting: '·' };
const WORDS = { done: 'done', running: 'running', failed: 'failed', back: 'put back', waiting: 'waiting' };
const TITLES = { update: 'Updating …', remove: 'Removing …', back: 'Going back …', 'bot-back': 'Going back …',
  golive: 'Making it public …' };
const MANY = 30;                                    // so many steps are not listed before they begin

const title = (kind, installed) => (kind === 'golive' && installed && !installed.staging
  ? 'Switching to the new bot …'          // public already: only the bot comes back
  : TITLES[kind] || (kind?.startsWith('change:') ? 'Changing …' : 'Setting up …'));

function line(row, took) {
  return h('li', { class: `row ${row.state}${took ? ' timed' : ''}` },
    h('span', { class: 'mark', 'aria-hidden': 'true' }, MARKS[row.state] || '·'),
    h('span', {}, row.say, h('span', { class: 'sr' }, `, ${WORDS[row.state] || row.state}`),
      row.line ? h('div', { class: 'line' }, row.line) : null),
    took ? h('span', { class: 'time' }, took) : null);
}

const pause = (ms) => new Promise((done) => setTimeout(done, ms));

export async function runPage(app, kind) {
  const list = h('ol', { class: 'card steps', 'aria-label': 'Steps' });
  const ask = h('div', {});
  const stop = button('Stop', () => confirm());
  const far = h('span', { class: 'count' });        // in view beside [Stop], however long the list has grown
  const bar = kind === 'remove' ? actions(far) : actions(stop, far);          // a removal only goes on (contracts 28.2)
  bar.classList.add('stays');
  const shown = app.show('run', title(kind, app.data?.installed),
    [list, ask, h('p', { id: 'result', class: 'result', role: 'status' }), bar]);

  function confirm() {
    const go = async () => {
      try {
        await post('stop');
        bar.replaceChildren(h('p', { role: 'status' }, 'Stopping after this step …'));
      } catch (error) {
        app.fail(error);
      }
    };
    const on = button('Go on', () => {
      bar.replaceChildren(stop, far);
      stop.focus();
    });
    bar.replaceChildren(h('p', {}, 'Stop and put everything back?'), on, button('Stop', go, 'danger'));
    on.focus();
  }

  const began = new Map(), took = new Map();
  let after = 0, asked = '';
  try {
    while (app.alive(shown)) {
      const found = await get(`progress?after=${after}`);
      if (!app.alive(shown)) return;
      for (const row of found.rows) {
        if (row.state === 'running' && !began.has(row.n)) began.set(row.n, Date.now());
        if (row.state !== 'running' && began.has(row.n) && !took.has(row.n)) {
          took.set(row.n, `${Math.max(1, Math.round((Date.now() - began.get(row.n)) / 1000))} s`);
        }
      }
      list.replaceChildren(...found.rows.filter((row) => row.state !== 'waiting' || found.rows.length < MANY)
        .map((row) => line(row, took.get(row.n))));
      if (found.rows.some((row) => row.state === 'back')) {        // now nothing can be stopped any more
        app.title('Putting back …');
        bar.replaceChildren();
      }
      const at = found.rows.findLastIndex((row) => row.state !== 'waiting') + 1;
      if (at) far.textContent = `${at} of ${found.rows.length}`;
      list.querySelector('.running')?.scrollIntoView({ block: 'nearest' });
      if (found.ended) {
        await ended(app, kind, found);
        return;
      }
      if (found.asks && found.asks !== asked) {
        asked = found.asks;
        ask.replaceChildren(secret(app, found.asks, () => {
          ask.replaceChildren();
          asked = '';
        }));
        ask.querySelector('input').focus();
      }
      after = found.seen ?? after;
      await pause(300);
    }
  } catch (error) {
    app.fail(error);
  }
}

// After a power cut the run has no PIN and no password any more.
function secret(app, id, given) {
  const name = id === 'pin' ? 'PIN' : id;
  const box = field('f-asked', `Type the ${name} again`, '', { secret: true });
  const send = async (event) => {
    event.preventDefault();
    const said = document.getElementById('result');
    say(said, box.input.value ? '' : `Type the ${name} first.`, 'error');
    if (!box.input.value) return box.input.focus();
    try {
      await post('check', { id, value: box.input.value }, true);
      return given();
    } catch (error) {
      return app.fail(error);
    }
  };
  return h('form', { onsubmit: send }, box, actions(h('button', { type: 'submit', class: 'main' }, 'Go on')));
}

// The words of install/text.py for what came back; null: there was nothing to put back.
const NOT_BACK = 'Not everything could be put back. The log: /var/lib/vpc-setup/setup.log';
const then = (back, reason = '') => {
  if (back === null) return '';
  if (back !== false) return 'Everything is as before.';
  return reason.includes('setup.log') ? '' : NOT_BACK;    // a way back that failed twice says it already (run.py)
};

async function ended(app, kind, found) {
  const note = found.note ? h('p', { class: 'why' }, found.note) : null;
  const close = () => actions(button('Close', () => app.end(), 'main'));
  if (found.ended === 'ok') {
    if (found.done) {
      app.show('removed', 'Removed', [h('p', {}, words(found.done)), note, close()]);
      return;
    }
    await endPage(app);
    return;
  }
  if (found.ended === 'stopped' || !found.error) {                 // [Put everything back] ends as a run without an error
    const back = then(found.put_back);
    // "Put back" would claim what did not happen when not everything came back
    const title = found.ended === 'stopped' || found.put_back === false ? 'Stopped' : 'Put back';
    app.show('stopped', title, [back ? h('p', {}, back) : null, note, close()]);
    return;
  }
  // The step that failed has the error as its line. A way back changes its state, so the state does not tell; only when
  // no row has that line: what is not back, else the last step that was put back (install/text.py says the same).
  const last = (state) => found.rows.findLast((row) => row.state === state);
  const step = found.rows.findLast((row) => row.line === found.error)
    || (found.put_back === false && last('failed')) || last('back');
  const reason = found.error.replace(/\.$/, '');
  const log = h('div', {});
  const look = button('Show the log', async () => {
    if (log.firstChild) {
      log.replaceChildren();
      look.textContent = 'Show the log';
      return;
    }
    try {
      const text = await get('log');
      log.replaceChildren(h('pre', { tabindex: '0', 'aria-label': 'The log' }, text || 'The log is empty.'),
        text ? h('div', { class: 'inline' }, copy(text, 'Copy the log')) : '');
      look.textContent = 'Hide the log';
      log.firstChild.scrollTop = log.firstChild.scrollHeight;       // what went wrong stands at its end
      log.scrollIntoView({ block: 'nearest' });
    } catch (error) {
      app.fail(error);
    }
  });
  const bar = actions(look, button('Try again', () => app.choose(kind, false, Infinity), 'main'));
  bar.classList.add('stays');
  app.show('failed', step ? `It did not work: ${step.say}.` : 'It did not work.', [
    h('p', {}, [`${reason}.`, then(found.put_back, reason)].filter(Boolean).join(' ')), note,
    h('ol', { class: 'card steps', 'aria-label': 'Steps' }, ...found.rows.filter((row) => row.state !== 'waiting')
      .map((row) => line(row === step ? { state: 'failed', say: row.say } : row))),
    log, h('p', { id: 'result', class: 'result', role: 'status' }), bar,
  ]);
}
