// Direction 3, "Workbench": one smoked pane, no cards. Hairlines divide it into tiles, both PCs stand side by side.
import { FILES, HOME_FILES, LATELY, PCS, RUNNING, SPLIT_TS, TRANSFER, wave } from './data.mjs';
import { button, chart, ib, icon, keyboard, logo, page, pill, sign, status } from './kit.mjs';
import { claude, editor, shell } from './shell.mjs';

const shot = (name, style = '') => `<img class="shot" src="../assets/desk-${name}.webp" alt="" style="${style}">`;
const memory = (pc) => (pc.mem / pc.memOf) * 100;
const pointer = (left, top, width) => `<svg class="ptr" style="left:${left}px;top:${top}px;width:${width}px" viewBox="0 0 18 22"><path d="M1 1v16l4.4-3.8 2.8 6.3 3-1.3-2.8-6.2H14z" fill="#fff" stroke="#111"/></svg>`;
const MEASURES = [
  ['CPU', '%', (pc, s) => [pc.cpu, '', wave(s, 40, pc.cpu, 22)]],
  ['Memory', 'GB', (pc, s) => [pc.mem, `of ${pc.memOf}`, wave(s + 3, 40, memory(pc), 4)]],
  ['Network', 'MB/s', (pc, s) => [pc.down, `up ${pc.up}`, wave(s + 6, 40, 34, 34), wave(s + 8, 40, 14, 12)]],
  ['Graphics', '%', (pc, s) => [pc.gpu, `${pc.temp} °C`, wave(s + 11, 40, pc.gpu, 12)]],
  ['Disk', '%', (pc) => [pc.disk, pc.alert ? '9 GB free' : '700 GB free', null, null, pc.alert]],
];
const cell = ([value, unit, values, second, alert], h = 30) => `<div class="cell${alert ? ' warn' : ''}">${values ? `<div class="spark">${chart(values, { h, second, dot: false })}</div>` : ''}<b>${value}</b><span>${unit}</span></div>`;
const DOORS = [['device-desktop', 'Screen', (pc) => pc.screenText], ['terminal-2', 'Terminal', (pc) => `${RUNNING.filter((r) => r.pc === pc.id).length} open`], ['folder', 'Files', (pc) => (pc.id === 'girni' ? '4 coming' : 'No transfer')]];
const runs = (list) => list.map((r) => `<li>${sign(r.pc, 18)}<b>${r.name}</b>${r.root ? '<em class="root">root</em>' : ''}<code class="cut grow">${r.path}</code><span class="${r.state}">${r.state === 'working' ? '<i></i>' : ''}${r.since}</span></li>`).join('');

function homePhone() {
  const pcs = [PCS.mercy, PCS.girni];
  return `<main class="phone">${status()}<header class="top">${logo(20)}<b class="grow">Assist</b>${ib('history', 'Activity')}${ib('lock', 'Lock everything')}</header>`
    + `<div class="matrix"><span></span>${pcs.map((pc) => `<header class="${pc.id}">${sign(pc.id, 24)}<div><b>${pc.id}</b><span>${icon('lock-open-2', 13)}${pc.open}</span></div></header>`).join('')}`
    + `${MEASURES.map(([name, unit, read]) => `<h3>${name}<small>${unit}</small></h3>${pcs.map((pc, i) => cell(read(pc, i + 1))).join('')}`).join('')}`
    + `${DOORS.map(([i, name, count]) => `<h3>${name}</h3>${pcs.map((pc) => button('door', `${icon(i, 20)}<span>${count(pc)}</span>${icon('chevron-right', 16)}`, `${name} of ${pc.id}`)).join('')}`).join('')}</div>`
    + `<ul class="runs">${runs(RUNNING)}<li>${sign('girni', 18)}<b class="warn">/data is nearly full</b><span class="grow"></span><span>9 GB free</span></li></ul><button type="button" class="ask">${icon('search', 18)}Search or run a command</button>${pill()}</main>`;
}

const edge = (held) => `<div class="edge${held ? ' held' : ''}" role="separator" tabindex="0" aria-label="Edge between picture and mouse area"><i></i></div>`;
function screenPhone(close) {
  const stage = close
    ? `<div class="stage close">${shot('samsung')}${pointer(190, 268, 17)}<div class="map">${shot('samsung')}<i></i></div></div>`
    : `<div class="stage"><div class="fit">${shot('samsung')}${pointer(268, 104, 13)}</div></div>`;
  return `<main class="phone screen" style="--pad:${close ? '17%' : '50%'}">${status()}<header class="top">${ib('chevron-left', 'Back')}${sign('mercy', 24)}<b>mercy</b><span class="grow">direct 38 ms</span>${ib('arrows-maximize', 'Full screen')}</header>`
    + `<div class="mons">${PCS.mercy.monitors.map((m, i) => button(i ? '' : 'on', m)).join('')}${button('', 'All')}</div>`
    + `<div class="split">${stage}${edge(close)}<div class="pad">${close ? '' : '<p>One finger moves, two scroll</p><i class="wheel"></i>'}<div class="clicks">${button('', 'Left')}${button('hold', 'Hold')}${button('', 'Right')}</div></div></div>`
    + `<nav class="tools">${[['keyboard', 'Keyboard'], ['clipboard', 'Clipboard'], ['command', 'Keys'], ['headphones', 'Listen'], ['dots', 'More']].map(([i, t]) => ib(i, t, '', 22, 1.5)).join('')}</nav>${pill()}</main>`;
}

const KEYS = [['esc', '~'], ['tab', '|'], ['ctrl', '/'], ['alt', '-'], ['paste', '*']];
const ARROWS = ['left', 'down', 'up', 'right'];
const terminalPhone = () => `<main class="phone typing">${status()}<nav class="ttabs">${ib('chevron-left', 'Back')}${sign('mercy', 22)}${button('on', 'claude')}${button('', 'build')}${button('root', 'journalctl')}<span class="grow"></span>${ib('plus', 'New terminal')}</nav>`
  + `<div class="term sheet">${claude(60, { long: true })}</div><div class="keys">${KEYS.map(([k, up]) => button(k === 'ctrl' ? 'on' : '', `<small>${up}</small>${k}`)).join('')}${ARROWS.map((a) => button('arr', icon(`arrow-${a}`, 18, 1.8), a)).join('')}</div>${keyboard()}</main>`;

const NAV = [['layout-dashboard', 'Overview'], ['device-desktop', 'Screen'], ['terminal-2', 'Terminal'], ['folder', 'Files'], ['adjustments-horizontal', 'Settings']];
const queue = () => TRANSFER.files.map((f) => `<li class="${f.state}" style="--done:${f.state === 'done' ? 100 : f.percent ?? 0}%"><b class="cut grow">${f.name}</b><span>${f.size}</span><em>${f.state === 'done' ? icon('check', 16, 2) : f.state === 'waits' ? 'waits' : `${f.percent} %`}</em></li>`).join('');
const moving = (more = '') => `<section class="queue"><header><b class="grow">${TRANSFER.title}</b><span>${TRANSFER.speed}, ${TRANSFER.left}</span>${more}${ib('player-pause', 'Pause')}</header><ul>${queue()}</ul></section>`;
const row = (f, on) => `<li class="${on ? 'on' : ''}">${icon(f.icon, 18, 1.5)}<b class="cut grow" title="${f.name}">${f.name}</b><span>${f.size}</span><em>${f.at.replace('Today ', '').replace('Yesterday 18:22', '22 Dec').replace('Yesterday 21:40', '22 Dec').replace(/ \d\d:\d\d$/, '')}</em></li>`;
const filesPhone = () => `<main class="phone files">${status()}<header class="top">${ib('chevron-left', 'Back')}${sign('girni', 24)}<span class="grow cut">~/NVR-Exports/<b>Gate_5</b></span>${ib('search', 'Search')}${ib('plus', 'New folder or upload')}</header>`
  + `<ul class="list">${FILES.slice(0, 11).map((f) => row(f)).join('')}</ul>${moving()}<nav class="tabs">${NAV.map(([i, t]) => button(t === 'Files' ? 'on' : '', `${icon(i, 21, 1.5)}<span>${t}</span>`)).join('')}</nav>${pill()}</main>`;

// ---- Computer

const head = (pc, middle, right = '') => `<header class="line">${logo(19)}<nav>${['mercy', 'girni'].map((id) => button(pc === id ? 'on' : '', `${sign(id, 20)}${id}`)).join('')}</nav>${middle}<button type="button" class="ask">${icon('search', 16)}Search or run a command<kbd>Ctrl K</kbd></button>${right}${ib('history', 'Activity', '', 18)}${ib('lock', 'Lock everything', '', 18)}</header>`;
const doors = (on) => `<nav class="doors">${NAV.map(([, t]) => button(t === on ? 'on' : '', t)).join('')}</nav>`;
const foot = (parts) => `<footer class="foot">${parts.map((p) => (p === '-' ? '<i class="grow"></i>' : `<span>${p}</span>`)).join('')}</footer>`;

function homeDesk() {
  const pcs = [PCS.mercy, PCS.girni];
  const PICTURE = { mercy: 'samsung', girni: 'office' };
  return `<main class="wide">${head('', '<span class="grow"></span>')}<div class="tiles home"><section class="matrix"><span></span>${pcs.map((pc) => `<header class="${pc.id}">${sign(pc.id, 28)}<div><b>${pc.id}</b><span>${pc.place}, ${pc.link}</span></div><i class="grow"></i><span>${icon('lock-open-2', 14)}${pc.open}</span></header>`).join('')}`
    + `<h3>Screen</h3>${pcs.map((pc) => `<button type="button" class="view" aria-label="Screen of ${pc.id}">${shot(PICTURE[pc.id])}</button>`).join('')}${MEASURES.map(([name, unit, read]) => `<h3>${name}<small>${unit}</small></h3>${pcs.map((pc, i) => cell(read(pc, i + 1), 40)).join('')}`).join('')}`
    + `<h3>Open</h3>${pcs.map((pc) => `<div class="cell go">${button('', `${icon('terminal-2', 18)}Terminal`)}${button('', `${icon('folder', 18)}Files`)}${button('', `${icon('adjustments-horizontal', 18)}Settings`)}</div>`).join('')}</section>`
    + `<div class="stack"><section><h2>Terminals${ib('plus', 'New terminal', '', 17)}</h2><ul class="runs">${runs(RUNNING)}</ul></section><section><h2>Needs you</h2><ul class="runs need"><li>${sign('girni', 18)}<b class="warn">/data is nearly full</b><span class="grow"></span><span>9 of 466 GB free</span></li><li>${sign('mercy', 18)}<b>147 updates</b><span class="grow"></span><span>18 for security</span></li></ul></section>`
    + `<section><h2>Transfers</h2>${moving()}</section><section class="grow"><h2>Lately</h2><ul class="runs">${LATELY.map((l) => `<li>${sign(l.pc, 18)}<b class="cut grow">${l.what}</b><span>${l.at}</span></li>`).join('')}</ul></section></div></div>${foot(['mercy, direct 38 ms', 'girni, direct 44 ms', '-', 'Locks in 27 min', 'Version 1.0.0'])}</main>`;
}

function screenDesk() {
  const keys = [['Alt + Tab', 'Super'], ['Ctrl + W', 'Ctrl + Alt + T'], ['Print', 'Lock']].map((r) => r.map((k) => button('', k)).join('')).join('');
  const line = (name, value) => `<li><span class="grow">${name}</span>${value}</li>`;
  const sw = (on, name) => `<button type="button" class="switch ${on ? 'on' : ''}" role="switch" aria-checked="${on}" aria-label="${name}"><i></i></button>`;
  return `<main class="wide">${head('mercy', doors('Screen') + '<span class="grow"></span>')}<div class="tiles live"><section class="pic"><div class="mons">${PCS.mercy.monitors.map((m, i) => button(i ? '' : 'on', m)).join('')}${button('', 'All three')}<span class="grow"></span>${ib('arrows-maximize', 'Full screen', '', 18)}</div><div class="fit">${shot('samsung')}</div></section>`
    + `<div class="vedge" role="separator" tabindex="0" aria-label="Width of the panel"><i></i></div><aside><h2>Picture</h2><div class="opts">${button('on', 'Auto')}${button('', 'Sharp text')}${button('', 'Smooth')}</div><h2>Keys the browser keeps</h2><div class="opts two">${keys}</div><h2>Clipboard</h2><div class="opts">${button('', 'Paste to PC')}${button('', 'Copy from PC')}</div>`
    + `<h2>Input and sound</h2><ul>${line('Listen', sw(false, 'Listen'))}${line('Relative mouse', sw(false, 'Relative mouse'))}${line('⌘ acts as Ctrl', sw(true, 'Command acts as Control'))}</ul></aside></div>${foot(['Keyboard goes to mercy', 'Samsung 1920 x 1080', '-', 'direct 38 ms', '30 fps', 'Locks in 27 min'])}</main>`;
}

const terminalDesk = () => `<main class="wide">${head('mercy', doors('Terminal') + '<span class="grow"></span>')}<div class="tiles work"><section class="terms"><h2>Terminals${ib('plus', 'New terminal', '', 17)}</h2><ul class="runs">${RUNNING.map((r, i) => `<li class="${i < 2 ? 'on' : ''}">${sign(r.pc, 18)}<div class="grow"><b>${r.name}${r.root ? '<em class="root">root</em>' : ''}</b><code class="cut">${r.path}</code></div><span class="${r.state}">${r.state === 'working' ? '<i></i>' : ''}${r.since}</span></li>`).join('')}</ul></section>`
  + `<section class="ed"><div class="bar">${button('on', 'split.ts<i class="dot"></i>')}${button('', 'prefs.ts')}<span class="grow"></span><label class="find">${icon('search', 15)}<b>share</b><em>3 of 9</em></label>${ib('chevron-up', 'Previous', '', 16)}${ib('chevron-down', 'Next', '', 16)}</div><div class="code">${editor(SPLIT_TS, { find: 'share', found: 3, current: 22, changed: [12, 13, 14] })}</div></section>`
  + `<div class="vedge" role="separator" tabindex="0" aria-label="Width of the tiles"><i></i></div><div class="stack"><section class="grow"><div class="bar"><b class="now-tile">claude</b><span>~/assist</span><span class="grow"></span>${ib('arrows-maximize', 'Only this one', '', 16)}${ib('x', 'Close', '', 16)}</div><div class="term">${claude(76, { long: true })}</div></section><section><div class="bar"><b>build</b><span>~/assist/web</span><span class="grow"></span>${ib('arrows-maximize', 'Only this one', '', 16)}${ib('x', 'Close', '', 16)}</div><div class="term">${shell({ short: true })}</div></section></div></div>`
  + `${foot(['mercy', 'split-edge, 2 ahead', '-', 'Ln 22, Col 29', 'TypeScript', 'direct 38 ms', 'Locks in 27 min'])}</main>`;

function filesDesk() {
  const side = (id, path, name, list, here) => `<section class="side ${here ? 'here' : ''}"><div class="bar">${sign(id, 20)}<b>${id}</b><span class="cut">${path}<b>${name}</b></span><span class="grow"></span>${ib('search', 'Search', '', 17)}${ib('folder-plus', 'New folder', '', 17)}${ib('dots', 'More', '', 17)}</div><ul class="list"><li class="names"><b class="grow">Name</b><span>Size</span><em>Changed</em></li>${list.map((f) => row(f, f.on)).join('')}</ul></section>`;
  return `<main class="wide">${head('girni', doors('Files') + '<span class="grow"></span>')}<div class="tiles filing">${side('mercy', '~/', 'Downloads', HOME_FILES, true)}<div class="vedge" role="separator" tabindex="0" aria-label="Width of the lists"><i></i></div>${side('girni', '~/NVR-Exports/', 'Gate_5', [...FILES.slice(0, 2), ...HOME_FILES.slice(3, 5).map((f) => ({ ...f, at: 'Today 14:31', on: false })), ...FILES.slice(2)], false)}</div>`
    + `<div class="cmds"><span>4 selected, 2.2 GB</span>${[['Copy to girni', 'F5'], ['Move to girni', 'F6'], ['Rename', 'F2'], ['Edit', 'F4'], ['Trash', 'Del']].map(([t, k], i) => button(i ? '' : 'on', `${t}<kbd>${k}</kbd>`)).join('')}<span class="grow"></span>${button('', `${icon('upload', 16)}Upload from here`)}</div>${moving()}`
    + `${foot(['mercy to girni, in the office network', '-', 'mercy: 700 GB free', 'girni: 9 GB free', 'Locks in 27 min'])}</main>`;
}

const make = (size, short) => (name, body, pc) => [`d3-${name}-${short}`, page({ dir: 3, name, size, pc, title: `3 Workbench, ${name}`, body })];
const phone = make('on-phone', 'phone');
const desk = make('on-desk', 'desk');
export const pages = () => [
  phone('home', homePhone()), phone('screen', screenPhone(false), 'mercy'), phone('screen2', screenPhone(true), 'mercy'), phone('terminal', terminalPhone(), 'mercy'), phone('files', filesPhone(), 'girni'),
  desk('home', homeDesk()), desk('screen', screenDesk(), 'mercy'), desk('terminal', terminalDesk(), 'mercy'), desk('files', filesDesk(), 'both'),
];
