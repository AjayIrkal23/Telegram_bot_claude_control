// What the build makes from vpc/pcs.json (contracts 20.1): one manifest for each PC, `manifests/<name>.webmanifest`, the first one's also
// as `manifest.webmanifest`, where the installer puts that of its own PC; and the addresses in the plain text of both pages, which is
// there for the day when their script does not start (ui-shell.md 10.7).   node scripts/manifests.mjs [folder]
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { APP_NAME, APP_SHORT } from '../src/core/name.ts';
import { systemOf } from '../src/core/system.ts';

const here = dirname(fileURLToPath(import.meta.url));
export const pcs = JSON.parse(readFileSync(resolve(here, '../../pcs.json'), 'utf8'));

/** Pictures of the app with made-up figures (scripts/shots.mjs). The browser shows them before it installs. */
export const SHOTS = [
  { name: 'phone-home', size: '780x1688', form: 'narrow', label: 'Your PCs' },
  { name: 'phone-terminal', size: '780x1688', form: 'narrow', label: systemOf(pcs[0]).terminal },
  { name: 'wide-home', size: '1440x900', form: 'wide', label: 'On a computer' },
];

const picture = (name, size) => ({ src: `/icons/${name}.png`, sizes: `${size}x${size}`, type: 'image/png' });
const shortcut = (name, pc, icon, view) => ({
  name: view ? `${name} of ${pc.name}` : name, ...(view ? { short_name: name } : {}), url: `/?pc=${encodeURIComponent(pc.name)}${view ? `&view=${view}` : ''}`,
  icons: [picture(`${icon}-192`, 192)],
});

/** `shots`: the names of the pictures that there are. The page of the first PC serves all of them, every other only its own. */
export function manifestFor(pc, shots = SHOTS.map(({ name }) => name)) {
  const first = pc.name === pcs[0].name;
  const others = first ? pcs.slice(1) : [];
  return {
    id: '/', name: first ? APP_NAME : `${APP_NAME} ${pc.name}`, short_name: first ? APP_SHORT : `${APP_SHORT} ${pc.name}`,
    description: 'Your PCs: screen, terminal, files and settings.', lang: 'en', start_url: '/', scope: '/', display: 'standalone',
    background_color: '#111317', theme_color: '#111317', categories: ['utilities'], launch_handler: { client_mode: ['focus-existing', 'auto'] },
    share_target: {
      action: '/share', method: 'POST', enctype: 'multipart/form-data',
      params: { title: 'title', text: 'text', url: 'url', files: [{ name: 'files', accept: ['*/*'] }] },
    },
    icons: [picture('icon-192', 192), picture('icon-512', 512), { ...picture('maskable-512', 512), purpose: 'maskable' }],
    // Chrome on Android shows three: the PC whose page opens anyway comes last.
    shortcuts: [
      shortcut('Screen', pc, 'screen', 'screen'), shortcut(systemOf(pc).terminal, pc, 'terminal', 'terminal'),
      ...[...others, pc].map((one) => shortcut(one.name, one, one.name)),
    ],
    screenshots: SHOTS.filter(({ name }) => shots.includes(name)).map(({ name, size, form, label }) => (
      { src: `/icons/shots/${name}.png`, sizes: size, type: 'image/png', form_factor: form, label })),
  };
}

/** Every page of the PCs, for a text that no script can fill. */
export const addresses = pcs.map(({ name, host }) => `${name}: <a href="https://${host}/">${host}</a>`).join(' · ');

const LOOK = ['page', 'text', 'hint', 'soft', 'corner'];

/** The page that is shown while the PC is away cannot load the app's styles, so it gets the few that it needs from tokens.css. */
export function offlineLook(tokens) {
  const [light, dark] = [tokens.match(/:root \{([^}]*)\}/)[1], tokens.match(/:root\[data-theme='dark'\] \{([^}]*)\}/)[1]];
  const take = (block) => LOOK.map((name) => [name, block.match(new RegExp(`--${name}: ([^;]+);`))?.[1]]).filter(([, value]) => value);
  const lacks = LOOK.filter((name) => !take(light).some(([found]) => found === name));
  if (lacks.length) throw new Error(`styles/tokens.css has no --${lacks.join(', --')} for offline.html`);
  return [light, dark].map((block) => take(block).map(([name, value]) => `--${name}: ${value};`).join(' '));
}

/** A picture that is named and not there would stop the installing without a word. */
function missing(manifest, folder) {
  const named = [...manifest.icons, ...manifest.shortcuts.flatMap(({ icons }) => icons), ...manifest.screenshots];
  return [...new Set(named.map(({ src }) => src))].filter((src) => !existsSync(join(folder, src)));
}

export function run(folder) {
  mkdirSync(join(folder, 'manifests'), { recursive: true });
  for (const [at, pc] of pcs.entries()) {
    const manifest = manifestFor(pc, SHOTS.map(({ name }) => name).filter((name) => existsSync(join(folder, `icons/shots/${name}.png`))));
    const lacks = missing(manifest, folder);
    if (lacks.length) throw new Error(`the manifest of ${pc.name} names pictures that are not there: ${lacks.join(', ')}. node scripts/shots.mjs makes them.`);
    const text = `${JSON.stringify(manifest, null, 1)}\n`;
    writeFileSync(join(folder, `manifests/${pc.name}.webmanifest`), text);
    if (at === 0) writeFileSync(join(folder, 'manifest.webmanifest'), text);
  }
  const [light, dark] = offlineLook(readFileSync(resolve(here, '../src/styles/tokens.css'), 'utf8'));
  for (const page of ['index.html', 'tg/index.html']) fill(join(folder, page), { PAGES: addresses });
  fill(join(folder, 'offline.html'), { LIGHT: light, DARK: dark });
  console.log(`made ${pcs.length} manifests and filled 3 pages`);
}

function fill(path, places) {
  let text = readFileSync(path, 'utf8');
  for (const [name, value] of Object.entries(places)) {
    if (!text.includes(`%${name}%`)) throw new Error(`${path} has no place %${name}%`);
    text = text.replaceAll(`%${name}%`, () => value);
  }
  writeFileSync(path, text);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) run(resolve(process.argv[2] ?? join(here, '../dist')));
