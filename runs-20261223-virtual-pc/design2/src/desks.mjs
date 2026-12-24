// The four made-up desktops that stand in the live view. Never a picture of his real screens.
import { writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { FILES, RULES_PY, SPLIT_TS } from './data.mjs';
import { icon, ROOT } from './kit.mjs';
import { claude, editor, shell } from './shell.mjs';

const TREE = ['src', '  api', '  components', '  screen', '    Picture.tsx', '    SplitHandle.tsx', '*   split.ts', '    split.test.ts', '    trackpad.ts', '  state', '    prefs.ts', '    session.ts', '  styles', '  types', 'public', 'scripts', 'index.html', 'package.json', 'tsconfig.json', 'vite.config.ts'];
const DOCK = ['folder', 'world', 'code', 'terminal-2', 'mail', 'photo', 'settings'];

const win = (title, body, box, cls = '') => `<section class="win ${cls}" style="${box}"><header><span>${title}</span><nav>${icon('minus', 18)}${icon('square', 14)}${icon('x', 18)}</nav></header>${body}</section>`;
const desk = (name, inside, dock) => `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>${name}</title><link rel="stylesheet" href="../src/base.css"><link rel="stylesheet" href="../src/desks.css"></head><body class="desk ${name}">`
  + `<div class="topbar"><b>Activities</b><b>23 Dec  14:32</b><span>${icon('wifi', 19)}${icon('volume', 19)}${icon('battery-3', 21)}</span></div>${dock ? `<div class="dock">${DOCK.map((n) => `<i>${icon(n, 30, 1.7)}</i>`).join('')}</div>` : ''}${inside}</body></html>`;

const files = TREE.map((line) => `<li class="${line[0] === '*' ? 'on' : ''}">${line.replace('*', ' ').replace(/^ +/, (space) => '&ensp;'.repeat(space.length))}</li>`).join('');
const ide = win('split.ts, assist', `<div class="ide"><ol class="tree">${files}</ol><div class="edit"><p class="tabs"><b>split.ts</b><span>trackpad.ts</span><span>prefs.ts</span></p><div class="code">${editor(SPLIT_TS, { current: 14, changed: [12, 13, 14] })}</div></div></div>`, 'left:100px;top:52px;width:1180px;height:998px');
const term = win('claude: ~/assist', `<div class="term">${claude(74, { tail: false })}</div>`, 'left:1040px;top:226px;width:840px;height:790px', 'top');

const doc = win('Docketrun Assist, screen', `<article class="doc"><h1>Mouse area with an edge that moves</h1><p>In trackpad mode the page is divided into the picture and a mouse area below it. Sideways the mouse area is at the right. The edge between them is a handle: a fine line to see, 44 px to touch.</p><ul><li>Dragging moves the edge with the finger, without a delay.</li><li>It snaps lightly within 12 px of 25, 50 and 75 %.</li><li>A double tap returns to the default.</li><li>The place is kept on the device for each PC, for upright and sideways separately.</li></ul><h2>With the phone keyboard open</h2><p>The mouse area shrinks to what is left, at least 15 %, and returns to its place afterwards. A drag that began on the handle never moves the pointer of the PC.</p><h2>On the computer</h2><p>The right panel is adjustable at its edge in the same way, from 240 to 480 px. A double click brings back the default.</p></article>`, 'left:170px;top:70px;width:1580px;height:960px', 'light');

const log = ['vpc-agent: topic live, 2 viewers', 'vpc-agent: screen.open DP-4, direct', 'vpc-screen: vah264enc 1920x1080, 30 fps', 'vpc-root: unlocked for 30 min, fingerprint', 'vpc-agent: term t4f81c02a attached', 'vpc-door: link up, 38 ms', 'vpc-agent: prefs split.mercy.v 0.5', 'vpc-screen: key frame on demand', 'vpc-agent: files.upload 2 of 4', 'vpc-agent: job upgrade ended, exit 0'];
const logs = win('journalctl: /var/log', `<div class="term">${[...log, ...log, ...log].map((line, i) => `<div class="tl"><span class="d">Dec 23 14:${String(2 + i).padStart(2, '0')}:${String((i * 17) % 60).padStart(2, '0')}</span> <span class="b">mercy</span> ${line.replace(/^([\w-]+):/, '<span class="g">$1</span>:')}</div>`).join('')}</div>`, 'left:90px;top:80px;width:1180px;height:900px');
const build = win('build: ~/assist/web', `<div class="term">${shell()}</div>`, 'left:1000px;top:420px;width:850px;height:580px', 'top');

const list = FILES.slice(0, 13).map((f) => `<li>${icon(f.icon, 24)}<b>${f.name}</b><span>${f.size}</span><em>${f.at}</em></li>`).join('');
const explorer = win('Gate_5', `<ul class="list">${list}</ul>`, 'left:100px;top:64px;width:1010px;height:900px');
const rules = win('count_rules.py', `<div class="code">${editor(RULES_PY, { lang: 'py', current: 24 })}</div>`, 'left:930px;top:210px;width:930px;height:800px', 'top');

const pages = { samsung: desk('samsung', ide + term, true), tcl: desk('tcl', doc, false), lg: desk('lg', logs + build, false), office: desk('office', explorer + rules, true) };
for (const [name, html] of Object.entries(pages)) writeFileSync(join(ROOT, 'pages', `desk-${name}.html`), html);
