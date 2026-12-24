// Where a mistake costs something: the PC is named in the question and on the button, its sign and its own picture stand beside it,
// and girni says that colleagues work on it. The same question for both PCs is drawn here so that they can be compared.
import { claude } from './shell.mjs';
import { phones } from './w-phone.mjs';
import { act, bar, btn, page, PICTURE, shot, sign } from './w-kit.mjs';

const val = (label, value) => `<li><span class="grow cut">${label}</span><span class="hint">${value}</span></li>`;
export const behind = (n = 0) => phones()[n][1].match(/<main[\s\S]*<\/main>/)[0].replace('<main', '<div').replace(/<\/main>$/, '</div>');
export const over = (sheet, n = 0) => `<div class="behind" aria-hidden="true">${behind(n)}</div><div class="scrim"></div><main class="sheetbox" role="dialog" aria-modal="true">${sheet}</main>`;

const COLLEAGUES = '<p class="say">Colleagues work on girni. One used it 3 minutes ago.</p>';
const ask = (pc, title, rows, say, hold, share = 0) => over(`<header>${sign(pc, 32)}<h1 class="grow">${title}</h1><span class="pic small">${shot(PICTURE[pc])}</span></header>${rows ? `<ul class="rows">${rows}</ul>` : ''}${say}`
  + `<button type="button" class="hold"><i style="width:${share}%"></i><span>${hold}</span></button>${btn('Cancel')}`, title.startsWith('Delete') ? 5 : 0);

const restart = (pc) => ask(pc, `Restart ${pc}?`, pc === 'girni' ? val('ollama', 'stops') + val('pm2-docketrun', 'stops') + val('Terminal “export”', 'stops') : val('Terminal “claude”', 'stops') + val('Terminal “build”', 'stops') + val('Disk password', 'needed at the PC'), pc === 'girni' ? COLLEAGUES : '', `Hold to restart ${pc}`, 58);
const off = () => ask('mercy', 'Shut down mercy?', val('Terminal “claude”', 'stops') + val('Terminal “build”', 'stops'), '<p class="say">Only its own button switches mercy on again.</p>', 'Hold to shut down mercy');
const remove = () => ask('girni', 'Delete 3 files on girni?', val('september.zip', '16.9 GB') + val('october.zip', '17.6 GB') + val('november.zip', '18.2 GB'), '<p class="say">Colleagues work on girni. Deleted files cannot be brought back.</p>', 'Hold to delete on girni');
const rootAsk = () => over(`<header>${sign('girni', 32)}<h1 class="grow">Root on girni?</h1><span class="pic small">${shot('office')}</span></header><p class="say">This terminal may change everything. Colleagues work on girni.</p>${btn('Open root on girni', 'main')}${btn('Cancel')}`, 5);

const root = () => phones()[3][1].match(/<main[\s\S]*<\/main>/)[0]
  .replace(/<nav class="names grow">[\s\S]*?<\/nav>/, '<div class="two grow" style="padding-left:8px"><b>journalctl</b><span class="root">root on girni</span></div>').replace(/sign mercy/, 'sign girni').replace('aria-label="mercy">M<', 'aria-label="girni">G<')
  .replace(claude(60, { long: true }), `<div class="lines">${['<span class="d">Dec 23 14:28:02</span> <span class="b">girni</span> <span class="g">systemd[1]</span>: Started Daily apt download', '<span class="d">Dec 23 14:29:41</span> <span class="b">girni</span> <span class="g">ollama[2114]</span>: loaded qwen3-embedding:8b', '<span class="d">Dec 23 14:30:17</span> <span class="b">girni</span> <span class="g">smartd[981]</span>: /dev/sdb, 9 GB left on /data', '<span class="d">Dec 23 14:31:05</span> <span class="b">girni</span> <span class="g">vpc-root[733]</span>: root terminal opened, fingerprint', '<span class="r">root@girni</span>:<span class="b">/var/log</span># df -h /data', '<span class="d">Filesystem      Size  Used Avail Use%</span>', '/dev/sdb1       466G  457G  9.0G  98%', '<span class="r">root@girni</span>:<span class="b">/var/log</span># <u class="cur"> </u>'].map((l) => `<div class="tl">${l}</div>`).join('')}</div>`);

const keep = () => `${behind(5).replace('girni, NVR-Exports', 'girni, NVR-Exports')}<main class="keep" role="status"><p><b class="grow">mercy is on Home 5G now</b><span class="hint">47 s</span></p>${bar(78)}<div class="go two">${btn('Go back')}${btn('Keep on mercy', 'main')}</div></main>`;
void act;

const LIST = { restart: () => restart('girni'), 'restart-mercy': () => restart('mercy'), off, delete: remove, 'root-ask': rootAsk, root, keep };
export const care = (theme = 'dark') => Object.entries(LIST).map(([n, f]) => [`w-${n}${theme === 'light' ? '-light' : ''}-phone`, page({ name: `more p-${n}`, size: 'phone', body: f(), theme, title: n })]);
