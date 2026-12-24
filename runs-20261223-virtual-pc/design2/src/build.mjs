// Writes every page of the three directions and the made-up desktops into pages/:  node build.mjs
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { ROOT } from './kit.mjs';
import './desks.mjs';

mkdirSync(join(ROOT, 'pages'), { recursive: true });
let count = 0;
for (const dir of [1, 2, 3]) {
  if (!existsSync(join(ROOT, 'src', `d${dir}.mjs`))) continue;
  const { pages } = await import(`./d${dir}.mjs`);
  for (const [name, html] of pages()) { writeFileSync(join(ROOT, 'pages', `${name}.html`), html); count += 1; }
}
for (const theme of ['dark', 'light']) {
  const { phones } = await import('./w-phone.mjs');
  const { desks } = await import('./w-desk.mjs');
  const { more } = await import('./w-more.mjs');
  for (const [name, html] of [...phones(theme), ...desks(theme), ...more(theme), ...(await import('./w-care.mjs')).care(theme)]) { writeFileSync(join(ROOT, 'pages', `${name}.html`), html); count += 1; }
}
console.log(`${count} pages`);
