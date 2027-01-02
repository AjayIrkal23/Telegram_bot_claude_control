// The questions that are a field or a choice: invitation, name, who uses the PC, the other PC, the folders.
import { button, choice, field, h, isLine } from './dom.js';

const hint = (text) => (text ? h('p', { class: 'hint' }, text) : null);

export function invite({ app, q, value, changed, say }) {
  const { kind } = app.data.state;
  let kept = Boolean(value?.set);
  const box = field('f-invite', 'Invitation', kept ? '' : value || '',
    { secret: isLine, placeholder: kept ? 'Set. Type to change it.' : 'vpc1.…', oninput: () => typed() });
  const read = () => box.input.value.trim() || (kept ? value : '');
  const paste = button('Paste', async () => {
    try {
      const text = (await navigator.clipboard.readText()).trim();
      if (!text) return say('Nothing was copied yet.', '');
      box.put(text);
      return typed();
    } catch {                                       // the browser did not allow it, or he said no
      say('Press Ctrl+V to paste.', '');
      return box.input.focus();
    }
  });
  const clear = button('Clear', () => {
    kept = false;
    box.put('');
    typed();
    box.input.focus();
  });
  clear.hidden = !read();                           // there is nothing to clear yet
  const typed = () => {
    clear.hidden = !read();
    changed();
  };
  return {
    nodes: [hint(q.hint), box, h('div', { class: 'inline' }, paste, clear)],
    // Joining the others is nothing without an invitation; a new address may do without one.
    read: () => read() || (kind === 'change:join' ? undefined : ''),
    missing: () => {
      say('Paste the invitation.');
      box.input.focus();
    },
    live: true,
    nextLabel: () => (read() || kind !== 'new' ? 'Next' : 'This is my first PC'),
    focus: () => box.input.focus(),
    invalid: (yes) => box.input.setAttribute('aria-invalid', String(yes)),
    offers: (found) => (found.found.advice ? [hint(found.found.advice)] : []),
  };
}

export function name({ q, value, changed, say }) {
  const box = field('f-name', 'Name', value || '', { oninput: changed });
  return {
    nodes: [hint(q.hint), box],
    read: () => box.input.value.trim() || undefined,
    live: true,
    missing: () => {
      say('Type a name.');
      box.input.focus();
    },
    focus: () => box.input.focus(),
    invalid: (yes) => box.input.setAttribute('aria-invalid', String(yes)),
  };
}

// On a PC that others use, the three careful switches are on. On the own one they are off and not shown.
export function shared({ app, q, value, changed, say }) {
  const choices = q.choices.filter((one) => 'value' in one);
  const switches = q.choices.filter((one) => 'switch' in one);
  const start = value || { who: 'no' };
  let who = start.who;
  const on = (key) => (key === 'updates' ? start.updates === 'list_only' : Boolean(start[key]));
  const toggles = switches.map((one) => choice('checkbox', one.switch, one.label, one.hint, on(one.switch), changed,
    'switch'));
  const more = h('fieldset', { hidden: who === 'no' }, h('legend', {}, 'On a shared PC:'), ...toggles);
  // Joining others: who only used it himself and now shares it loses the sign-in for his other PCs.
  const lost = app.data.installed?.menu.find((one) => one.what === 'change:shared')?.text;
  const agree = choice('checkbox', 'agree', 'I have read this.', lost, false, changed);
  const gate = () => Boolean(lost) && who !== 'no' && (q.value?.who ?? 'no') === 'no';
  agree.hidden = !gate();
  const radios = choices.map((one) => choice('radio', 'who', one.label, one.hint, one.value === who, () => {
    if (who === 'no' && one.value !== 'no') toggles.forEach((each) => { each.input.checked = true; });
    who = one.value;
    more.hidden = who === 'no';
    agree.hidden = !gate();
    changed();
  }));
  return {
    nodes: [hint(q.hint), h('fieldset', {}, h('legend', { class: 'sr' }, q.text), ...radios), more, agree],
    read: () => {
      if (gate() && !agree.input.checked) return undefined;
      const is = (at) => who !== 'no' && toggles[at].input.checked;
      return { who, view_first: is(0), notice: is(1), updates: is(2) ? 'list_only' : 'allow' };
    },
    missing: () => {
      say('Tick that you have read this, then Next.');
      agree.input.focus();
    },
  };
}

export function from_shared({ q, value, changed }) {
  let picked = value !== false;
  const radios = q.choices.map((one) => choice('radio', 'from', one.label, one.hint, one.value === picked, () => {
    picked = one.value;
    changed();
  }));
  return { nodes: [h('fieldset', {}, h('legend', { class: 'sr' }, q.text), ...radios)], read: () => picked };
}

export function folders({ q, value, changed, say }) {
  const chosen = new Set(value);
  const list = h('fieldset', {}, h('legend', { class: 'sr' }, q.text));
  const boxes = new Map();
  const add = (path, on) => {
    if (boxes.has(path)) return;
    const one = choice('checkbox', 'folder', path, '', on, changed);
    boxes.set(path, one.input);
    list.append(one);
  };
  for (const path of new Set([...q.choices.map((one) => one.value), ...chosen])) add(path, chosen.has(path));
  const more = field('f-folder', 'Add a folder', '', { placeholder: '/home/…', oninput: changed });
  const take = () => {
    const path = more.input.value.trim();
    if (!path) return false;
    add(path, true);
    boxes.get(path).checked = true;
    more.put('');
    changed();
    return true;
  };
  const press = () => {
    if (!take()) say('Type the folder first.', 'error', more);
    more.input.focus();
  };
  return {
    nodes: [hint(q.hint), list, more, h('div', { class: 'inline' }, button('Add a folder', press))],
    read: () => {
      take();
      return [...boxes].filter(([, box]) => box.checked).map(([path]) => path);
    },
    focus: () => more.input.focus(),
  };
}
