// The finished "Workbench" on the phone: Home, live screen at two places of the edge, terminal, editor, files.
import { FILES, PCS, RUNNING, SPLIT_TS, TRANSFER } from './data.mjs';
import { claude, editor } from './shell.mjs';
import { act, bar, btn, ic, keyboard, logo, page, PICTURE, pill, pointer, SECTIONS, shot, sign, status, when } from './w-kit.mjs';

const back = act('chevron-left', 'Back');
const name = (pc, more = '') => `<div class="name grow">${sign(pc, 24)}<b>${pc}</b>${more}</div>`;

export const terminals = (list) => list.map((r) => `<li><b>${r.name}</b>${r.root ? '<span class="root">root</span>' : ''}<span class="mono cut grow">${r.pc} ${r.path}</span><span class="end">${r.state === 'idle' ? 'idle' : r.since}</span></li>`).join('');
const NEEDS = '<li><b class="needs grow">Disk almost full</b><span class="hint">girni, 9 GB left</span></li><li><b class="grow">147 updates</b><span class="hint">mercy, 18 for security</span></li>';

function home() {
  const one = (pc) => `<div><button type="button" class="pic" aria-label="Screen of ${pc.id}">${shot(PICTURE[pc.id])}<span class="open over">Screen</span></button><div class="who">${sign(pc.id, 24)}<b>${pc.id}</b></div><p>${pc.place.replace(', shared', '')}</p><div class="go">${btn('Terminal')}${btn('Files')}</div></div>`;
  const row = (label, a, b) => `<div>${label}<span class="mono">${a}</span></div><div><span class="mono">${b}</span></div>`;
  return `<main class="phone">${status()}<header class="top"><span class="mark grow">${logo(20)}</span>${act('history', 'Activity')}${act('lock', 'Lock everything')}</header>`
    + `<div class="scroll"><div class="pair">${one(PCS.mercy)}${one(PCS.girni)}</div><section><h2>Needs you</h2><ul class="rows">${NEEDS}</ul></section>`
    + `<section class="figs"><h2 style="display:flex">Load<span>mercy</span></h2><h2 style="display:flex">girni</h2>${row('CPU', '12 %', '34 %')}${row('Memory', '47 %', '57 %')}${row('Network', '2.1 MB/s', '11.4 MB/s')}</section>`
    + `<section><h2>Terminals</h2><ul class="rows">${terminals(RUNNING)}</ul></section></div><button type="button" class="find-all glass">${ic('search')}Search</button><div class="under">${pill()}</div></main>`;
}

const headOf = (cls) => `<header class="top ${cls}">${back}${name('mercy', `<button type="button" class="which" aria-label="Another monitor">Samsung${ic('chevron-down')}</button>`)}${act('arrows-maximize', 'Full screen')}</header>`;
// When the picture is large it runs up to the edge of the phone, and the line above lies on it as glass.
function screen(close) {
  const stage = close
    ? `<div class="stage close">${shot('samsung')}${pointer(190, 268, 17)}<button type="button" class="map over" aria-label="Whole picture"><span>${shot('samsung')}<i></i></span></button></div>`
    : `<div class="stage"><div class="fit">${shot('samsung')}${pointer(268, 104, 13)}</div></div>`;
  return `<main class="phone" style="--pad:${close ? '17%' : 'calc(100% - 100vw * 9 / 16)'}">${close ? `<div class="on-pic">${status()}</div>${headOf('topbar2 over')}` : status() + headOf('')}`
    + `<div class="split">${stage}<div class="edge${close ? ' held' : ''}" role="separator" tabindex="0" aria-label="Edge between picture and mouse area"><i></i></div><div class="plate"><button type="button">Left</button><button type="button">Right</button></div></div>`
    + `<nav class="tools">${['Keyboard', 'Clipboard', 'Drag', 'Keys', 'More'].map((t) => `<button type="button">${t}</button>`).join('')}</nav>${pill()}</main>`;
}

const keys = (list, on) => `<div class="keys">${list.map((k) => `<button type="button" class="${k === on ? 'on' : ''}"${/^arrow/.test(k) ? ` aria-label="${k.slice(6)}"` : ''}>${/^arrow/.test(k) ? ic(k) : /^\w/.test(k) ? k : `<span class="mono">${k}</span>`}</button>`).join('')}</div>`;
const terminal = () => `<main class="phone">${status()}<header class="top">${back}${sign('mercy', 24)}<nav class="names grow"><button type="button" class="on">claude</button><button type="button">build</button><button type="button" class="root">journalctl</button></nav>${act('plus', 'New terminal')}</header>`
  + `<div class="term sheet">${claude(60, { long: true })}</div>${keys(['esc', 'tab', 'ctrl', 'alt', 'arrow-left', 'arrow-down', 'arrow-up', 'arrow-right'], 'ctrl')}${keyboard()}</main>`;

const edit = () => `<main class="phone">${status()}<header class="top">${back}<div class="two grow"><b>split.ts</b><span class="cut">mercy, src/screen</span></div>${act('search', 'Find')}${btn('Save', 'main')}</header>`
  + `<div class="code page">${editor(SPLIT_TS, { current: 14, changed: [12, 13, 14], from: 1 }).replace(/(<div class="cl cur[^>]*>.*?)<\/code>/, '$1<u class="caret"></u></code>').split('<div class="cl').slice(9).map((l) => `<div class="cl${l}`).join('')}</div>`
  + `${keys(['tab', '{', '}', '(', ')', '[', ']', '='])}${keyboard()}</main>`;

export const fileRow = (f, on) => `<li class="${on ? 'on' : ''}">${ic(f.icon === 'folder' ? 'folder' : 'file')}<b class="cut grow" title="${f.name}">${f.name}</b><span>${f.size.replace('files', 'items')}</span><em>${when(f.at)}</em></li>`;
const files = () => `<main class="phone">${status()}<header class="top">${back}${sign('girni', 24)}<div class="two grow" style="padding-left:8px"><b>Gate_5</b><span class="cut">girni, NVR-Exports</span></div>${act('search', 'Search')}${act('plus', 'Upload or new folder')}</header>`
  + `<ul class="files">${FILES.map((f) => fileRow(f)).join('')}</ul><div class="dock glass"><section class="move" style="margin:0"><p><b>2 of 4 files on girni</b><span class="hint">4 min left</span>${act('player-pause', 'Pause')}</p>${bar(TRANSFER.percent)}<small class="cut">training-clip-014.mp4, 744 MB of 1.2 GB</small></section>`
  + `<nav class="tabs">${SECTIONS.map((s) => `<button type="button" class="${s === 'Files' ? 'on' : ''}">${s}</button>`).join('')}</nav></div></main>`;

export const phones = (theme = 'dark') => [['home', home()], ['screen', screen(false)], ['screen2', screen(true)], ['terminal', terminal()], ['edit', edit()], ['files', files()]]
  .map(([n, body]) => [`w-${n}${theme === 'light' ? '-light' : ''}-phone`, page({ name: n, size: 'phone', body, theme })]);
