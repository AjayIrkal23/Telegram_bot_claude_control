// The other key pages of "Workbench": overview, settings, unlock, a danger question, installing, and the states empty, loading, error, offline.
import { LATELY, PCS, RUNNING, wave } from './data.mjs';
import { head, foot } from './w-desk.mjs';
import { behind, over } from './w-care.mjs';
import { terminals } from './w-phone.mjs';
import { act, btn, chart, ic, logo, page, pill, SECTIONS, sign, status } from './w-kit.mjs';

const tabs = (on) => `<div class="dock glass"><nav class="tabs">${SECTIONS.map((s) => `<button type="button" class="${s === on ? 'on' : ''}">${s}</button>`).join('')}</nav></div>`;
const top = (pc, title, more = '') => `<header class="top"><span class="lead">${sign(pc, 24)}</span><div class="name grow"><b>${title ?? pc}</b></div>${more}<button type="button" class="ib" aria-label="Go to ${pc === 'mercy' ? 'girni' : 'mercy'}">${sign(pc === 'mercy' ? 'girni' : 'mercy', 24)}</button></header>`;
const sw = (label, on) => `<li><span class="grow">${label}</span><button type="button" class="switch ${on ? 'on' : ''}" role="switch" aria-checked="${on}" aria-label="${label}"><i></i></button></li>`;
const val = (label, value, cls = '') => `<li class="${cls}"><span class="grow">${label}</span><span class="hint">${value}</span></li>`;
const num = (label, value) => `<li><span class="grow">${label}</span><span class="mono">${value}</span></li>`;
const course = (label, value, values, h) => `<div class="course"><span class="grow">${label} <span class="hint">last 10 minutes</span></span><b>${value}</b><div style="height:${h}px">${chart(values, { w: 500, h, fill: false, dot: false })}</div></div>`;
const cpu = (h) => course('CPU', `${PCS.mercy.cpu} %`, wave(1, 90, 12, 22), h);
const load = () => `<ul class="table">${num('Memory', '47 %')}${num('Graphics', '3 %')}${num('Temperature', '41 °C')}${num('Network', '2.1 MB/s')}${num('Disk', '700 GB free')}</ul>`;
const BUSY = [['chrome', '8 %'], ['claude', '3 %'], ['code', '2 %'], ['gnome-shell', '1 %'], ['node', '1 %']];
const switches = `<ul class="rows twocol">${sw('Wi-Fi', true)}${sw('Bluetooth', true)}${sw('Night light', true)}${sw('Do not disturb', false)}</ul>`;
const volume = '<div class="slide"><span>Volume</span><span class="track" role="slider" tabindex="0" aria-label="Volume" aria-valuenow="62"><i style="width:62%"></i></span><span class="mono">62 %</span></div>';

const overview = () => `<main class="phone">${status()}${top('mercy')}<div class="scroll"><section class="first"><h1>147 updates</h1><p class="hint">18 for security</p></section><section>${switches}${volume}</section>`
  + `<section class="pairbtn">${btn('Lock')}${btn('Screens off')}</section><section>${cpu(72)}${load()}</section><section><h2>Busiest</h2><ul class="table">${BUSY.map(([n, v]) => num(n, v)).join('')}</ul></section></div>${tabs('Overview')}</main>`;
const overviewDesk = () => `<main class="wide">${head('mercy', 'Overview')}<div class="home over"><section class="pc"><h1>147 updates</h1><p class="hint">18 for security</p><div class="go two">${btn('Upgrade', 'main')}${btn('Show the list')}</div><section><h2>Switches</h2><ul class="rows">${sw('Wi-Fi', true)}${sw('Bluetooth', true)}${sw('Night light', true)}${sw('Do not disturb', false)}${val('Power mode', 'Balanced')}</ul>${volume}</section><section><h2>Needs a look</h2><ul class="rows">${val('fwupd', 'service failed')}${val('snapd.apparmor', 'service failed')}</ul></section>`
  + `<div class="go two">${btn('Lock')}${btn('Screens off')}</div></section><section class="pc">${cpu(144)}<div class="next">${course('Network', '2.1 MB/s', wave(7, 90, 26, 40), 144)}</div><ul class="table">${num('Memory', '47 %')}${num('Graphics', '3 %')}${num('Temperature', '41 °C')}${num('Disk', '700 GB free')}</ul></section><aside><section><h2>Busiest</h2><ul class="table">${BUSY.map(([n, v]) => num(n, v)).join('')}</ul></section><section><h2>Terminals</h2><ul class="rows">${terminals(RUNNING.slice(0, 3))}</ul></section><section><h2>Claude</h2><ul class="rows">${val('assist', 'working, 4 min')}${val('face_detect', 'waits for you')}</ul></section><section><h2>Activity</h2><ul class="rows">${LATELY.filter((l) => l.pc === 'mercy').map((l) => `<li><span class="cut grow">${l.what}</span><span class="end mono">${l.at}</span></li>`).join('')}</ul></section></aside></div>${foot(['mercy direct, 38 ms'], ['Up for 6 days', 'Locks in 27 min'])}</main>`;

const GROUPS = [
  ['Network', [['Wi-Fi', 'Home 5G'], ['Cable ports', 'None connected'], ['Addresses and DNS', 'Automatic'], ['VPN', 'Off'], ['Hotspot', 'Needs a cable', 'lacks'], ['Proxy', 'None'], ['Firewall', 'On'], ['Speed test', '72 down, 50 up']]],
  ['Devices', [['Bluetooth', 'MX Keys'], ['Sound', '62 %'], ['Displays', '3'], ['Printers', 'None'], ['Cameras', '1'], ['Drives', 'None'], ['Mouse', ''], ['Keyboard', '']]],
  ['System', [['Power', 'Balanced'], ['Processes', '412'], ['Services', '2 failed', 'bad'], ['Containers', '6 running'], ['Logs', ''], ['Updates', '147'], ['Users', '1'], ['Date and time', 'Kolkata']]],
  ['Desktop', [['Appearance', 'Dark'], ['Dock', 'Left'], ['Notifications', 'On'], ['Apps', '94'], ['Clipboard', ''], ['Privacy', ''], ['Face Guard', 'On']]],
];
const groups = (from = 0, to = 4, on = '') => GROUPS.slice(from, to).map(([title, rows]) => `<section><h2>${title}</h2><ul class="rows set">${rows.map(([l, v, c]) => val(l, v, `${c ?? ''}${l === on ? ' on' : ''}`)).join('')}</ul></section>`).join('');
const settings = () => `<main class="phone">${status()}${top('mercy', 'Settings', act('search', 'Search the settings'))}<div class="scroll">${groups()}</div>${tabs('Settings')}</main>`;
const wifi = [['Home 5G', 'Connected, 866 Mbit/s'], ['Home', 'Saved'], ['Docketrun', 'Saved'], ['TP-Link_2F40', ''], ['JioFiber-9912', ''], ['Airtel_Zerotouch', '']];
const settingsDesk = () => `<main class="wide">${head('mercy', 'Settings')}<div class="tiles set3"><nav class="list">${groups(0, 2, 'Wi-Fi')}</nav><nav class="list">${groups(2, 4)}</nav><section class="detail"><header><h1 class="grow">Wi-Fi</h1><button type="button" class="switch on" role="switch" aria-checked="true" aria-label="Wi-Fi"><i></i></button></header>`
  + `<section><ul class="rows">${val('Address', '192.168.29.215')}${val('Internet', 'Full')}</ul></section><section><h2>Networks</h2><ul class="rows">${wifi.map(([n, v]) => val(n, v)).join('')}</ul></section><section class="go two">${btn('Search again')}${btn('Off for 15 minutes')}</section></section></div>${foot(['mercy direct, 38 ms'], ['Locks in 27 min'])}</main>`;

const under = behind();
const unlock = () => over(`<header>${sign('mercy', 32)}<h1 class="grow">Unlock mercy</h1>${act('x', 'Close')}</header><p class="dots" aria-label="4 digits typed">${'<i class="on"></i>'.repeat(4)}</p><div class="pin">${[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => `<button type="button">${n}</button>`).join('')}<button type="button" class="small">abc</button><button type="button">0</button><button type="button" aria-label="Delete">${ic('backspace')}</button></div>${btn('Use fingerprint')}`);

const center = (inside) => `<div class="center">${inside}</div>`;
const install = () => `<main class="phone install">${status()}<div class="show" aria-hidden="true"><div>${under}</div></div><section class="say2">${logo(32)}<h1>Install Assist</h1><p class="hint">Its own icon, full screen, notifications.</p>${btn('Install', 'main')}${btn('Not now', 'plain')}</section>${pill()}</main>`;
const empty = () => `<main class="phone">${status()}${top('mercy', 'Terminal')}${center(`<b>No terminal open</b><p class="hint">What runs in one goes on when you close the app.</p>${btn('New terminal', 'main')}`)}${tabs('Terminal')}</main>`;
const bone = (w) => `<li><i style="width:${w}px"></i><span class="grow"></span><i style="width:44px"></i></li>`;
const loading = () => `<main class="phone" aria-busy="true">${status()}${top('girni')}<div class="scroll"><section class="first bones"><i style="width:168px;height:20px"></i><i style="width:104px"></i></section><section><ul class="rows bones">${[72, 96, 84, 112].map(bone).join('')}</ul></section><section class="bones"><i style="width:100%;height:72px"></i></section><section><ul class="rows bones">${[64, 80, 104, 72, 48].map(bone).join('')}</ul></section></div>${tabs('Overview')}</main>`;
const error = () => `<main class="phone">${status()}${top('girni')}<div class="scroll"><section class="first"><h1>girni does not answer</h1><p class="hint">Last seen at 14:21. Trying again.</p><div class="go two">${btn('Switch on', 'main')}${btn('Try now')}</div></section><section class="old"><h2>Load at 14:21</h2><ul class="table">${num('CPU', '34 %')}${num('Memory', '57 %')}${num('Graphics', '62 %')}${num('Network', '11.4 MB/s')}${num('Disk', '9 GB free')}</ul></section></div>${tabs('Overview')}</main>`;
const offline = () => `<main class="phone">${status()}${center(`<svg class="off" width="40" height="40" viewBox="0 0 96 96" aria-hidden="true"><path fill="currentColor" fill-rule="evenodd" d="M83 12H43a36 36 0 0 0 0 72h40a6 6 0 0 0 6-6V18a6 6 0 0 0-6-6zM43 29a19 19 0 1 1 0 38a19 19 0 0 1 0-38z"/></svg><b>mercy does not answer</b><p class="hint">It may be off, or wait for its disk password.</p>${btn('Try again', 'main')}${btn('Open girni', 'plain')}`)}${pill()}</main>`;

const LIST = { overview: [overview, overviewDesk], settings: [settings, settingsDesk], unlock: [unlock], install: [install], empty: [empty], loading: [loading], error: [error], offline: [offline] };
export const more = (theme = 'dark') => Object.entries(LIST).flatMap(([n, [phone, desk]]) => [[phone, 'phone'], [desk, 'desk']].filter(([f]) => f)
  .map(([f, size]) => [`w-${n}${theme === 'light' ? '-light' : ''}-${size}`, page({ name: `more p-${n}`, size, body: f(), theme, title: n })]));
