// Elements are made with textContent only: nothing that the server or he wrote is ever read as markup.
export function h(tag, attrs = {}, ...children) {
  const made = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === false || value === null || value === undefined) continue;
    if (key.startsWith('on')) made.addEventListener(key.slice(2), value);
    else if (key === 'value') made.value = value;
    else if (key === 'checked') made.checked = Boolean(value);
    else made.setAttribute(key, value === true ? '' : value);
  }
  made.append(...children.flat().filter((one) => one !== null && one !== undefined && one !== false));
  return made;
}

export const button = (label, onclick, kind = '') => h('button', { type: 'button', class: kind, onclick }, label);

export const actions = (...buttons) => h('div', { class: 'actions' }, ...buttons);

const COMMAND = /(sudo (?:vpc setup --[a-z-]+(?: (?:name|address|server|join|bot|shared)\b)?|vpc [a-z]+|apt install [a-z]+|systemctl enable --now [a-z-]+)|docketrun-assist-setup(?: --text)?)/;

// A sentence whose commands stand out as commands, as in the app. `whole`: what is copied is one as well. What stands
// between quotation marks is never one: another PC said it (root/auth/joining.py).
export function words(text, whole = '') {
  const at = whole ? text.indexOf(whole) : -1;
  if (at >= 0) return [text.slice(0, at), h('code', {}, whole), text.slice(at + whole.length)];
  return text.split(/("[^"]*")/).flatMap((one, quoted) => (quoted % 2 ? one
    : one.split(COMMAND).map((part, n) => (n % 2 ? h('code', {}, part) : part))));
}

// A choice or a switch: its label, and below it what it means.
export function choice(type, name, label, hint, checked, onchange, role) {
  const input = h('input', { type, name, checked, role, onchange });
  const made = h('label', { class: 'choice' }, input,
    h('span', { class: 'grow' }, label, hint ? h('span', { class: 'hint' }, hint) : null));
  made.input = input;
  return made;
}

// Dots without type="password": a browser offers to keep what was typed into such a field, and on a login that others
// use they would read it there.
const DOTS = CSS.supports('-webkit-text-security', 'disc');

// A field with its label. `secret` hides what was typed behind dots and gives the button that shows it; a function
// says of which text that is true. A value is set with `put`, so that the dots follow it.
export function field(id, label, value = '', { secret = false, placeholder, oninput } = {}) {
  const hides = typeof secret === 'function' ? secret : () => secret;
  let open = false;
  const input = h('input', { id, type: 'text', value, placeholder, autocomplete: 'off', spellcheck: 'false',
    autocapitalize: 'off', 'aria-describedby': 'result', oninput: (event) => {
      paint();
      oninput?.(event);
    } });
  const show = secret ? button('Show', () => {
    open = !open;
    paint();
  }, 'plain') : null;
  function paint() {
    if (!show) return;
    const hidden = hides(input.value) && !open;
    if (DOTS) input.classList.toggle('dots', hidden);
    else input.type = hidden ? 'password' : 'text';
    show.hidden = !hides(input.value);
    show.textContent = open ? 'Hide' : 'Show';
    show.setAttribute('aria-label', `${show.textContent} ${label}`);
  }
  paint();
  const made = h('div', { class: 'field' }, h('label', { for: id }, label), h('div', { class: 'inputs' }, input, show));
  made.input = input;
  made.put = (text) => {
    input.value = text;
    paint();
  };
  return made;
}

// A line of the server and an invitation hold secrets; an address that is typed in the same field does not.
export const isLine = (text) => text.trim().startsWith('vpc1.');

export function copy(text, label = 'Copy') {            // `text` may be a function: a code that is renewed
  const made = button(label, async () => {
    try {
      await navigator.clipboard.writeText(typeof text === 'function' ? text() : text);
      made.textContent = 'Copied';
      setTimeout(() => {
        made.textContent = label;
      }, 2000);
    } catch {
      made.textContent = 'Copying did not work: select the text';
    }
  });
  return made;
}

// The line below a field or a page that says how it stands.
export function say(node, text, level = '') {
  node.replaceChildren(...words(text || ''));
  node.className = `result ${level}`.trim();
}
