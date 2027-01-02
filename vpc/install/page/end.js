// "{name} is set up.": each thing that was tried, the code for the phone, and what is left for him.
import { get, post } from './api.js';
import { actions, button, copy, h, words } from './dom.js';
import { picture } from './qr.js';

const MARKS = { works: '✓', fails: '✕', waits: '○', running: '○' };
const WORDS = { works: 'works', fails: 'does not work', waits: 'waits for you', running: 'being tried' };
const NO_APP = 'The app is not set up here. Add an address: sudo vpc setup --change address, or open this program again.';
const TEST = 'This PC has a test certificate. Make it public: takes the real certificate and the bot.';

const pause = (ms) => new Promise((done) => setTimeout(done, ms));
const side = (node) => (node ? h('div', { class: 'side' }, node) : null);

export async function endPage(app) {
  let found;
  try {
    app.data = await post('open');
    found = await get('tests');
  } catch (error) {
    app.fail(error);
    return;
  }
  const list = h('ul', { class: 'card', 'aria-label': 'What was tried' });
  const phone = h('div', {});
  const rest = h('div', {});
  const bar = actions(button('Close', () => app.end(), found.staging ? '' : 'main'),
    found.staging ? button('Make it public', () => app.choose('golive'), 'main') : null);
  const shown = app.show('end', `${found.name} is set up.`, [list, rest,
    h('p', { id: 'result', class: 'result', role: 'status' }), bar]);
  const rows = new Map(), drawn = new Map();

  const retry = async (id, tell) => {
    const before = rows.get(id);
    if (tell) {
      rows.set(id, { ...before, state: 'running', why: '' });
      draw();
    }
    try {
      rows.set(id, await post('retest', { id }));
    } catch (error) {
      rows.set(id, before);
      app.fail(error);
    }
    draw();
  };

  function line(row) {
    const does = row.state === 'fails' ? button('Try again', () => retry(row.id, true))
      : row.copy || row.remove ? copy(row.copy || row.remove) : null;
    return h('li', { class: `row ${row.state} ${does ? 'acts' : row.state === 'running' ? 'timed' : ''}`.trim() },
      h('span', { class: 'mark', 'aria-hidden': 'true' }, MARKS[row.state] || '○'),
      h('div', {}, row.say, h('span', { class: 'sr' }, `, ${WORDS[row.state] || row.state}`),
        row.why ? h('div', { class: row.state === 'fails' ? 'why' : 'line' }, words(row.why)) : null,
        row.remove ? h('div', { class: 'line' }, words(`Not your phone? At this PC: ${row.remove}`, row.remove)) : null,
        row.id === 'phone' && row.state === 'waits' ? phone : null),
      row.state === 'running' ? h('span', { class: 'time', 'aria-hidden': 'true' }, 'trying …') : side(does));
  }

  // The code of the phone needs the bot and an address that phones trust: not before it is public. And a line that has
  // no words yet waits until it has.
  const shows = (row) => !(found.staging && row.id === 'phone') && !(row.state === 'running' && row.say === row.id);

  // Only a line that changed is drawn again: the keyboard stays where it is, and a text that he marks stays marked.
  function draw() {
    for (const row of rows.values()) {
      const json = JSON.stringify(row), old = drawn.get(row.id);
      if (old?.json === json) continue;
      const node = line(row), inside = old?.node.contains(document.activeElement);
      if (old) old.node.replaceWith(node);
      else list.append(node);
      drawn.set(row.id, { json, node });
      if (inside) (node.querySelector('button') || document.querySelector('h1')).focus({ preventScroll: true });
    }
  }

  const running = () => found.rows.some((row) => row.state === 'running');
  const until = Date.now() + 90000;
  try {
    for (;;) {
      rows.clear();
      for (const row of found.rows) if (shows(row)) rows.set(row.id, row);
      draw();
      if (!app.alive(shown) || !running() || Date.now() >= until) break;
      await pause(1000);
      found = await get('tests');
    }
  } catch (error) {
    app.fail(error);
    return;
  }
  if (!app.alive(shown)) return;
  rest.replaceChildren(...[
    found.staging ? h('p', {}, TEST) : null,
    found.app ? null : h('p', {}, words(NO_APP)),
    found.left.length ? h('h2', {}, 'What is left for you') : null,
    found.left.length ? h('ul', { class: 'card' }, ...found.left.map((one) => h('li', {
      class: `row bare${one.copy ? ' acts' : ''}` }, h('div', {}, words(one.text, one.copy)),
    one.copy ? side(copy(one.copy)) : null))) : null,
  ].filter(Boolean));
  if (rows.get('phone')?.state === 'waits') await connect(app, shown, phone, retry, rows);
}

// The code that connects his phone, renewed on request; the line is tried again until a device is there.
async function connect(app, shown, holder, retry, rows) {
  let code;
  const left = h('p', { class: 'hint' });
  const image = h('div', {}), text = h('p', { class: 'code' });
  const fresh = async () => {
    try {
      code = await post('pair');
    } catch (error) {
      app.fail(error);
      return;
    }
    image.replaceChildren(picture(code.qr, 'Code that connects your phone'));
    text.textContent = code.code;
    holder.replaceChildren(image, text, left, bar);
  };
  const again = copy(() => code.code, 'Copy the code');
  const bar = h('div', { class: 'inline' }, button('New code', fresh), again);
  await fresh();
  for (let tick = 1; app.alive(shown) && rows.get('phone')?.state === 'waits'; tick += 1) {
    const seconds = Math.max(0, Math.round(code ? code.expires - Date.now() / 1000 : 0));
    left.textContent = seconds ? `This code is good for ${Math.floor(seconds / 60)} min ${seconds % 60} s.`
      : 'This code has ended. Take a new one.';
    image.hidden = !seconds;                        // an ended code is not scanned by mistake
    text.hidden = again.hidden = image.hidden;
    await pause(1000);
    if (tick % 5 === 0) await retry('phone');
  }
}
