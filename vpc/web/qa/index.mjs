// `--join`: the one place that writes the files of all areas (contracts 30.6): qa/out/verdicts.json and qa/out/index.html, with every
// line of each list, its sheet, its verdict, who gave it and when.
import { existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const read = (file, otherwise) => (existsSync(file) ? JSON.parse(readFileSync(file, 'utf8')) : otherwise);

/** The sheet, the verdicts and the open faults of each line of an area. */
export function areaLines(out, { exempt = {}, impossible = {} } = {}) {
  const items = read(join(out, 'list.json'), []);
  const cells = read(join(out, 'cells.json'), []);
  const verdicts = read(join(out, 'verdicts.json'), {});
  const sheets = existsSync(join(out, 'sheets')) ? readdirSync(join(out, 'sheets')).filter((file) => file.endsWith('.json')) : [];
  const where = new Map(sheets.flatMap((file) => read(join(out, 'sheets', file), { cells: [] }).cells.map((cell) => [cell.sha, cell.cell])));
  const covering = new Map();
  for (const cell of cells) for (const place of cell.covers) covering.set(place, [...covering.get(place) ?? [], cell]);
  // A finished press run names what it did not reach; what can come back and is not named there has nothing that changes a PC.
  const missing = read(join(out, 'missing.json'), null);
  return items.map((item) => {
    const own = covering.get(item.place) ?? [];
    const never = impossible[item.place.replace(/^state:/, '')] ?? (item.kind === 'answer' && !own.length && missing && !missing.includes(item.place) ? 'nothing of this area changes a PC' : '');
    const without = exempt[item.place] ? `exempt: ${exempt[item.place]}` : never ? `cannot be: ${never}` : '';
    const judged = own.map((cell) => ({ ...verdicts[cell.sha], sheet: where.get(cell.sha) })).filter((one) => one.verdict);
    const worst = judged.find((one) => one.weight === 'blocks') ?? judged.find((one) => one.weight === 'wrong') ?? judged.find((one) => one.verdict === 'fault') ?? judged[0];
    return {
      ...item, sheet: worst?.sheet ?? where.get(own[0]?.sha) ?? '', verdict: without || (worst ? `${worst.verdict}${worst.weight ? ` (${worst.weight}): ${worst.what}` : ''}` : ''),
      by: worst?.by ?? '', at: worst?.at ?? '', pictured: own.length > 0, open: !without && (!worst || ['blocks', 'wrong'].includes(worst.weight)),
    };
  });
}

/** Faults that the scripts found and that stay open whatever a looker says. */
export const scriptFaults = (out) => [
  ...read(join(out, 'presses.json'), []).flatMap((press) => press.faults.map((fault) => `${press.place} (${press.scene}, ${press.how}): ${fault}`)),
  ...read(join(out, 'contrast.json'), []).map((one) => `contrast ${one.scene} ${one.size} ${one.theme}: ${one.fault}`),
  ...read(join(out, 'missing.json'), []).map((place) => `not reached: ${place}`),
];

const escape = (text) => String(text).replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);

/** `areas`: {name: lines}. The first line says how much there is and how much of it nobody has judged. */
export function indexPage(areas) {
  const all = Object.entries(areas).flatMap(([area, lines]) => lines.map((line) => ({ ...line, area })));
  const count = (test) => all.filter(test).length;
  const head = `${count((l) => l.kind === 'control' && l.area !== 'chat')} controls, ${count((l) => l.kind === 'page')} pages, ${count((l) => l.kind === 'state')} states, `
    + `${count((l) => l.kind === 'control' && l.area === 'chat')} buttons of the bot; ${count((l) => !l.verdict)} without a verdict.`;
  const rows = all.map((l) => `<tr class="${l.open ? 'open' : ''}"><td>${[l.area, l.kind, l.place, l.sheet, l.verdict, l.by, l.at].map(escape).join('</td><td>')}</td></tr>`);
  return `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Visual check</title>`
    + '<style>body{font:14px/1.4 system-ui;margin:1rem}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:2px 6px;text-align:left;overflow-wrap:anywhere}.open{background:#fde8e8}</style>'
    + `<p><b>${escape(head)}</b></p><table><tr><th>${['Area', 'Kind', 'Place', 'Sheet', 'Verdict', 'By', 'At'].join('</th><th>')}</th></tr>${rows.join('')}</table>`;
}

/** Joins the areas that have a list below `root`/qa/out. */
export function joinAll(root, context = () => ({})) {
  const out = join(root, 'qa/out');
  const names = existsSync(out) ? readdirSync(out, { withFileTypes: true }).filter((e) => e.isDirectory() && existsSync(join(out, e.name, 'list.json'))).map((e) => e.name) : [];
  const areas = Object.fromEntries(names.map((name) => [name, areaLines(join(out, name), context(name))]));
  writeFileSync(join(out, 'verdicts.json'), JSON.stringify(Object.assign({}, ...names.map((name) => read(join(out, name, 'verdicts.json'), {}))), null, 1));
  writeFileSync(join(out, 'index.html'), indexPage(areas));
  return areas;
}
