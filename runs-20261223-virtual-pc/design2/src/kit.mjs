// Small parts that all three directions use: icons, the signs of the PCs, the phone's own bars, charts.
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const ICONS = '/home/mercy/.cache/bot-next/vpc/web/node_modules/@tabler/icons/icons/outline';
const LOGO = 'M13 12H53a36 36 0 0 1 0 72H13a6 6 0 0 1-6-6V18a6 6 0 0 1 6-6zM53 29a19 19 0 1 0 0 38a19 19 0 0 0 0-38z';
const cache = new Map();

export const esc = (text) => String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

export function icon(name, size = 20, stroke = 1.6) {
  if (!cache.has(name)) {
    const svg = readFileSync(`${ICONS}/${name}.svg`, 'utf8');
    cache.set(name, svg.slice(svg.indexOf('>', svg.indexOf('<svg')) + 1, svg.lastIndexOf('</svg>')).replace(/<path stroke="none"[^>]*>/, '').replace(/\s+/g, ' '));
  }
  return `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${stroke}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${cache.get(name)}</svg>`;
}

export const logo = (size = 22) => `<svg class="logo" width="${size}" height="${size}" viewBox="0 0 96 96" role="img" aria-label="Docketrun Assist"><path fill="currentColor" fill-rule="evenodd" d="${LOGO}"/></svg>`;

/** The sign of a PC: letter, shape and hue together, so that one of them is enough. */
export const sign = (pc, size = 28) => `<span class="sign ${pc}" style="--s:${size}px" aria-label="${pc}">${pc[0].toUpperCase()}</span>`;

export const button = (cls, inside, label) => `<button type="button" class="${cls}"${label ? ` aria-label="${label}"` : ''}>${inside}</button>`;
export const ib = (name, label, cls = '', size = 21, stroke = 1.6) => button(`ib ${cls}`, icon(name, size, stroke), label);

/** The phone's own status bar: not part of the design, but he sees it above every page. */
export function status() {
  const bars = '<svg width="17" height="12" viewBox="0 0 17 12" fill="currentColor"><rect x="0" y="8" width="3" height="4" rx=".8"/><rect x="4.6" y="5.5" width="3" height="6.5" rx=".8"/><rect x="9.2" y="3" width="3" height="9" rx=".8"/><rect x="13.8" y="0" width="3" height="12" rx=".8"/></svg>';
  const cell = '<svg width="25" height="12" viewBox="0 0 25 12" fill="none"><rect x=".5" y=".5" width="21" height="11" rx="3" stroke="currentColor" opacity=".5"/><rect x="2" y="2" width="14" height="8" rx="1.7" fill="currentColor"/><path d="M23.3 4v4a2 2 0 0 0 0-4z" fill="currentColor" opacity=".6"/></svg>';
  return `<div class="os-status" aria-hidden="true"><b>14:32</b><span>${bars}<em>5G</em>${cell}</span></div>`;
}

/** The phone's own keyboard, in the height that Android takes on a 390 px phone. */
export function keyboard() {
  const row = (keys, cls = '') => `<div class="os-row ${cls}">${keys}</div>`;
  const key = (label, cls = '') => `<i class="${cls}">${label}</i>`;
  const letters = (text) => [...text].map((c) => key(c)).join('');
  return `<div class="os-keys" aria-hidden="true">${row(letters('qwertyuiop'))}${row(letters('asdfghjkl'), 'in')}`
    + `${row(key(icon('arrow-big-up', 20), 'dk') + letters('zxcvbnm') + key(icon('backspace', 21), 'dk'))}`
    + `${row(key('?123', 'dk') + key(',', 'dk sm') + key('', 'sp') + key('.', 'dk sm') + key(icon('corner-down-left', 20), 'go'))}<u></u></div>`;
}

export const pill = () => '<div class="os-pill" aria-hidden="true"></div>';

/** A line chart: thin line, soft fill below, a dot at "now". */
export function chart(values, { w = 200, h = 48, fill = true, max = 100, dot = true, second } = {}) {
  const step = w / (values.length - 1);
  const y = (v) => (h - 2 - (v / max) * (h - 6)).toFixed(1);
  const path = (list) => list.map((v, i) => `${i ? 'L' : 'M'}${(i * step).toFixed(1)} ${y(v)}`).join('');
  const line = path(values);
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true">${fill ? `<path class="area" d="${line}L${w} ${h}L0 ${h}Z"/>` : ''}`
    + `${second ? `<path class="line two" vector-effect="non-scaling-stroke" d="${path(second)}"/>` : ''}<path class="line" vector-effect="non-scaling-stroke" d="${line}"/></svg>${dot ? `<i class="tip" style="top:${((y(values.at(-1)) / h) * 100).toFixed(1)}%"></i>` : ''}`;
}

export const meter = (share, cls = '') => `<span class="meter ${cls}"><i style="width:${share}%"></i></span>`;

/** One page: direction, name, phone or desk, and the PC whose picture lies behind the glass. */
export function page({ dir, name, size, pc = 'both', title, body, extra = '' }) {
  return `<!doctype html><html lang="en" data-theme="${dir === 2 ? 'light' : 'dark'}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>${title}</title>`
    + `<link rel="stylesheet" href="../src/base.css"><link rel="stylesheet" href="../src/d${dir}.css">${size === 'on-desk' ? `<link rel="stylesheet" href="../src/d${dir}-desk.css">` : ''}${extra}</head>`
    + `<body class="d${dir} ${size} at-${pc} p-${name}"><div class="amb" aria-hidden="true"></div>${body}</body></html>\n`;
}
