// Direction 1, "Window": the picture of the PC comes first, everything else is a pane of glass on it.
import { FILES, LATELY, PCS, PLACES, RULES_PY, RUNNING, SPLIT_TS, TRANSFER, wave } from './data.mjs';
import { button, chart, ib, icon, keyboard, logo, page, pill, sign, status } from './kit.mjs';
import { claude, editor } from './shell.mjs';

const shot = (name, style = '') => `<img class="shot" src="../assets/desk-${name}.webp" alt="" style="${style}">`;
const PICTURE = { mercy: 'samsung', girni: 'office' };
const open = (pc) => `<span class="open">${icon('lock-open-2', 15)}${pc.open}</span>`;

const figure = (label, value, unit, values, second) => `<div class="fig"><span>${label}</span><p><b>${value}</b> ${unit}</p><div class="spark">${chart(values, { h: 30, second })}</div></div>`;
const figures = (pc, seed) => [
  figure('CPU', pc.cpu, '%', wave(seed, 44, pc.cpu, 22)),
  figure('Memory', pc.mem, `of ${pc.memOf} GB`, wave(seed + 3, 44, (pc.mem / pc.memOf) * 100, 4)),
  figure('Network', pc.down, `MB/s, up ${pc.up}`, wave(seed + 6, 44, 34, 34), wave(seed + 8, 44, 14, 12)),
];
const bar = (left, title, sub, right) => `<header class="top">${left}<div class="grow"><b class="cut">${title}</b><span class="cut">${sub}</span></div>${right}</header>`;
const back = ib('chevron-left', 'Back');
const TABS = [['layout-dashboard', 'Overview'], ['device-desktop', 'Screen'], ['terminal-2', 'Terminal'], ['folder', 'Files'], ['adjustments-horizontal', 'Settings']];
const tabs = (on) => `<nav class="tabs glass">${TABS.map(([i, t]) => button(t === on ? 'on' : '', `${icon(i, 22)}<span>${t}</span>`)).join('')}</nav>`;

function homePhone() {
  const card = (pc, seed) => `<section class="pc glass"><button type="button" class="view">${shot(PICTURE[pc.id])}<span class="foot">${sign(pc.id, 32)}<span class="grow"><b>${pc.id}</b><em>${pc.place}</em></span>${open(pc)}</span></button>`
    + `<div class="figs">${figures(pc, seed).join('')}</div><div class="acts">${button('act', `${icon('terminal-2', 20)}Terminal`)}${button('act', `${icon('folder', 20)}Files`)}${button('act alert-' + pc.alert, `${icon(pc.alert ? 'alert-triangle' : 'refresh', 19)}<span class="cut">${pc.needsShort}</span>`)}</div></section>`;
  return `<main class="phone">${status()}<header class="top home">${logo(22)}<b class="grow">Assist</b>${ib('history', 'Activity')}${ib('lock', 'Lock everything')}</header>`
    + `<div class="cards">${card(PCS.mercy, 1)}${card(PCS.girni, 2)}</div><div class="low"><button type="button" class="search glass">${icon('search', 20)}Search both PCs</button></div>${pill()}</main>`;
}

function screenPhone(close) {
  const film = PCS.mercy.monitors.map((m, i) => `<button type="button" class="${i ? '' : 'on'}">${shot(m.toLowerCase())}<span>${m}</span></button>`).join('');
  const stage = close
    ? `<div class="stage close">${shot('samsung')}<svg class="ptr" style="left:222px;top:206px" viewBox="0 0 18 22"><path d="M1 1v16l4.4-3.8 2.8 6.3 3-1.3-2.8-6.2H14z" fill="#fff" stroke="#111"/></svg><button type="button" class="map" aria-label="Whole picture">${shot('samsung')}<i></i></button></div>`
    : `<div class="stage"><div class="fit">${shot('samsung')}<svg class="ptr" style="left:268px;top:104px;width:13px" viewBox="0 0 18 22"><path d="M1 1v16l4.4-3.8 2.8 6.3 3-1.3-2.8-6.2H14z" fill="#fff" stroke="#111"/></svg></div><div class="film">${film}</div></div>`;
  return `<main class="phone screen" style="--pad:${close ? '25%' : '50%'}">${status()}${bar(back + sign('mercy', 30), 'mercy', 'Samsung, direct, 38 ms', ib('arrows-maximize', 'Full screen'))}`
    + `<div class="split">${stage}<div class="edge${close ? ' held' : ''}" role="separator" aria-label="Edge between picture and mouse area" tabindex="0"><i></i></div>`
    + `<div class="pad glass"><p>${close ? '' : 'One finger moves, two scroll'}</p><i class="wheel" aria-hidden="true"></i><div class="clicks">${button('', 'Left')}${button('hold', `${icon('lock', 17)}Hold`)}${button('', 'Right')}</div></div></div>`
    + `<nav class="tools">${[['keyboard', 'Keyboard'], ['clipboard', 'Clipboard'], ['command', 'Keys'], ['headphones', 'Listen'], ['dots', 'More']].map(([i, t]) => button('', `${icon(i, 22)}<span>${t}</span>`)).join('')}</nav>${pill()}</main>`;
}

const KEYS = ['esc', 'tab', 'ctrl', null, '|', '/', '~', '-'];
const terminalPhone = () => `<main class="phone typing">${status()}${bar(back + sign('mercy', 28), 'claude', '~/assist, 4 min', button('count', '3', 'Terminals') + ib('dots', 'More'))}`
  + `<div class="term sheet">${claude(51, { long: true })}</div><div class="keys">${KEYS.map((k) => (k ? button(k === 'ctrl' ? 'on' : '', k) : button('stick', `${icon('arrows-move', 21)}`, 'Arrow keys: slide'))).join('')}</div>${keyboard()}</main>`;

const fileRow = (f, more = true) => `<li>${icon(f.icon, 22, 1.5)}<span class="grow"><b class="cut" title="${f.name}">${f.name}</b><em>${f.size}</em><em>${f.at}</em></span>${more ? ib('dots-vertical', `More for ${f.name}`, '', 19) : ''}</li>`;
const transfer = () => `<section class="move glass"><header>${icon('upload', 20)}<b class="grow">${TRANSFER.title}</b>${ib('player-pause', 'Pause')}${ib('x', 'Cancel')}</header>`
  + `<div class="total"><b>${TRANSFER.percent} %</b><span>${TRANSFER.speed}, ${TRANSFER.left}</span></div><span class="meter run"><i style="width:${TRANSFER.percent}%"></i></span>`
  + `<ul>${TRANSFER.files.map((f) => `<li class="${f.state}">${icon({ done: 'check', runs: 'arrow-up', waits: 'clock' }[f.state], 17, 1.8)}<span class="cut grow">${f.name}</span><em>${f.size}</em></li>`).join('')}</ul></section>`;
const filesPhone = () => `<main class="phone files">${status()}${bar(back + sign('girni', 30), 'Gate_5', 'girni, ~/NVR-Exports', ib('search', 'Search') + ib('plus', 'New folder or upload'))}`
  + `<ul class="list">${FILES.slice(0, 11).map((f) => fileRow(f)).join('')}</ul><div class="float">${transfer()}${tabs('Files')}</div>${pill()}</main>`;

// ---- Computer

const rail = (on, pc) => `<nav class="rail glass">${logo(24)}${ib('layout-grid', 'Both PCs', on === 'home' ? 'on' : '', 22)}<hr>${['mercy', 'girni'].map((id) => `<button type="button" class="ib who ${pc === id ? 'mine' : ''}" aria-label="${id}">${sign(id, 28)}</button>`).join('')}<hr>`
  + `${[['device-desktop', 'Screen'], ['terminal-2', 'Terminal'], ['folder', 'Files'], ['adjustments-horizontal', 'Settings']].map(([i, t]) => ib(i, t, on === t.toLowerCase() ? 'on' : '', 22)).join('')}<span class="grow"></span>${ib('search', 'Search')}${ib('history', 'Activity')}${ib('lock', 'Lock everything')}</nav>`;

function homeDesk() {
  const half = (pc, seed) => `<section class="half"><button type="button" class="view">${shot(PICTURE[pc.id])}<span class="foot">${sign(pc.id, 38)}<span class="grow"><b>${pc.id}</b><em>${pc.place}, ${pc.screenText}</em></span>${open(pc)}</span></button>`
    + `<div class="figs glass">${figures(pc, seed).join('')}${figure('Graphics', pc.gpu, `%, ${pc.temp} °C`, wave(seed + 11, 44, pc.gpu, 12))}</div>`
    + `<div class="rows glass"><div class="acts">${button('act', `${icon('device-desktop', 20)}Screen`)}${button('act', `${icon('terminal-2', 20)}Terminal`)}${button('act', `${icon('folder', 20)}Files`)}${button('act', `${icon('adjustments-horizontal', 20)}Settings`)}${button('act more', icon('dots', 20), 'More')}</div>`
    + `<ul><li class="alert-${pc.alert}">${icon(pc.alert ? 'alert-triangle' : 'refresh', 18)}<b>${pc.needs}</b><span class="grow"></span>${icon('chevron-right', 17)}</li>${RUNNING.filter((r) => r.pc === pc.id).map((r) => `<li>${icon('terminal-2', 18)}<b>${r.name}</b><code>${r.path}</code><span class="grow"></span><em>${r.state}, ${r.since}</em></li>`).join('')}${LATELY.filter((l) => l.pc === pc.id).slice(0, pc.alert ? 2 : 1).map((l) => `<li>${icon(l.icon, 18)}<b>${l.what}</b><span class="grow"></span><em>${l.at}</em></li>`).join('')}</ul></div></section>`;
  return `<main class="wide">${rail('home')}<div class="halves">${half(PCS.mercy, 1)}${half(PCS.girni, 2)}</div></main>`;
}

function screenDesk() {
  const film = PCS.mercy.monitors.map((m, i) => `<button type="button" class="${i ? '' : 'on'}">${shot(m.toLowerCase())}<span>${m}</span></button>`).join('');
  const keys = ['Alt + Tab', 'Super', 'Ctrl + W', 'Ctrl + Alt + T', 'Print', 'Lock'].map((k) => button('act', k)).join('');
  const line = (name, on) => `<li><span class="grow">${name}</span><button type="button" class="switch ${on ? 'on' : ''}" role="switch" aria-checked="${on}" aria-label="${name}"><i></i></button></li>`;
  return `<main class="wide live"><header class="hud glass">${ib('chevron-left', 'Back')}${sign('mercy', 30)}<b>mercy</b><em>Samsung, direct, 38 ms</em><span class="grow"></span><span class="note">${icon('keyboard', 18)}Keyboard goes to mercy</span>${ib('arrows-maximize', 'Full screen')}</header>`
    + `<div class="stagebox"><div class="fit">${shot('samsung')}</div><div class="film">${film}</div></div>`
    + `<div class="vedge" role="separator" tabindex="0" aria-label="Width of the panel"><i></i></div><aside class="side glass"><h2>Picture</h2><div class="seg">${button('on', 'Auto')}${button('', 'Sharp text')}${button('', 'Smooth')}</div><h2>Keys the browser keeps</h2><div class="grid">${keys}</div>`
    + `<h2>Clipboard</h2><div class="grid">${button('act', `${icon('clipboard', 18)}Paste to PC`)}${button('act', `${icon('copy', 18)}Copy from PC`)}</div><ul>${line('Listen', false)}${line('Relative mouse', false)}${line('⌘ acts as Ctrl', true)}</ul></aside></main>`;
}

const paneTabs = (names, on) => `<div class="ptabs" role="tablist">${names.map(([i, t, extra], n) => `<button type="button" role="tab" class="${n === on ? 'on' : ''}">${icon(i, 17)}<span class="cut">${t}</span>${extra ?? ''}</button>`).join('')}<span class="grow"></span>${ib('plus', 'New', '', 18)}${ib('layout-columns', 'Split', '', 18)}</div>`;
const terminalDesk = () => `<main class="wide work">${rail('terminal', 'mercy')}<section class="pane glass">${paneTabs([['file-code', 'split.ts', '<i class="dot"></i>'], ['file-code', 'prefs.ts']], 0)}`
  + `<div class="find">${icon('search', 16)}<b>share</b><em>3 of 9</em>${ib('chevron-up', 'Previous', '', 17)}${ib('chevron-down', 'Next', '', 17)}${ib('x', 'Close', '', 17)}</div><div class="code">${editor(SPLIT_TS, { find: 'share', found: 3, current: 22, changed: [12, 13, 14] })}</div>`
  + `<footer><span>~/assist/src/screen/split.ts</span><span class="grow"></span><span>Ln 22, Col 29</span><span>TypeScript</span></footer></section><div class="vedge" role="separator" tabindex="0" aria-label="Width of the panes"><i></i></div>`
  + `<section class="pane glass">${paneTabs([['terminal-2', 'claude', '<i class="busy"></i>'], ['terminal-2', 'build'], ['terminal-2', 'journalctl', '<em>root</em>']], 0)}<div class="term">${claude(72, { long: true })}</div></section></main>`;

const filesDesk = () => `<main class="wide work filing">${rail('files', 'girni')}<section class="pane glass main"><header class="path">${ib('chevron-left', 'Back')}<nav>${PLACES[1].name}${icon('chevron-right', 15)}<b>Gate_5</b></nav><span class="grow"></span>${ib('search', 'Search')}${ib('folder-plus', 'New folder')}${button('act go', `${icon('upload', 19)}Upload`)}</header>`
  + `<table><thead><tr><th>Name</th><th>Size</th><th>Changed</th><th></th></tr></thead><tbody>${FILES.map((f) => `<tr class="${f.name === 'count_rules.py' ? 'on' : ''}"><td><span>${icon(f.icon, 20, 1.5)}<b class="cut" title="${f.name}">${f.name}</b></span></td><td>${f.size}</td><td>${f.at}</td><td>${ib('dots', `More for ${f.name}`, '', 18)}</td></tr>`).join('')}</tbody></table></section>`
  + `<div class="vedge" role="separator" tabindex="0" aria-label="Width of the preview"><i></i></div><div class="col"><section class="pane glass look"><header class="path"><b class="cut">count_rules.py</b><span class="grow"></span>${button('act', `${icon('edit', 18)}Edit`)}${ib('download', 'Download')}</header><div class="code">${editor(RULES_PY, { lang: 'py' })}</div></section>${transfer()}</div></main>`;

const phone = (name, body, pc) => [`d1-${name}-phone`, page({ dir: 1, name, size: 'on-phone', pc, title: `1 Window, ${name}`, body })];
const desk = (name, body, pc) => [`d1-${name}-desk`, page({ dir: 1, name, size: 'on-desk', pc, title: `1 Window, ${name}`, body })];
export const pages = () => [
  phone('home', homePhone()), phone('screen', screenPhone(false), 'mercy'), phone('screen2', screenPhone(true), 'mercy'), phone('terminal', terminalPhone(), 'mercy'), phone('files', filesPhone(), 'girni'),
  desk('home', homeDesk()), desk('screen', screenDesk(), 'mercy'), desk('terminal', terminalDesk(), 'mercy'), desk('files', filesDesk(), 'girni'),
];
