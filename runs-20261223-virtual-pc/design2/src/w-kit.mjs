// Parts of the finished "Workbench": signs without colour, one icon size and line, the page around it.
import { icon, logo, sign } from './kit.mjs';

export { chart, esc, keyboard, pill, status } from './kit.mjs';
export { logo, sign };

export const ic = (name) => icon(name, 20, 1.6);
export const btn = (label, cls = '') => `<button type="button" class="btn ${cls}">${label}</button>`;
export const act = (name, label) => `<button type="button" class="ib" aria-label="${label}">${ic(name)}</button>`;
export const shot = (name) => `<img class="shot" src="../assets/desk-${name}.webp" alt="">`;
export const PICTURE = { mercy: 'samsung', girni: 'office' };
export const SECTIONS = ['Overview', 'Screen', 'Terminal', 'Files', 'Settings'];
export const bar = (share) => `<span class="bar"><i style="width:${share}%"></i></span>`;
export const pointer = (left, top, width) => `<svg class="ptr" style="left:${left}px;top:${top}px;width:${width}px" viewBox="0 0 18 22"><path d="M1 1v16l4.4-3.8 2.8 6.3 3-1.3-2.8-6.2H14z" fill="#fff" stroke="#111"/></svg>`;
export const when = (at) => at.replace('Today ', '').replace(/^Yesterday .*/, '22 Dec').replace(/ \d\d:\d\d$/, '');

export function page({ name, size, body, theme = 'dark', title }) {
  const desk = size === 'desk' ? '<link rel="stylesheet" href="../src/w-desk.css">' : '';
  return `<!doctype html><html lang="en" data-theme="${theme}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>${title ?? name} · Docketrun Assist</title>`
    + `<link rel="stylesheet" href="../src/base.css"><link rel="stylesheet" href="../tokens.css"><link rel="stylesheet" href="../code.css"><link rel="stylesheet" href="../src/w.css">${name.startsWith('more') ? '<link rel="stylesheet" href="../src/w-more.css">' : ''}${desk}</head><body class="w on-${size} p-${name}"><div class="amb" aria-hidden="true"></div>${body}</body></html>\n`;
}
