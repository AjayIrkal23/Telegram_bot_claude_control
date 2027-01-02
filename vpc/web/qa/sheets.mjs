// Pictures put together into sheets that a looker reads at once: at most 1,560 px, numbered cells, no picture smaller than 0.75.
//   node qa/sheets.mjs --from <list.json> [<list.json>…]   packs of the area `machines` or `frames` from lists [{file, place, text, what}]
import { chromium } from '@playwright/test';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chrome } from '../scripts/chrome.mjs';

export const EDGE = 1560;
export const SMALLEST = 0.75;
const USUAL = 0.85;
const GAP = 8;
const LABEL = 24;

/** Runs in the page: the pictures of a cell, cut to what changed between them, and the SHA-256 of the pixels that are left. */
async function measure({ pictures, crop }) {
  const images = await Promise.all(pictures.map(async (url) => createImageBitmap(await (await fetch(url)).blob())));
  const [first] = images;
  const paint = (image) => {
    const canvas = new OffscreenCanvas(image.width, image.height);
    const context = canvas.getContext('2d', { willReadFrequently: true });
    context.drawImage(image, 0, 0);
    return context.getImageData(0, 0, image.width, image.height).data;
  };
  const all = images.map(paint);
  let box = { x: 0, y: 0, w: first.width, h: first.height };
  if (crop && images.length > 1 && images.every((image) => image.width === first.width && image.height === first.height)) {
    let [left, top, right, bottom] = [first.width, first.height, 0, 0];
    for (const other of all.slice(1)) {
      for (let y = 0; y < first.height; y += 1) {
        for (let x = 0; x < first.width; x += 1) {
          const i = (y * first.width + x) * 4;
          if (Math.abs(all[0][i] - other[i]) + Math.abs(all[0][i + 1] - other[i + 1]) + Math.abs(all[0][i + 2] - other[i + 2]) > 12) {
            left = Math.min(left, x); right = Math.max(right, x); top = Math.min(top, y); bottom = Math.max(bottom, y);
          }
        }
      }
    }
    if (right > left) {
      // Whole lines of the page around the change, and at least enough of it to say where it is.
      const w = Math.min(first.width, Math.max(right - left + 80, 390));
      const h = Math.min(first.height, Math.max(bottom - top + 120, 260));
      box = { x: Math.max(0, Math.min(first.width - w, (left + right - w) / 2)), y: Math.max(0, Math.min(first.height - h, (top + bottom - h) / 2)), w, h };
    }
  }
  const pixels = [];
  for (const image of images) {
    const canvas = new OffscreenCanvas(box.w, box.h);
    const context = canvas.getContext('2d', { willReadFrequently: true });
    context.drawImage(image, -box.x, -box.y);
    pixels.push(context.getImageData(0, 0, box.w, box.h).data);
  }
  const joined = new Uint8Array(pixels.reduce((sum, one) => sum + one.length, 0));
  pixels.reduce((at, one) => { joined.set(one, at); return at + one.length; }, 0);
  const sha = [...new Uint8Array(await crypto.subtle.digest('SHA-256', joined))].map((b) => b.toString(16).padStart(2, '0')).join('');
  return { sha, box };
}

/** How the pictures of one cell stand: in a row, else in a column, at 0.85 and not below 0.75; the last one stays when not all fit. */
export function shape({ box, count }) {
  const rows = (scale) => Math.floor(EDGE / (Math.floor(box.h * scale) + LABEL + GAP));
  // A desk picture at the usual size fills a sheet alone; at the smallest size that is allowed two stand above each other.
  const scales = box.w * USUAL > EDGE - 2 * GAP || rows(SMALLEST) > rows(USUAL) ? [SMALLEST] : [USUAL, SMALLEST];
  for (let keep = count; keep > 0; keep -= 1) {
    for (const scale of scales) {
      const [w, h] = [Math.floor(box.w * scale), Math.floor(box.h * scale)];
      const row = { w: keep * w + (keep - 1) * GAP, h, dx: w + GAP, dy: 0 };
      const column = { w, h: keep * h + (keep - 1) * GAP, dx: 0, dy: h + GAP };
      const found = [row, column].find((one) => one.w <= EDGE - 2 * GAP && one.h <= EDGE - LABEL - 2 * GAP);
      if (found) return { ...found, scale, keep, pw: w, ph: h };
    }
  }
  return { w: Math.floor(box.w * SMALLEST), h: Math.floor(box.h * SMALLEST), dx: 0, dy: 0, scale: SMALLEST, keep: 1, pw: Math.floor(box.w * SMALLEST), ph: Math.floor(box.h * SMALLEST) };
}

/** Cells on shelves: from left to right, then a new row, then a new sheet; at most `most` cells on one. */
export function layout(shapes, most = 12) {
  const sheets = [];
  let sheet = null;
  let [x, y, tall] = [0, 0, 0];
  for (const [index, one] of shapes.entries()) {
    const [w, h] = [one.w + 2 * GAP, one.h + LABEL + GAP];
    if (sheet && x + w > EDGE) { x = 0; y += tall; tall = 0; }
    if (!sheet || y + h > EDGE || sheet.cells.length >= most) {
      sheet = { cells: [], w: 0, h: 0 };
      sheets.push(sheet);
      [x, y, tall] = [0, 0, 0];
    }
    sheet.cells.push({ index, x, y });
    sheet.w = Math.max(sheet.w, x + w);
    sheet.h = Math.max(sheet.h, y + h);
    x += w;
    tall = Math.max(tall, h);
  }
  return sheets;
}

/** Runs in the page: one sheet on a canvas, each cell with its number and what it is. */
async function draw({ w, h, cells }) {
  const canvas = new OffscreenCanvas(w, h);
  const context = canvas.getContext('2d');
  context.fillStyle = '#d7d7dc';
  context.fillRect(0, 0, w, h);
  for (const cell of cells) {
    context.fillStyle = '#111';
    context.font = 'bold 15px sans-serif';
    context.save();
    context.beginPath();
    context.rect(cell.x + 8, cell.y, cell.shape.w, 24);
    context.clip();
    context.fillText(`${cell.cell}  ${cell.caption}`, cell.x + 8, cell.y + 17);
    context.restore();
    const images = await Promise.all(cell.pictures.slice(-cell.shape.keep).map(async (url) => createImageBitmap(await (await fetch(url)).blob())));
    images.forEach((image, i) => context.drawImage(image, cell.box.x, cell.box.y, cell.box.w, cell.box.h,
      cell.x + 8 + i * cell.shape.dx, cell.y + 24 + i * cell.shape.dy, cell.shape.pw, cell.shape.ph));
  }
  const blob = await canvas.convertToBlob({ type: 'image/png' });
  return new Promise((done) => { const reader = new FileReader(); reader.onload = () => done(reader.result.split(',')[1]); reader.readAsDataURL(blob); });
}

const url = (file) => `data:image/png;base64,${readFileSync(file).toString('base64')}`;

/** A browser that draws sheets; the address is made up and serves nothing but a blank page, so that `crypto` is there. */
export async function composer() {
  const browser = await chromium.launch(chrome);
  const context = await browser.newContext();
  await context.route('**/*', (route) => route.fulfill({ contentType: 'text/html', body: '<!doctype html><title>sheets</title>' }));
  const page = await context.newPage();
  await page.goto('https://qa.invalid/');
  return {
    /** Each cell gets `sha` and `box`; `pictures` are files. */
    measure: async (cells) => {
      const found = [];
      for (const cell of cells) found.push({ ...cell, ...await page.evaluate(measure, { pictures: cell.pictures.map(url), crop: Boolean(cell.crop) }) });
      return found;
    },
    /** Measured cells onto sheets in `dir`: <n>.png and <n>.json with the words of each cell. Returns the sheets. */
    write: async (cells, dir, { first = 1, most = 12 } = {}) => {
      mkdirSync(dir, { recursive: true });
      const shapes = cells.map((cell) => shape({ box: cell.box, count: cell.pictures.length }));
      const made = [];
      for (const [n, sheet] of layout(shapes, most).entries()) {
        const number = first + n;
        const placed = sheet.cells.map(({ index, x, y }, i) => ({ ...cells[index], shape: shapes[index], x, y, cell: `${number}.${i + 1}` }));
        const png = await page.evaluate(draw, { w: sheet.w, h: sheet.h, cells: placed.map((cell) => ({ ...cell, pictures: cell.pictures.map(url) })) });
        writeFileSync(join(dir, `${number}.png`), Buffer.from(png, 'base64'));
        const listed = placed.map(({ cell, place, scene, text, sha, covers, planted, caption }) => ({ cell, place, scene, text, sha, covers, caption, ...(planted ? { planted } : {}) }));
        writeFileSync(join(dir, `${number}.json`), JSON.stringify({ cells: listed }, null, 1));
        made.push({ number, file: join(dir, `${number}.png`), cells: listed });
      }
      return made;
    },
    /** Pictures beside each other at their own size, as one picture: the five frames of Telegram. */
    strip: async (pictures, file) => {
      const png = await page.evaluate(async (urls) => {
        const images = await Promise.all(urls.map(async (one) => createImageBitmap(await (await fetch(one)).blob())));
        const canvas = new OffscreenCanvas(images.reduce((sum, image) => sum + image.width + 8, -8), Math.max(...images.map((image) => image.height)));
        const context = canvas.getContext('2d');
        images.reduce((x, image) => { context.drawImage(image, x, 0); return x + image.width + 8; }, 0);
        const blob = await canvas.convertToBlob({ type: 'image/png' });
        return new Promise((done) => { const reader = new FileReader(); reader.onload = () => done(reader.result.split(',')[1]); reader.readAsDataURL(blob); });
      }, pictures.map(url));
      writeFileSync(file, Buffer.from(png, 'base64'));
    },
    close: () => browser.close(),
  };
}

/** Lists of others (contracts 30.6) -> cells of the area `frames`, `machines`, `chat` or `setup`. */
export const cellsFrom = (files) => files.flatMap((file) => JSON.parse(readFileSync(file, 'utf8')).map((one) => ({
  pictures: [resolve(dirname(file), one.file)], place: one.place, scene: basename(file, '.json'), text: one.text, caption: one.what, covers: one.covers ?? [one.place],
  ...(one.planted ? { planted: one.planted } : {}),
})));

/** A list that lies in qa/out/chat or /setup makes packs of that area; the frames and the machines have their own. */
export const areaOf = (files) => {
  const folder = basename(dirname(resolve(files[0])));
  return ['chat', 'setup'].includes(folder) ? folder : files.every((file) => /frames-/.test(basename(file))) ? 'frames' : 'machines';
};

/** Not awaited at the top of the module: batches.mjs imports from here, and the two would wait for each other. */
export async function main([flag, ...files], root) {
  if (flag !== '--from' || !files.length) throw new Error('node qa/sheets.mjs --from <list.json> [<list.json>…]');
  const { handOut } = await import('./batches.mjs');
  const { outDir } = await import('./list.mjs');
  const area = areaOf(files);
  const out = outDir(area, root);
  // handOut reads the answers of the lookers before it removes the old packs: nothing is removed here.
  const tool = await composer();
  try {
    const all = await tool.measure(cellsFrom(files));
    const packs = await handOut(tool, all.filter((cell) => !cell.planted), all.filter((cell) => cell.planted), out);
    console.log(`${area}: ${packs.length} packs below ${join(out, 'packs')}`);
  } finally {
    await tool.close();
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) main(process.argv.slice(2));
