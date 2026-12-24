// The sheet for his phone: pages/directions.html, photographed by shots.mjs as shots/directions.png. Smallest text 36 px, that is 13 px on his phone.
import { writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { ROOT } from './kit.mjs';

const SET = [
  { n: 1, name: 'Window', say: 'Dark glass over the live picture of your PC.', more: 'Pull the edge down: the picture comes closer and follows the mouse.' },
  { n: 2, name: 'Daylight', say: 'Bright frosted glass, as tidy as good system settings.', more: 'Every row says how things stand. Pull the edge up for a large mouse area.' },
  { n: 3, name: 'Workbench', say: 'One smoked pane with both PCs side by side, and the most code.', more: '60 signs in a line beside the keyboard, the others show 51.' },
];
const shot = (name) => `<img src="../shots/${name}.png" alt="">`;
const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Three directions for Assist</title><link rel="stylesheet" href="../src/base.css"><link rel="stylesheet" href="../src/sheet.css"></head><body>
<header><h1>Assist, three directions</h1></header>
<section class="three">${SET.map((d) => `<figure>${shot(`d${d.n}-home-phone`)}<figcaption><b>${d.n}</b>${d.name}</figcaption></figure>`).join('')}</section>
<ol>${SET.map((d) => `<li><b>${d.n}</b><p>${d.say}</p></li>`).join('')}</ol>
<aside><h2>My pick: 1, with the code of 3</h2><p>1 is the clearest glass, and you know each PC by its own picture. Its terminal gets the narrow type and the tiles of 3, so you see more code.</p></aside>
${SET.map((d) => `<section class="one"><h2><b>${d.n}</b>${d.name}</h2><p>${d.more}</p><div class="phones">${['screen2', 'terminal'].map((s) => shot(`d${d.n}-${s}-phone`)).join('')}</div><div class="desk">${shot(`d${d.n}-terminal-desk`)}</div></section>`).join('')}
<footer><p>Answer with 1, 2 or 3. Each one gets a light and a dark form.</p></footer></body></html>`;
writeFileSync(join(ROOT, 'pages', 'directions.html'), html);
