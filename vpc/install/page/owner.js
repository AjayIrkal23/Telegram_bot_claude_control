// Who owns this PC: he taps Start in his bot, or types his Telegram number and proves it with the number that the bot
// sends there. On a PC whose bot runs already he says which of its owners he is (contracts 28.3).
import { post } from './api.js';
import { button, choice, copy, field, h } from './dom.js';
import { picture } from './qr.js';

const SOON = 60000;

export function owner(ctx) {
  const { app, q, check, say, forward, go } = ctx;
  let shown = 0, confirmed = typeof ctx.value === 'number' ? ctx.value : undefined, typed, poll = null, failed = false;
  let again = false, rename = null, restart = null;
  const number = typedFields(ctx, (value) => {
    typed = value;
  });
  number.node.hidden = true;

  const confirm = async (id) => {
    const found = await check(id);
    if (found?.ok) confirmed = id;
    return found;
  };

  function others(found) {
    if (found.found.invite_first) {                 // a change of the bot asks for no invitation: there is no way to it
      const there = app.data.questions.some((one) => one.id === 'invite');
      return [there ? button('I have one', () => go('invite')) : null, button('Go on without an invitation', forward)];
    }
    if (found.found.others?.length && app.values.shared?.who !== 'no') {
      return [button('Use a bot of its own', () => go('bot')), button('Use the same one', forward)];
    }
    return [];
  }

  function offers(found, value) {
    const [name] = found.questions || [];
    rename = null;
    if (!found.ok && name?.id === 'name') {
      rename = renamed(ctx, name, () => confirm(value));
      return [rename.node];
    }
    if (!found.ok && found.found.resend) return [button('Send a new one', number.send)];
    if (!found.ok && found.found.again) return [button('Check again', () => confirm(value))];
    if (found.found.sent) number.awaitCode();
    if (!found.ok) return [];
    const buttons = [q.kind === 'wait' ? button('That is not me', restart) : null, ...others(found)].filter(Boolean);
    return buttons.length ? [h('div', { class: 'inline' }, ...buttons)] : [];
  }

  // Enter or Next while something is still to be typed here does that first.
  const missing = (text) => () => {
    if (rename) rename.take();
    else if (!number.node.hidden) number.missing();
    else say(text);
  };

  return q.kind === 'choice' ? choosing() : waiting();

  function waiting() {
    const code = h('div', {});
    const how = h('p', {}, q.hint);
    const status = h('p', { class: 'hint', 'aria-live': 'polite' }, 'Waiting for Start …');
    const came = () => {                            // what was asked for is done: it goes, and what follows stands alone
      how.hidden = true;
      number.node.hidden = true;
      status.textContent = '';
      code.replaceChildren();
      delete code.dataset.link;
    };

    restart = () => {
      confirmed = undefined;
      delete app.values.owner;
      again = true;
      how.hidden = false;
      status.textContent = 'Waiting for Start …';
      say('', '');
      ctx.changed();
      start();
    };

    async function start() {
      clearTimeout(poll);
      if (!app.alive(shown)) return;
      let found;
      try {
        found = await post('start', { again });
      } catch (error) {
        app.fail(error);
        number.node.hidden = false;
        failed = true;
        if (app.alive(shown)) poll = setTimeout(start, 5000);      // Telegram may answer again
        return;
      }
      again = false;
      if (!app.alive(shown)) return;
      if (failed) say('', '');
      failed = false;
      if (found.type_number) {                // the bot of this PC runs: it would miss what is fetched here
        came();
        number.only();
        return;
      }
      if (found.state === 'found') {
        came();
        confirm(found.owner.id);
        return;
      }
      if (code.dataset.link !== found.link) {
        code.dataset.link = found.link;
        code.replaceChildren(picture(found.qr, 'QR code that opens your bot'),
          h('p', { class: 'small' }, h('a', { href: found.link, target: '_blank', rel: 'noreferrer' }, found.link)),
          copy(found.link, 'Copy the link'));
      }
      poll = setTimeout(start, 2000);
    }

    return {
      nodes: [how, code, status, number.node],
      read: () => (rename ? undefined : confirmed ?? typed),
      missing: missing('Tap Start in your bot first.'),
      offers,
      ready: (turn) => {
        shown = turn;
        if (confirmed !== undefined) {
          came();
          confirm(confirmed);
          return;
        }
        setTimeout(() => {
          if (app.alive(shown) && !how.hidden) number.node.hidden = false;
        }, SOON);
        start();
      },
    };
  }

  function choosing() {
    let picked = confirmed;
    const radios = q.choices.map((one) => choice('radio', 'owner', one.label, one.hint, one.value === picked, () => {
      picked = one.value;
      confirmed = undefined;
      typed = undefined;
      ctx.changed();
      if (picked === 'other') number.only();
      else number.node.hidden = true;
    }));
    return {
      nodes: [q.hint ? h('p', { class: 'hint' }, q.hint) : null,
        h('fieldset', {}, h('legend', { class: 'sr' }, q.text), ...radios), number.node],
      read: () => (rename ? undefined : picked === 'other' ? typed : picked),
      missing: missing('Say which one is you.'),
      offers,
    };
  }
}

// His number, then the number that the bot has sent him: {"id"} or {"id", "number"}.
function typedFields({ check, changed, say }, set) {
  const id = field('f-id', 'Your Telegram number', '', { oninput: () => {
    set(undefined);
    changed();
  } });
  const code = field('f-code', 'Number that the bot sent', '', { oninput: () => {
    const sent = Number(id.input.value.trim());
    set(code.input.value.trim() ? { id: sent, number: code.input.value.trim() } : undefined);
    changed();
  } });
  code.hidden = true;
  const send = async () => {
    const value = Number(id.input.value.trim());
    if (!Number.isSafeInteger(value) || value <= 0) {
      say(id.input.value.trim() ? 'That is no Telegram number. It has only digits.' : 'Type your Telegram number.',
        'error', id);
      id.input.focus();
      return;
    }
    await check({ id: value, number: null });
  };
  const lead = h('p', {}, 'Nothing came? Type your Telegram number.');
  const node = h('div', {}, lead, h('p', { class: 'hint' }, 'Send /start to @userinfobot to see it.'), id,
    h('div', { class: 'inline' }, button('Send me a number', send)), code);
  return { node, send,
    only: () => {                                   // there is no Start to wait for here
      lead.textContent = 'Type your Telegram number.';
      node.hidden = false;
      id.input.focus();
    },
    missing: () => {
      if (code.hidden) return send();
      say('Enter the number that the bot has just sent you.', 'error', code);
      return code.input.focus();
    },
    awaitCode: () => {
      code.hidden = false;
      code.input.focus();
    } };
}

// One of his PCs has the name already: another one is typed here.
function renamed({ app, say }, q, then) {
  const box = field('f-rename', q.text, '', {});
  const take = async () => {
    const value = box.input.value.trim();
    if (!value) {
      say('Type a name.', 'error', box);
      return box.input.focus();
    }
    try {
      const found = await post('check', { id: 'name', value });
      if (!found.ok) return say(found.text, 'error', box);
      app.values.name = value;
      return then();
    } catch (error) {
      return app.fail(error);
    }
  };
  return { take, node: h('div', {}, box, h('div', { class: 'inline' }, button('Use this name', take))) };
}
