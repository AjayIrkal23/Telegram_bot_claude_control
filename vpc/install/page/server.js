// The address and the bot: a field, the choices beside it, and what the check offers to do about an answer.
import { button, choice, copy, field, h, isLine } from './dom.js';

const hint = (text) => (text ? h('p', { class: 'hint' }, text) : null);
const MOVES = 'A new address is a new place for browsers. The app on the phone, passkeys and notifications have to be '
  + 'connected again. The old address stops working.';
const STAYS = 'To go on with the bot alone: remove the app and set up again.';

export function server({ app, q, value, changed, check, forward, say }) {
  const kept = q.choices.find((one) => one.value.kept);
  const none = q.choices.find((one) => one.value.no_address);
  const had = app.data.installed?.form === 'app';
  let way = value?.kept ? 'kept' : value?.no_address ? 'none' : 'line';
  let stored = Boolean(value?.set);
  const typed = typeof value === 'string' ? value : '';
  const box = field('f-server', 'Public address, or the line of your server', typed, { secret: isLine,
    placeholder: stored ? 'Set. Type to change it.' : 'vpc1.… or https://pc-….example.org', oninput: () => {
      stored = false;
      opener.hidden = !none;
      changed();
    } });

  const without = none ? h('div', { class: 'box', tabindex: '-1', hidden: way !== 'none' },
    ...none.box.map((text, at) => h('p', { class: at ? '' : 'lead' }, text)),
    h('div', { class: 'inline' },
      button('I have a line after all', () => show('line')),
      button('Go on without an address', () => bare(), 'main'))) : null;

  async function bare() {
    const found = await check({ no_address: true });
    if (found?.ok) forward();
  }

  function show(next) {
    way = next;
    box.hidden = way !== 'line';
    if (without) without.hidden = way !== 'none';
    opener.hidden = way === 'none' || !none;
    changed();
    if (way === 'line') box.input.focus();
    if (way === 'none') without.focus();            // not its button: a double click must not press that one too
  }

  const opener = h('div', { class: 'inline', hidden: way === 'none' || !none },
    button('Go on without an address', () => show('none')));
  box.hidden = way !== 'line';
  const radios = kept ? h('fieldset', {}, h('legend', { class: 'sr' }, q.text),
    choice('radio', 'way', kept.label, '', way === 'kept', () => show('kept')),
    choice('radio', 'way', 'Another address or a line', '', way !== 'kept', () => show('line'))) : null;

  return {
    nodes: [had ? h('p', { class: 'why' }, MOVES) : null, hint(q.hint), had ? hint(STAYS) : null, radios, box, without],
    after: [opener],
    asks: () => way === 'none',
    read: () => {
      if (way === 'kept') return { kept: true };
      if (way === 'none') return { no_address: true };
      return box.input.value.trim() || (stored ? value : '');
    },
    get live() {
      return way !== 'none';                          // to read what goes without an address is not yet to choose it
    },
    focus: () => box.input.focus(),
    invalid: (yes) => box.input.setAttribute('aria-invalid', String(yes)),
    offers: (found) => {
      if (found.ok) opener.hidden = true;             // the server answered: the other way is not needed any more
      if (found.found.box) {          // nothing was typed: the box says what goes without an address
        say('', '');
        show('none');
        return [];
      }
      if (!found.found.command) return [];
      // The command stands in its own box, with [Copy]; the sentence does not repeat it.
      say('At the PC with the keys of your server run this, then deploy the server\'s app.');
      return [h('pre', {}, found.found.command), h('div', { class: 'inline' }, copy(found.found.command),
        button('Check again', () => check(box.input.value.trim())))];
    },
  };
}

export function bot({ q, value, changed, check, forward, say }) {
  const choices = q.choices;
  const isToken = (one) => one === undefined || one === null || (typeof one === 'object' && ('token' in one || 'set' in one));
  const same = (a, b) => Object.keys(b).some((key) => key !== 'token' && a?.[key] === b[key]);
  let picked = choices.findIndex((one) => same(value, one.value));
  if (picked < 0) picked = Math.max(0, choices.findIndex((one) => 'token' in one.value));
  let stored = Boolean(value?.set);
  const box = field('f-token', 'Token of the bot', value?.token || '',
    { secret: true, placeholder: stored ? 'Set. Type to change it.' : '123456789:…', oninput: () => {
      stored = false;
      changed();
    } });
  const typing = () => !choices.length || isToken(choices[picked].value);
  const wrap = h('div', { hidden: !typing() }, hint(q.hint), box);
  const radios = choices.map((one, at) => choice('radio', 'bot', one.label, one.hint, at === picked, () => {
    picked = at;
    wrap.hidden = !typing();
    changed();
  }));
  const own = () => {
    const at = choices.findIndex((one) => 'token' in one.value);
    if (at >= 0) {
      picked = at;
      radios[at].input.checked = true;
    }
    wrap.hidden = false;
    box.put('');
    stored = false;
    changed();
    box.input.focus();
  };
  const read = () => {
    const token = wrap.hidden ? '' : box.input.value.trim();
    if (token) return { token };
    if (!typing()) return choices[picked].value;
    return stored ? value : undefined;
  };

  return {
    nodes: [radios.length ? h('fieldset', {}, h('legend', { class: 'sr' }, 'Which bot'), ...radios) : null, wrap],
    read,
    live: true,
    // The bot that is proposed is looked at right away: what there is to say about it stands there on arrival.
    ready: () => {
      if (!typing()) changed();
    },
    missing: () => {
      say('Paste the token of the bot.');
      box.input.focus();
    },
    focus: () => (wrap.hidden ? radios[picked]?.input.focus() : box.input.focus()),
    invalid: (yes) => box.input.setAttribute('aria-invalid', String(yes)),
    offers: (found, sent) => {
      if (found.text?.includes('Type it here')) wrap.hidden = false;       // their bot has a new token: here is its field
      if (found.found.webhook) {
        const take = async () => {
          const done = await check({ ...sent, take: true });
          if (done?.ok) forward();
        };
        return [h('div', { class: 'inline' }, button('Another bot', own), button('Take it over now', take))];
      }
      if (found.ok && sent.same && found.level === 'note') {          // contracts 28.4: a shared PC and their bot
        return [h('div', { class: 'inline' }, button('Use a bot of its own', own), button('Use the same one', forward))];
      }
      return [];
    },
  };
}
