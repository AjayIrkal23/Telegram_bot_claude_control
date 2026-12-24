// Direction 2, "Daylight": white sheets on frosted light, in the order of good system settings. Every row says how things stand.
import { FILES, LATELY, PCS, PLACES, RUNNING, SPLIT_TS, TRANSFER, wave } from './data.mjs';
import { button, chart, ib, icon, keyboard, logo, meter, page, pill, sign, status } from './kit.mjs';
import { claude, editor } from './shell.mjs';

const shot = (name) => `<img class="shot" src="../assets/desk-${name}.webp" alt="">`;
const PICTURE = { mercy: 'samsung', girni: 'office' };
const chevron = icon('chevron-right', 17, 1.8);
const stat = (label, value, unit, share) => `<div class="stat"><span>${label}</span><p><b>${value}</b> ${unit}</p>${meter(share)}</div>`;
const memory = (pc) => Math.round((pc.mem / pc.memOf) * 100);
const link = (name, label, value, cls = '') => `<li><button type="button" class="link ${cls}">${icon(name, 21, 1.5)}<b>${label}</b><span class="cut">${value}</span>${chevron}</button></li>`;
const links = (pc) => {
  const busy = RUNNING.filter((r) => r.pc === pc.id && r.state === 'working')[0];
  return link('device-desktop', 'Screen', pc.monitors.length > 1 ? pc.monitors.join(', ') : '1 monitor') + link('terminal-2', 'Terminal', `${busy.name}, working ${busy.since}`) + link('folder', 'Files', pc.id === 'girni' ? 'Receiving 4 files, 36 %' : 'Nothing under way');
};
const need = (pc) => (pc.alert ? link('alert-triangle', '/data is nearly full', '9 GB free', 'warn') : link('refresh', '147 updates', '18 for security'));
const head = (pc, size, more = '') => `<header class="who">${sign(pc.id, size)}<div class="grow"><b>${pc.id}</b><span class="cut">${pc.place}</span></div>${more}<span class="open">${icon('lock-open-2', 15)}${pc.open}</span></header>`;

const TABS = [['layout-dashboard', 'Overview'], ['device-desktop', 'Screen'], ['terminal-2', 'Terminal'], ['folder', 'Files'], ['adjustments-horizontal', 'Settings']];
const bar = (left, title, sub, right) => `<header class="top">${left}<div class="grow"><b class="cut">${title}</b><span class="cut">${sub}</span></div>${right}</header>`;
const back = ib('chevron-left', 'Back', '', 23);

function homePhone() {
  const sheet = (pc) => `<section class="sheet">${head(pc, 38)}<div class="stats">${stat('CPU', pc.cpu, '%', pc.cpu)}${stat('Memory', pc.mem, `of ${pc.memOf} GB`, memory(pc))}${stat('Network', pc.down, 'MB/s', pc.cpu * 1.6)}</div><ul>${links(pc)}${need(pc)}</ul></section>`;
  return `<main class="phone">${status()}<header class="title"><h1 class="grow">Your PCs</h1>${ib('history', 'Activity')}${ib('lock', 'Lock everything')}</header><div class="sheets">${sheet(PCS.mercy)}${sheet(PCS.girni)}</div>`
    + `<div class="low"><button type="button" class="search">${icon('search', 19)}Search both PCs</button></div>${pill()}</main>`;
}

const pointer = (left, top, width) => `<svg class="ptr" style="left:${left}px;top:${top}px;width:${width}px" viewBox="0 0 18 22"><path d="M1 1v16l4.4-3.8 2.8 6.3 3-1.3-2.8-6.2H14z" fill="#fff" stroke="#111"/></svg>`;
function screenPhone(big) {
  const pick = PCS.mercy.monitors.map((m, i) => button(i ? '' : 'on', m)).join('');
  return `<main class="phone screen" style="--pad:${big ? '75%' : '50%'}">${status()}${bar(back + sign('mercy', 32), 'mercy', 'Direct, 38 ms', ib('arrows-maximize', 'Full screen'))}`
    + `<div class="split"><div class="stage"><div class="fit">${shot('samsung')}${big ? pointer(208, 82, 10) : pointer(262, 104, 13)}</div>${big ? '' : `<div class="seg">${pick}</div>`}</div>`
    + `<div class="edge${big ? ' held' : ''}" role="separator" tabindex="0" aria-label="Edge between picture and mouse area"><i></i></div><div class="pad"><p>One finger moves, two scroll</p><i class="wheel"></i><div class="clicks">${button('', 'Left')}${button('hold', `${icon('lock', 17)}Hold`)}${button('', 'Right')}</div></div></div>`
    + `<nav class="tools">${[['keyboard', 'Keyboard'], ['clipboard', 'Clipboard'], ['command', 'Keys'], ['headphones', 'Listen'], ['dots', 'More']].map(([i, t]) => button('', `${icon(i, 23, 1.5)}<span>${t}</span>`)).join('')}</nav>${pill()}</main>`;
}

const arrow = (dir) => icon(`arrow-${dir}`, 18, 1.8);
const KEYS = [['Esc', '/', '-', '|', '~', arrow('up'), '⋯'], ['Tab', 'Ctrl', 'Alt', 'Paste', arrow('left'), arrow('down'), arrow('right')]];
const terminalPhone = () => `<main class="phone typing">${status()}${bar(back + sign('mercy', 30), 'claude', '~/assist, working 4 min', ib('copy', 'Terminals: 3') + ib('dots', 'More'))}<div class="term paper">${claude(51, { long: true })}</div>`
  + `<div class="keys">${KEYS.map((row) => `<div>${row.map((k) => button(k === 'Ctrl' ? 'on' : '', k)).join('')}</div>`).join('')}</div>${keyboard()}</main>`;

const fileRow = (f) => `<li>${icon(f.icon, 24, 1.4)}<span class="grow"><b class="cut" title="${f.name}">${f.name}</b><em>${f.size}, ${f.at}</em></span>${ib('dots', `More for ${f.name}`, '', 19)}</li>`;
const coming = () => TRANSFER.files.slice(2).map((f) => `<li class="${f.state}">${icon('movie', 24, 1.4)}<span class="grow"><b class="cut">${f.name}</b><em>${f.state === 'runs' ? `${f.size}, ${f.percent} %` : `${f.size}, waits`}</em>${meter(f.percent ?? 0, 'run')}</span>${ib('x', `Cancel ${f.name}`, '', 18)}</li>`).join('');
const filesPhone = () => `<main class="phone files">${status()}${bar(back + sign('girni', 32), 'Gate_5', 'girni, ~/NVR-Exports', ib('search', 'Search') + ib('plus', 'New folder or upload'))}`
  + `<section class="going"><div class="grow"><b>${TRANSFER.title}</b><span>${TRANSFER.speed}, ${TRANSFER.left}</span></div><strong>${TRANSFER.percent} %</strong>${ib('player-pause', 'Pause')}${meter(TRANSFER.percent, 'run')}</section>`
  + `<ul class="list sheet">${coming()}${FILES.slice(0, 8).map(fileRow).join('')}</ul><nav class="tabs">${TABS.map(([i, t]) => button(t === 'Files' ? 'on' : '', `${icon(i, 23, 1.5)}<span>${t}</span>`)).join('')}</nav>${pill()}</main>`;

// ---- Computer

const SECTIONS = TABS.map(([i, t]) => [i, t]);
const side = (pc, on) => `<nav class="side"><header>${logo(22)}<b>Assist</b></header><button type="button" class="search">${icon('search', 17)}Search<kbd>Ctrl K</kbd></button>${button(on === 'home' ? 'item on' : 'item', `${icon('layout-grid', 19, 1.5)}Your PCs`)}`
  + `${['mercy', 'girni'].map((id) => `<h2>${sign(id, 20)}${id}</h2>${SECTIONS.map(([i, t]) => button(pc === id && on === t ? 'item on' : 'item', `${icon(i, 19, 1.5)}${t}`)).join('')}`).join('')}<span class="grow"></span>`
  + `${button('item', `${icon('history', 19, 1.5)}Activity`)}${button('item', `${icon('devices', 19, 1.5)}Paired devices`)}${button('item', `${icon('lock', 19, 1.5)}Lock everything`)}</nav>`;
const slim = (pc, on) => `<nav class="side slim">${logo(24)}${ib('search', 'Search')}${ib('layout-grid', 'Your PCs')}${['mercy', 'girni'].map((id) => `<span class="grp ${pc === id ? 'mine' : ''}">${sign(id, 26)}${pc === id ? SECTIONS.map(([i, t]) => ib(i, t, t === on ? 'on' : '', 21, 1.5)).join('') : ''}</span>`).join('')}<span class="grow"></span>${ib('history', 'Activity')}${ib('lock', 'Lock everything')}</nav>`;

function homeDesk() {
  const graph = (label, value, unit, values, second) => `<div class="graph"><span>${label}</span><p><b>${value}</b> ${unit}</p><div class="spark">${chart(values, { h: 44, second })}</div></div>`;
  const sheet = (pc, seed) => `<section class="sheet pc">${head(pc, 42)}<div class="body"><button type="button" class="thumb" aria-label="Open the screen of ${pc.id}">${shot(PICTURE[pc.id])}</button><div class="graphs">${graph('CPU', pc.cpu, '%', wave(seed, 40, pc.cpu, 22))}${graph('Memory', pc.mem, `of ${pc.memOf} GB`, wave(seed + 3, 40, memory(pc), 4))}`
    + `${graph('Network', pc.down, `MB/s, up ${pc.up}`, wave(seed + 6, 40, 34, 34), wave(seed + 8, 40, 14, 12))}${graph('Graphics', pc.gpu, `%, ${pc.temp} °C`, wave(seed + 11, 40, pc.gpu, 12))}</div></div><ul>${links(pc)}${need(pc)}</ul></section>`;
  const run = RUNNING.map((r) => `<li>${sign(r.pc, 20)}<b>${r.name}</b>${r.root ? '<em class="root">root</em>' : ''}<code class="grow cut">${r.path}</code><span>${r.state}, ${r.since}</span></li>`).join('') + `<li><button type="button" class="new">${icon('plus', 20)}New terminal</button></li>`;
  const late = LATELY.map((l) => `<li>${sign(l.pc, 20)}<b class="grow cut">${l.what}</b><span>${l.by}</span><time>${l.at}</time></li>`).join('');
  return `<main class="wide">${side('', 'home')}<div class="content"><h1>Your PCs</h1><div class="two">${sheet(PCS.mercy, 1)}${sheet(PCS.girni, 2)}</div><div class="two rest"><section class="sheet plain"><h2>Terminals</h2><ul>${run}</ul></section><section class="sheet plain"><h2>Lately</h2><ul>${late}</ul></section></div></div></main>`;
}

function screenDesk() {
  const film = PCS.mercy.monitors.map((m, i) => `<button type="button" class="${i ? '' : 'on'}">${shot(m.toLowerCase())}<span>${m}</span></button>`).join('');
  const toggle = (name, on) => `<li><span class="grow">${name}</span><button type="button" class="switch ${on ? 'on' : ''}" role="switch" aria-checked="${on}" aria-label="${name}"><i></i></button></li>`;
  return `<main class="wide live">${slim('mercy', 'Screen')}<div class="content"><header class="bar">${sign('mercy', 30)}<b>mercy</b><span>Samsung, direct, 38 ms</span><span class="grow"></span><span class="note">${icon('keyboard', 18)}Keyboard goes to mercy</span>${ib('arrows-maximize', 'Full screen')}</header>`
    + `<div class="fit">${shot('samsung')}</div><div class="film">${film}</div></div><div class="vedge" role="separator" tabindex="0" aria-label="Width of the panel"><i></i></div>`
    + `<aside class="panel"><h2>Picture</h2><div class="seg">${button('on', 'Auto')}${button('', 'Sharp')}${button('', 'Smooth')}</div><h2>Keys the browser keeps</h2><div class="grid">${['Alt + Tab', 'Super', 'Ctrl + W', 'Ctrl + Alt + T', 'Print', 'Lock'].map((k) => button('btn', k)).join('')}</div>`
    + `<h2>Clipboard</h2><div class="grid">${button('btn', 'Paste to PC')}${button('btn', 'Copy from PC')}</div><h2>Input and sound</h2><ul class="sheet">${toggle('Listen', false)}${toggle('Relative mouse', false)}${toggle('⌘ acts as Ctrl', true)}</ul></aside></main>`;
}

function terminalDesk() {
  const list = RUNNING.map((r, i) => `<li class="${i ? '' : 'on'}">${sign(r.pc, 22)}<span class="grow"><b>${r.name}${r.root ? '<em class="root">root</em>' : ''}</b><code>${r.path}</code></span><em>${r.since}</em></li>`).join('');
  return `<main class="wide work">${slim('mercy', 'Terminal')}<section class="terms"><header><b class="grow">Terminals</b>${ib('plus', 'New terminal')}</header><ul>${list}</ul></section><section class="desk-sheet"><div class="ptabs">${button('on', `split.ts<i class="dot"></i>`)}${button('', 'prefs.ts')}<span class="grow"></span>${ib('search', 'Find', '', 18)}${ib('layout-columns', 'Split', '', 18)}</div>`
    + `<div class="find">${icon('search', 16)}<b>share</b><em>3 of 9</em>${ib('chevron-up', 'Previous', '', 17)}${ib('chevron-down', 'Next', '', 17)}${ib('x', 'Close', '', 17)}</div><div class="code">${editor(SPLIT_TS, { find: 'share', found: 3, current: 22, changed: [12, 13, 14] })}</div><footer><span>Ln 22, Col 29</span><span class="grow"></span><span>TypeScript</span></footer></section>`
    + `<div class="vedge" role="separator" tabindex="0" aria-label="Width of the panes"><i></i></div><section class="desk-sheet"><div class="ptabs">${button('on', 'claude')}<span class="path">~/assist</span><span class="grow"></span>${ib('history', 'History', '', 18)}${ib('dots', 'More', '', 18)}</div><div class="term">${claude(66, { long: true })}</div></section></main>`;
}

const filesDesk = () => `<main class="wide filing">${side('girni', 'Files')}<div class="content"><header class="bar">${ib('chevron-left', 'Back')}<nav>${PLACES[1].name}${icon('chevron-right', 15)}<b>Gate_5</b></nav><span class="grow"></span>${ib('search', 'Search')}${ib('folder-plus', 'New folder')}${button('btn go', `${icon('upload', 18)}Upload`)}</header>`
  + `<div class="row"><ul class="places">${PLACES.map((p) => `<li>${button(p.on ? 'item on' : 'item', `${icon(p.icon, 19, 1.5)}${p.name}`)}</li>`).join('')}</ul><section class="sheet tbl"><table><thead><tr><th>Name</th><th>Size</th><th>Changed</th><th></th></tr></thead><tbody>${FILES.map((f) => `<tr><td><span>${icon(f.icon, 20, 1.4)}<b class="cut" title="${f.name}">${f.name}</b></span></td><td>${f.size}</td><td>${f.at}</td><td>${ib('dots', `More for ${f.name}`, '', 18)}</td></tr>`).join('')}</tbody></table></section></div>`
  + `<section class="shelf"><div class="sum"><b>${TRANSFER.title}</b><span>${TRANSFER.speed}, ${TRANSFER.left}</span></div>${TRANSFER.files.map((f) => `<div class="one ${f.state}"><p>${f.state === 'done' ? icon('check', 16, 2) : ''}<b class="cut">${f.name}</b></p><span>${f.size}${f.state === 'waits' ? ', waits' : ''}</span>${meter(f.state === 'done' ? 100 : f.percent ?? 0, 'run')}</div>`).join('')}${ib('player-pause', 'Pause')}${ib('x', 'Cancel')}</section></div></main>`;

const make = (size, short) => (name, body, pc) => [`d2-${name}-${short}`, page({ dir: 2, name, size, pc, title: `2 Daylight, ${name}`, body })];
const phone = make('on-phone', 'phone');
const desk = make('on-desk', 'desk');
export const pages = () => [
  phone('home', homePhone()), phone('screen', screenPhone(false), 'mercy'), phone('screen2', screenPhone(true), 'mercy'), phone('terminal', terminalPhone(), 'mercy'), phone('files', filesPhone(), 'girni'),
  desk('home', homeDesk()), desk('screen', screenDesk(), 'mercy'), desk('terminal', terminalDesk(), 'mercy'), desk('files', filesDesk(), 'girni'),
];
