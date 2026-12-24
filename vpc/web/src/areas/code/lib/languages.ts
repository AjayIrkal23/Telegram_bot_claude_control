import { LanguageDescription, LanguageSupport, StreamLanguage, type StreamParser } from '@codemirror/language';

/** Each language is a file of its own and comes when a text of it is opened. */
const old = (mode: Promise<StreamParser<unknown>>) => mode.then((parser) => new LanguageSupport(StreamLanguage.define(parser)));
const script = (config: { jsx?: boolean; typescript?: boolean }) => () => import('@codemirror/lang-javascript').then(({ javascript }) => javascript(config));

type Known = { name: string; short: string[]; ends?: string; files?: RegExp; load: () => Promise<LanguageSupport> };
const KNOWN: Known[] = [
  { name: 'TypeScript', short: ['ts', 'typescript'], ends: 'ts mts cts', load: script({ typescript: true }) },
  { name: 'TSX', short: ['tsx'], ends: 'tsx', load: script({ typescript: true, jsx: true }) },
  { name: 'JavaScript', short: ['js', 'javascript', 'node'], ends: 'js mjs cjs', load: script({}) },
  { name: 'JSX', short: ['jsx'], ends: 'jsx', load: script({ jsx: true }) },
  { name: 'Python', short: ['py', 'python'], ends: 'py pyi pyw', load: () => import('@codemirror/lang-python').then(({ python }) => python()) },
  { name: 'Go', short: ['go', 'golang'], ends: 'go', load: () => import('@codemirror/lang-go').then(({ go }) => go()) },
  { name: 'JSON', short: ['json'], ends: 'json jsonc json5 jsonl webmanifest map', load: () => import('@codemirror/lang-json').then(({ json }) => json()) },
  { name: 'YAML', short: ['yaml', 'yml'], ends: 'yaml yml', load: () => import('@codemirror/lang-yaml').then(({ yaml }) => yaml()) },
  { name: 'CSS', short: ['css', 'scss', 'less'], ends: 'css scss less', load: () => import('@codemirror/lang-css').then(({ css }) => css()) },
  { name: 'HTML', short: ['html', 'vue', 'svelte', 'xml'], ends: 'html htm vue svelte xml svg', load: () => import('@codemirror/lang-html').then(({ html }) => html()) },
  { name: 'Markdown', short: ['md', 'markdown'], ends: 'md mdx markdown', load: () => import('@codemirror/lang-markdown').then(({ markdown }) => markdown({ codeLanguages: LANGUAGES })) },
  { name: 'SQL', short: ['sql', 'postgres'], ends: 'sql', load: () => import('@codemirror/lang-sql').then(({ sql, PostgreSQL }) => sql({ dialect: PostgreSQL })) },
  { name: 'Shell', short: ['sh', 'bash', 'zsh', 'shell', 'console'], ends: 'sh bash zsh ksh', files: /^\.(bash|zsh|profile|envrc).*|^PKGBUILD$/,
    load: () => old(import('@codemirror/legacy-modes/mode/shell').then(({ shell }) => shell)) },
  { name: 'Dockerfile', short: ['dockerfile', 'docker'], ends: 'dockerfile', files: /^(Dockerfile|Containerfile)(\..*)?$/i,
    load: () => old(import('@codemirror/legacy-modes/mode/dockerfile').then(({ dockerFile }) => dockerFile)) },
  { name: 'TOML', short: ['toml'], ends: 'toml', files: /^(uv|poetry|Cargo)\.lock$/, load: () => old(import('@codemirror/legacy-modes/mode/toml').then(({ toml }) => toml)) },
  { name: 'Settings', short: ['ini', 'env', 'conf', 'properties'], ends: 'ini conf cfg properties service timer socket desktop env', files: /^\.env(\..*)?$|^\.(editorconfig|gitconfig|npmrc)$/,
    load: () => old(import('@codemirror/legacy-modes/mode/properties').then(({ properties }) => properties)) },
];

export const LANGUAGES: LanguageDescription[] = KNOWN.map(({ name, short, load }) => LanguageDescription.of({ name, alias: short, load }));
export const PLAIN = 'Plain text';
export const NAMES = [...LANGUAGES.map(({ name }) => name), PLAIN];

/** By the name of the file, else by its first line. */
export function languageOf(file: string, firstLine: string): string {
  const end = file.includes('.') ? file.slice(file.lastIndexOf('.') + 1).toLowerCase() : '';
  const named = KNOWN.find(({ files }) => files?.test(file)) ?? KNOWN.find(({ ends }) => end && ends?.split(' ').includes(end));
  if (named) return named.name;
  const program = /^#!\s*(?:\S*\/)?([^/\s]+)(?:\s+(?:-S\s+)?([^\s-]\S*))?/.exec(firstLine);
  if (!program) return PLAIN;
  const run = program[1] === 'env' ? program[2] ?? '' : program[1];
  if (/^python/.test(run)) return 'Python';
  if (/^(ba|z|da|k)?sh$/.test(run)) return 'Shell';
  if (/^(ts-node|tsx|deno|bun)$/.test(run)) return 'TypeScript';
  return run === 'node' ? 'JavaScript' : PLAIN;
}

/** Nothing for plain text, and nothing when it does not come: colours are no reason to keep a file from him. */
export async function loadLanguage(name: string): Promise<LanguageSupport | null> {
  try { return await LANGUAGES.find((one) => one.name === name)?.load() ?? null; } catch { return null; }
}

/** What one step to the right is in this file; where the file does not say, what its language has. */
export function indentOf(lines: Iterable<string>, language: string): string {
  const steps = new Map<number, number>();
  let [tabs, spaces, before, seen] = [0, 0, 0, 0];
  for (const line of lines) {
    if (!line.trim()) continue;
    if (line[0] === '\t') tabs += 1;
    const wide = /^ */.exec(line)![0].length;
    if (wide > 1) spaces += 1;                              // a single one is the star of a comment
    const step = Math.abs(wide - before);
    if (step > 1 && line[wide] !== '*') steps.set(step, (steps.get(step) ?? 0) + 1);
    before = wide;
    seen += 1;
    if (seen > 3000) break;
  }
  if (tabs > spaces) return '\t';
  const [usual] = [...steps].filter(([step]) => step <= 8).sort((a, b) => b[1] - a[1] || a[0] - b[0]);
  if (usual) return ' '.repeat(usual[0]);
  return language === 'Go' ? '\t' : ' '.repeat(language === 'Python' ? 4 : 2);
}
