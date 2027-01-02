// The PIN and the web login. Each is typed twice; a secret that the program holds comes back only as {"set": true}.
import { button, choice, field, h, words } from './dom.js';

const hint = (text) => (text ? h('p', { class: 'hint' }, words(text)) : null);
const TWICE = 'The two are not the same.';
const stored = (value) => Boolean(value?.set);
const marked = (box, yes) => box.input.setAttribute('aria-invalid', String(yes));

export function pin({ q, value, changed, check, say, forward }) {
  if (q.kind === 'choice') return { nodes: [h('p', {}, q.hint)], read: () => null };
  const kept = stored(value);
  const extra = { secret: true, oninput: changed, placeholder: kept ? 'Set. Type to change it.' : undefined };
  const first = field('f-pin', 'PIN, 6 to 32 characters', kept || !value ? '' : value, extra);
  const again = field('f-pin-again', 'PIN again', kept || !value ? '' : value, extra);
  let later = value === null;
  const skip = async () => {
    later = true;
    first.put('');
    again.put('');
    const found = await check(null);
    if (found?.ok) forward();
  };
  const option = q.choices[0];
  // On a login that others use, the sentence about them stands by itself, as it does on the page of the password.
  const [about, others] = q.hint.split(/ (?=Others use this PC)/);
  return {
    nodes: [hint(about), others ? h('p', { class: 'why' }, others) : null, first, again],
    after: option ? [h('div', { class: 'inline' }, button(option.label, skip)), hint(option.hint)] : [],
    read: () => {
      const [a, b] = [first.input.value, again.input.value];
      if (!a && !b) return kept ? value : later ? null : undefined;
      return a === b ? a : undefined;
    },
    missing: () => {
      const [a, b] = [first.input.value, again.input.value];
      const [at, text] = !a ? [first, 'Type a PIN, or set it later on the phone.']
        : [again, b ? TWICE : 'Type the PIN again.'];
      say(text, 'error', at);
      at.input.focus();
    },
    focus: () => first.input.focus(),
    invalid: (yes, text) => {
      marked(first, yes);
      if (yes) say(text, 'error', first);
    },
  };
}

export function login({ q, value, changed, say }) {
  const start = value || { how: 'later' };
  let how = q.choices.some((one) => one.value === start.how) ? start.how : 'later';
  const kept = stored(start.password);
  const name = field('f-user', 'Name', start.user || '', { oninput: changed });
  const extra = { secret: true, oninput: changed, placeholder: kept ? 'Set. Type to change it.' : undefined };
  const first = field('f-password', 'Password, at least 12 characters', kept ? '' : start.password || '', extra);
  const again = field('f-password-again', 'Password again', kept ? '' : start.password || '', extra);
  const fresh = q.choices.find((one) => one.value === 'new');
  // The sentence for a shared PC stands above the fields (contracts 25.1).
  const fields = h('div', { hidden: how !== 'new' }, fresh?.hint ? h('p', { class: 'why' }, fresh.hint) : null, name,
    first, again);
  const radios = q.choices.map((one) => choice('radio', 'how', one.label, one.value === 'new' ? '' : one.hint,
    one.value === how, () => {
      how = one.value;
      fields.hidden = how !== 'new';
      changed();
    }));
  let wrong = name;                                 // the field that the last answer was about
  return {
    nodes: [hint(q.hint), h('fieldset', {}, h('legend', { class: 'sr' }, q.text), ...radios), fields],
    read: () => {
      if (how !== 'new') return { how };
      const user = name.input.value.trim();
      const [a, b] = [first.input.value, again.input.value];
      if (!user) return undefined;
      if (!a && !b && kept) return { how, user, password: start.password };
      return a && a === b ? { how, user, password: a } : undefined;
    },
    missing: () => {
      const [a, b] = [first.input.value, again.input.value];
      const [at, text] = !name.input.value.trim() ? [name, 'Type a name for the web.']
        : !a ? [first, 'Type a password.'] : [again, b ? TWICE : 'Type the password again.'];
      say(text, 'error', at);
      at.input.focus();
    },
    focus: () => wrong.input.focus(),
    invalid: (yes, text) => {
      wrong = text?.startsWith('3 to 64') ? name : first;       // passwords.NAME; every other rule is the password's
      for (const one of [name, first]) marked(one, yes && one === wrong);
      if (yes) say(text, 'error', wrong);
    },
  };
}
