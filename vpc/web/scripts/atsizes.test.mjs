// One scene at all sizes: what of it is named, and what is said to have been missed.   node --test scripts/atsizes.test.mjs
import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, before, test } from 'node:test';
import { atSizes, scenesToFit, windowsOf } from './atsizes.mjs';
import { web } from './built.mjs';
import { endStages } from './stage.mjs';

/** A "built app": a button opens a sheet with a button that is too small; from 960 px the page is drawn anew without the sheet. */
const PAGE = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<style>button { width: 80px; height: 48px; margin: 8px } @media (min-width: 960px) { #narrow { display: none } }
@keyframes up { from { transform: translateY(100vh) } } @keyframes down { from { transform: translateY(-100vh) } }
#rising { animation: up .6s } @media (min-width: 960px) { #rising { animation-name: down } }</style>
<div id="root"><button id="open">Open</button><button id="narrow">Narrow</button></div><script src="/assets/app.js"></script>`;
const APP = `for (const button of document.querySelectorAll('#root button')) button.onclick = () => {
  const sheet = document.body.appendChild(document.createElement('dialog'));
  sheet.innerHTML = '<button style="width:30px;height:30px;margin:0">x</button>';
  sheet.showModal();
  addEventListener('resize', () => { if (innerWidth >= 960) sheet.remove(); });
};`;
const PHONE = { width: 390, height: 844 };
const WIDE = { width: 1180, height: 820 };

let dist;
before(() => {
  dist = mkdtempSync(join(tmpdir(), 'vpc-sizes-'));
  writeFileSync(join(dist, 'index.html'), PAGE);
  mkdirSync(join(dist, 'assets'));
  writeFileSync(join(dist, 'assets/app.js'), APP);
});
after(async () => {
  await endStages();
  rmSync(dist, { recursive: true, force: true });
});

const scene = (work) => atSizes(dist, { name: 'one', touch: true, sizes: [PHONE, WIDE], scene: { do: work } });
const click = (button) => ({ page }) => page.locator(button).click();
const small = (wrong) => [...wrong].find(([what]) => what.includes('is only 30 x 30 px'))?.[1];

test('a sheet that the page closes at another width is opened again there, not passed without being seen', async () => {
  const { wrong, looks, skipped } = await scene(click('#open'));
  assert.deepEqual(small(wrong), ['390x844', '1180x820']);
  assert.equal(looks, 2);
  assert.deepEqual(skipped, []);
});

test('a size where the sheet cannot be opened is named as not looked at', async () => {
  const { wrong, looks, skipped } = await scene(click('#narrow'));
  assert.deepEqual(skipped, ['1180x820']);
  assert.deepEqual(small(wrong), ['390x844']);
  assert.equal(looks, 1);
});

test('a thing that is still on its way in is measured where it comes to stand', async () => {
  const rise = ({ page }) => page.evaluate(() => { document.querySelector('#root').innerHTML = '<p id="rising" style="position:fixed;top:300px;margin:0">Here</p>'; });
  assert.deepEqual([...(await scene(rise)).wrong], []);
});

test('a page that draws itself for a new width only slowly is not measured in the layout of the width before', async () => {
  const slow = ({ page }) => page.evaluate(() => {
    document.querySelector('#root').innerHTML = '<p style="margin:0">Here</p>';
    // As React does it: a long piece of work in many short steps, between which anything else may run.
    const { port1, port2 } = new MessageChannel();
    port1.onmessage = ({ data: left }) => {
      for (const end = performance.now() + 40; performance.now() < end;);
      if (left) port2.postMessage(left - 1); else document.querySelector('p').style.width = innerWidth < 960 ? '100px' : '900px';
    };
    new ResizeObserver(() => port2.postMessage(12)).observe(document.documentElement);
  });
  assert.deepEqual([...(await atSizes(dist, { name: 'slow', touch: true, sizes: [WIDE, PHONE, WIDE, PHONE], scene: { do: slow } })).wrong], []);
});

test('a page that says it is still drawn for the band before is waited for', async () => {
  const late = ({ page }) => page.evaluate(() => {
    document.querySelector('#root').innerHTML = '<div data-size="wide"><p style="margin:0;width:900px">Here</p></div>';
    // Longer than the check lets a page be: only the mark says that it is not there yet.
    new ResizeObserver(() => setTimeout(() => {
      document.querySelector('[data-size]').dataset.size = innerWidth >= 960 ? 'wide' : 'phone';
      document.querySelector('p').style.width = innerWidth >= 960 ? '900px' : '100px';
    }, 1500)).observe(document.documentElement);
  });
  assert.deepEqual([...(await atSizes(dist, { name: 'late', touch: true, sizes: [WIDE, PHONE], scene: { do: late } })).wrong], []);
});

test('the next field gets the cursor only when the app has seen the keyboard go and the field before has let go', async () => {
  // An app that learns of the keyboard a frame late: a field that gets the cursor before that, or straight from another one, loses it.
  const late = ({ page }) => page.evaluate(() => {
    document.querySelector('#root').innerHTML = '<input style="display:block;height:48px;font-size:16px"><input style="display:block;height:48px;font-size:16px;margin-top:8px">';
    let open = false;
    addEventListener('resize', () => { open = innerHeight < 700; });
    addEventListener('focusin', (event) => { if (open || event.relatedTarget) setTimeout(() => event.target.blur(), 50); });
  });
  const { wrong } = await atSizes(dist, { name: 'typed', touch: true, sizes: [{ ...PHONE, keyboard: true }], scene: { do: late } });
  assert.deepEqual([...wrong.keys()].filter((what) => what.includes('loses the cursor')), []);
});

test('a page that breaks does not pass because what is left of it fits, and a connection that ends is no fault', async () => {
  const broken = await scene(({ page }) => page.evaluate(() => { setTimeout(() => { throw new TypeError('rows is not iterable'); }); }));
  assert.deepEqual([...broken.wrong], [['reports an error: TypeError: rows is not iterable', ['phone']]]);
  const missing = await scene(({ page }) => page.evaluate(() => fetch('/icons/none.svg').then(() => {})));
  assert.match([...missing.wrong.keys()].join('\n'), /^reports an error: Failed to load resource: .* 404 .*$/);
  const alone = await scene(({ page, pcs }) => { pcs.mercy.online = false; return page.evaluate(() => { new WebSocket(`wss://${location.host}/ws/rpc`); }); });
  assert.deepEqual([...alone.wrong], []);
});

test('a text that nobody can read is named once for its window', async () => {
  const faint = ({ page }) => page.evaluate(() => { document.querySelector('#root').innerHTML = '<p style="margin:0;color:#ccc">faint</p>'; });
  const read = [...(await scene(faint)).wrong].filter(([what]) => what.startsWith('contrast:'));
  assert.deepEqual(read.map(([what, where]) => [what.includes('"faint"'), where]), [[true, ['390x844']]]);
});

test('the states of qa/states that no scene shows are measured too, and get the PCs of the stage', async () => {
  const scenes = await scenesToFit('overview', join(web, 'src/areas/overview/scenes.mjs'));
  assert.ok(scenes.some(({ name }) => name === 'overview/memory-loading'));
  let got;
  await scene((shown, more) => { got = Object.keys(more.pcs); });
  assert.ok(got.includes('mercy'));
});

test('a scene is measured in the windows that it is for, and in its own', () => {
  const seen = (size) => windowsOf(size ? { set: { size } } : {}).map(({ sizes, touch }) => [touch, sizes[0].width, sizes.length]);
  const [hand, computer] = windowsOf({}).map(({ sizes }) => sizes.length);
  assert.deepEqual(seen(), [[true, 390, hand], [false, 1440, computer]]);
  assert.deepEqual(seen('phone'), [[true, 390, hand]]);
  assert.deepEqual(seen('desk'), [[false, 1440, computer]]);
  assert.deepEqual(seen({ width: 1000, height: 700 }), [[false, 1000, computer + 1]]);
  assert.deepEqual(seen({ width: 700, height: 500, touch: true }), [[true, 700, hand + 1]]);
});
