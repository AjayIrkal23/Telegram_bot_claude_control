// What there is to press and to see, read out of the code: qa/out/<area>/list.json.
//   node qa/list.mjs <area>     writes the list of the area
//   node qa/list.mjs --check    every file of src/ and every page of the registry stands in exactly one area
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parse, rewrite, shown } from './runtime/places.mjs';

export const WEB = fileURLToPath(new URL('..', import.meta.url)).replace(/\/$/, '');
export const AREAS = JSON.parse(readFileSync(new URL('./areas.json', import.meta.url), 'utf8'));
/** What can be seen of a page besides its filled form (visual-check.md 1), and what comes back from an action. */
export const STATES = ['filled', 'loading', 'empty', 'error', 'offline', 'locked', 'longest', 'shared', 'no-desktop'];
export const ANSWERS = ['refused', 'busy', 'need_phone', 'offline', 'lost'];

const glob = (pattern) => new RegExp(`^${pattern.replace(/[.+^$()|[\]\\]/g, '\\$&').replace(/\{([^}]*)\}/g, (_, list) => `(${list.split(',').join('|')})`)
  .replace(/\*\*|\*/g, (stars) => (stars === '**' ? '.*' : '[^/]*'))}$`);

export function inArea(file, entries) {
  const files = entries.filter((entry) => !entry.startsWith('page:'));
  return files.some((entry) => !entry.startsWith('!') && glob(entry).test(file))
    && !files.some((entry) => entry.startsWith('!') && glob(entry.slice(1)).test(file));
}

export const pagesOf = (entries) => entries.filter((entry) => entry.startsWith('page:')).map((entry) => entry.slice(5));

export function sources(root = WEB) {
  return readdirSync(join(root, 'src'), { recursive: true, withFileTypes: true }).filter((entry) => entry.isFile())
    .map((entry) => relative(root, join(entry.parentPath, entry.name)).replaceAll('\\', '/')).sort();
}

/** Faults of areas.json: a file or a page in no area or in two. */
export function check(files, pages, areas = AREAS) {
  const owners = (test) => Object.keys(areas).filter((area) => test(areas[area]));
  const said = (what, found) => (found.length === 1 ? [] : [`${what}: ${found.length ? `in ${found.join(' and ')}` : 'in no area'}`]);
  return [
    ...files.flatMap((file) => said(file, owners((entries) => inArea(file, entries)))),
    ...pages.flatMap((page) => said(`page ${page}`, owners((entries) => pagesOf(entries).includes(page)))),
  ];
}

/** Every site of every shown file, with the key under which the qa build writes it down. */
export function scan(root = WEB) {
  const sites = [];
  const components = [];
  for (const file of sources(root).filter(shown)) {
    const text = readFileSync(join(root, file), 'utf8');
    const found = parse(file, text);
    const { shift } = rewrite(file, text, 'marks');
    for (const site of found.sites) {
      if (site.type === 'unlisten') continue;
      const element = site.loc && `${file}:${site.loc.line}:${shift(site.loc.line, site.loc.col)}`;
      const at = site.type === 'jsx' ? `${element}:${site.prop}` : site.type === 'link' ? element : site.place;
      sites.push({ place: site.place, kind: 'control', name: site.name, file, type: site.type, at, element });
    }
    components.push(...found.components.map((one) => ({ ...one, kind: 'component', file })));
  }
  return { sites, components };
}

/** The controls of the pages that stand without the app (ui-shell.md 10.7). */
function plainPages(root) {
  const file = 'public/offline.html';
  if (!existsSync(join(root, file))) return [];
  const found = readFileSync(join(root, file), 'utf8').match(/<(a|button)\b[^>]*>[^<]*/g) ?? [];
  return found.map((tag, i) => ({ place: `${file}#plain/${tag.slice(1, tag.startsWith('<a') ? 2 : 7)}[${i}]`, kind: 'control', name: tag.split('>')[1].trim() || 'link', file }));
}

const questionNames = (entry) => [
  ...(entry.ask ? [`question:${entry.id}`] : []),
  ...Object.entries(entry.ask_if ?? {}).map(([key, value]) => `question:${entry.id}(${key}=${[value].flat().join('|')})`),
];

/** `actions`: the entries of the registry (python), for the questions of the area's pages. */
export function list(area, { root = WEB, areas = AREAS, actions = [] } = {}) {
  const entries = areas[area];
  if (!entries) throw new Error(`there is no area "${area}": ${Object.keys(areas).join(' ')}`);
  const own = (file) => inArea(file, entries);
  const { sites, components } = scan(root);
  const pages = pagesOf(entries);
  const item = (place, kind, name, file = '') => ({ place, kind, name, file });
  // A question of a page that no area claims is asked by the core (the sheets of the shell).
  const claimed = new Set(Object.values(areas).flatMap(pagesOf));
  const asked = actions.filter((entry) => pages.includes(entry.panel) || (area === 'core' && !claimed.has(entry.panel)));
  return [
    ...sites.filter((site) => own(site.file)),
    ...(area === 'core' ? plainPages(root) : []),
    ...pages.map((page) => item(`page:${page}`, 'page', page)),
    ...pages.flatMap((page) => STATES.map((state) => item(`state:${page}:${state}`, 'state', `${page} ${state}`))),
    ...components.filter((one) => own(one.file)),
    ...asked.flatMap((entry) => questionNames(entry).map((place) => item(place, 'question', entry.title))),
    ...ANSWERS.map((answer) => item(`answer:${answer}`, 'answer', answer)),
  ];
}

export function outDir(area, root = WEB) {
  const dir = join(root, 'qa/out', area);
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(root, 'qa/out/.gitignore'), '*\n');          // what runs write is never committed
  return dir;
}

export async function actions() {
  const { readRegistry } = await import('../src/core/testing/registry.mjs');
  const registry = readRegistry();
  return Object.values(Object.fromEntries(Object.values(registry.actions).flat().map((entry) => [entry.id, entry])));
}

/** Every page of the registry (vpc/common/registry.py). */
export function registryPages(vpc = join(WEB, '..')) {
  const script = `import json, sys; sys.path.insert(0, ${JSON.stringify(join(vpc, '..'))}); from vpc.common import registry; print(json.dumps(registry.PAGES))`;
  const venv = join(vpc, '.venv/bin/python');
  return JSON.parse(execFileSync(existsSync(venv) ? venv : 'python3', ['-B', '-c', script], { encoding: 'utf8' }));
}

async function main(args) {
  if (args[0] === '--check' || !args.length) {
    const faults = check(sources(), registryPages());
    faults.forEach((fault) => console.log(fault));
    console.log(faults.length ? `${faults.length} faults in qa/areas.json` : 'every file and every page is in exactly one area');
    return faults.length ? 1 : 0;
  }
  const found = list(args[0], { actions: await actions() });
  writeFileSync(join(outDir(args[0]), 'list.json'), JSON.stringify(found, null, 1));
  const count = found.reduce((all, one) => ({ ...all, [one.kind]: (all[one.kind] ?? 0) + 1 }), {});
  console.log(`${args[0]}: ${Object.entries(count).map(([kind, n]) => `${n} ${kind}`).join(', ')} -> qa/out/${args[0]}/list.json`);
  return 0;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) process.exitCode = await main(process.argv.slice(2));
