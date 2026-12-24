// The finished "Workbench" on a computer: Home, live screen, editor with terminals, files of both PCs.
import { FILES, HOME_FILES, LATELY, PCS, RUNNING, SPLIT_TS, TRANSFER, wave } from './data.mjs';
import { claude, editor, shell } from './shell.mjs';
import { act, bar, btn, chart, ic, logo, page, PICTURE, SECTIONS, shot, sign } from './w-kit.mjs';
import { fileRow, terminals } from './w-phone.mjs';

const PCNAMES = ['mercy', 'girni'];
export const head = (pc, on) => `<header class="line">${logo(20)}<nav class="names pcs"><button type="button" class="${pc ? '' : 'on'}">Home</button>${PCNAMES.map((id) => `<button type="button" class="${pc === id ? 'on' : ''}">${sign(id, 20)}${id}</button>`).join('')}</nav>`
  + `${on ? `<nav class="names">${SECTIONS.map((s) => `<button type="button" class="${s === on ? 'on' : ''}">${s}</button>`).join('')}</nav>` : ''}<span class="grow"></span><button type="button" class="ask">${ic('search')}Search<kbd>Ctrl K</kbd></button>${act('history', 'Activity')}${act('lock', 'Lock everything')}</header>`;
export const foot = (left, right) => `<footer class="foot">${left.map((t) => `<span>${t}</span>`).join('')}<span class="grow"></span>${right.map((t) => `<span>${t}</span>`).join('')}</footer>`;
const vedge = (label) => `<div class="vedge" role="separator" tabindex="0" aria-label="${label}"><i></i></div>`;

function home() {
  const row = (label, value) => `<li><span class="grow">${label}</span><span class="mono">${value}</span></li>`;
  const one = (pc, seed) => `<section class="pc"><button type="button" class="pic" aria-label="Screen of ${pc.id}">${shot(PICTURE[pc.id])}<span class="open over">Screen</span></button><div class="who">${sign(pc.id, 32)}<div class="grow"><b>${pc.id}</b><span class="hint">${pc.place}</span></div></div>`
    + `<div class="go">${btn('Terminal')}${btn('Files')}${btn('Settings')}</div><div class="course"><span class="grow">CPU <span class="hint">last 10 minutes, highest ${pc.cpu * 2 + 13} %</span></span><b>${pc.cpu} %</b><div>${chart(wave(seed, 90, pc.cpu, 22), { w: 500, h: 112, fill: false, dot: false })}</div></div>`
    + `<ul class="table">${row('Memory', `${Math.round((pc.mem / pc.memOf) * 100)} %`)}${row('Graphics', `${pc.gpu} %`)}${row('Temperature', `${pc.temp} °C`)}${row('Network', `${pc.down} MB/s`)}${row('Disk', pc.alert ? '9 GB free' : '700 GB free')}</ul></section>`;
  return `<main class="wide">${head('', '')}<div class="home">${one(PCS.mercy, 1)}${one(PCS.girni, 2)}<aside><section><h2>Needs you</h2><ul class="rows"><li><b class="needs grow">Disk almost full</b><span class="hint">girni</span></li><li><b class="grow">147 updates</b><span class="hint">mercy</span></li></ul></section>`
    + `<section><h2>Terminals</h2><ul class="rows">${terminals(RUNNING)}</ul></section><section><h2>Transfer</h2><div class="move"><p><b>2 of 4 files on girni</b><span class="hint">4 min left</span></p>${bar(TRANSFER.percent)}</div></section>`
    + `<section><h2>Activity</h2><ul class="rows">${LATELY.map((l) => `<li><span class="cut grow">${l.what}</span><span class="end mono">${l.at}</span></li>`).join('')}</ul></section></aside></div>${foot(['mercy direct, 38 ms', 'girni direct, 44 ms'], ['Locks in 27 min'])}</main>`;
}

function screen() {
  const small = PCS.mercy.monitors.map((m, i) => `<button type="button" class="${i ? '' : 'on'}"><span class="pic">${shot(m.toLowerCase())}</span>${m}</button>`).join('');
  const line = (label, on) => `<li><span class="grow">${label}</span><button type="button" class="switch ${on ? 'on' : ''}" role="switch" aria-checked="${on}" aria-label="${label}"><i></i></button></li>`;
  return `<main class="wide">${head('mercy', 'Screen')}<div class="tiles"><section class="live"><div class="pic">${shot('samsung')}</div><div class="film">${small}<span class="grow"></span>${btn('Full screen')}</div></section>${vedge('Width of the panel')}`
    + `<aside class="panel"><section><h2>Picture</h2><div class="seg"><button type="button" class="on">Auto</button><button type="button">Sharp</button><button type="button">Smooth</button></div></section><section><h2>Send keys</h2><div class="grid">${['Alt + Tab', 'Super', 'Ctrl + W', 'Ctrl + Alt + T', 'Print', 'Lock'].map((k) => btn(k)).join('')}</div></section>`
    + `<section><h2>Clipboard</h2><div class="grid">${btn('Paste to PC')}${btn('Copy from PC')}</div></section><section><h2>Input</h2><ul class="rows">${line('Relative mouse', false)}${line('⌘ as Ctrl', true)}</ul></section><section><h2>Sound</h2><ul class="rows">${line('Listen', false)}</ul></section></aside></div>${foot(['Keyboard goes to mercy'], ['Samsung, 1920 × 1080', 'Direct, 38 ms', 'Locks in 27 min'])}</main>`;
}

const tile = (title, path, body, cls = '') => `<section class="tile ${cls}"><header><b>${title}</b><span class="mono">${path}</span><span class="grow"></span>${act('arrows-maximize', 'Only this one')}${act('x', 'Close')}</header>${body}</section>`;
function terminal() {
  const list = RUNNING.map((r, i) => `<li class="${i < 2 ? 'on' : ''}"><button type="button"><b>${r.name}${r.root ? ' <span class="root">root</span>' : ''}</b><span class="mono cut">${r.pc} ${r.path}</span></button></li>`).join('');
  return `<main class="wide">${head('mercy', 'Terminal')}<div class="tiles work"><nav class="terms"><header><b class="grow">Terminals</b>${act('plus', 'New terminal')}</header><ul>${list}</ul></nav>`
    + `<section class="tile ed"><header class="files-open"><button type="button" class="on">split.ts<span class="hint"> edited</span></button><button type="button">prefs.ts</button><span class="grow"></span>${btn('Save', 'main')}</header><div class="find glass">${ic('search')}<b class="mono">share</b><span class="hint">3 of 9</span>${act('chevron-up', 'Previous')}${act('chevron-down', 'Next')}${act('x', 'Close')}</div>`
    + `<div class="code">${editor(SPLIT_TS, { find: 'share', found: 3, current: 22, changed: [12, 13, 14] })}</div></section>${vedge('Width of the tiles')}<div class="stack">${tile('claude', '~/assist', `<div class="term">${claude(76, { long: true })}</div>`, 'tall')}${tile('build', '~/assist/web', `<div class="term">${shell({ short: true })}</div>`)}</div></div>`
    + `${foot(['mercy', 'split-edge, 2 ahead'], ['Line 22, column 29', 'TypeScript', 'Locks in 27 min'])}</main>`;
}

function files() {
  const side = (id, path, name, list) => `<section class="side"><header>${sign(id, 24)}<b>${name}</b><span class="mono cut">${id} ${path}</span><span class="grow"></span>${act('search', 'Search')}${act('plus', 'New folder')}${act('dots', 'More')}</header><ul class="files"><li class="names-row"><span class="grow">Name</span><span>Size</span><em>Changed</em></li>${list.map((f) => fileRow(f, f.on)).join('')}</ul></section>`;
  const there = [...FILES.slice(0, 2), ...HOME_FILES.slice(3, 5).map((f) => ({ ...f, at: 'Today 14:31', on: false })), ...FILES.slice(2)];
  return `<main class="wide">${head('girni', 'Files')}<div class="tiles filing">${side('mercy', '~', 'Downloads', HOME_FILES)}${vedge('Width of the lists')}${side('girni', '~/NVR-Exports', 'Gate_5', there)}`
    + `<div class="float glass"><span>4 selected</span>${btn('Copy to girni', 'main')}${btn('Move to girni')}${btn('Rename')}${btn('Trash')}</div></div><section class="going"><b>2 of 4 files on girni</b><span class="hint cut">training-clip-014.mp4</span>${bar(TRANSFER.percent)}<span class="hint">4 min left</span>${act('player-pause', 'Pause')}${act('x', 'Cancel')}</section>`
    + `${foot(['mercy, 700 GB free', 'girni, 9 GB free'], ['Locks in 27 min'])}</main>`;
}

export const desks = (theme = 'dark') => [['home', home()], ['screen', screen()], ['terminal', terminal()], ['files', files()]]
  .map(([n, body]) => [`w-${n}${theme === 'light' ? '-light' : ''}-desk`, page({ name: n, size: 'desk', body, theme })]);
