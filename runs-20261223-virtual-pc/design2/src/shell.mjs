// What stands in the terminals and in the editor: coloured TypeScript and Python, a Claude Code session, a shell.
import { SPLIT_TS } from './data.mjs';
import { esc } from './kit.mjs';

const TS = /(\/\*\*[\s\S]*?\*\/|\/\/[^\n]*)|('[^'\n]*'|`[^`]*`)|\b(import|from|type|const|export|function|return|if|for|new)\b|\b(number|boolean|string|DOMRect|PcId|true|false)\b|\b(\d+(?:\.\d+)?)\b|\b([a-zA-Z_]\w*)(?=\(|<number>\()|\b([A-Z][A-Z_]+)\b/g;
const PY = /("""[\s\S]*?"""|#[^\n]*)|("[^"\n]*")|\b(from|import|class|def|return)\b|\b(str|int|tuple|True|False|Line)\b|\b(\d+)\b|(@?\b[a-zA-Z_]\w*)(?=\()|\b([A-Z][A-Z_0-9]+)\b/g;
const KIND = ['c', 's', 'k', 't', 'n', 'f', 'v'];

function paint(code, rules) {
  let out = '';
  let last = 0;
  for (const hit of code.matchAll(rules)) {
    const at = hit.slice(1).findIndex((part) => part !== undefined);
    out += esc(code.slice(last, hit.index));
    const parts = hit[0].split('\n').map((line) => `<span class="${KIND[at]}">${esc(line)}</span>`);
    out += parts.join('\n');
    last = hit.index + hit[0].length;
  }
  return out + esc(code.slice(last));
}

export const paintTs = (code) => paint(code, TS);

/** The editor: numbers, the current line, what "find" found, and lines that changed since the last commit. */
export function editor(code, { lang = 'ts', find = '', current = 0, found = 0, changed = [], from = 1 } = {}) {
  let seen = 0;
  return paint(code, lang === 'py' ? PY : TS).split('\n').map((line, i) => {
    const n = i + from;
    const text = !find ? line : line.replace(new RegExp(`(?<![\\w])${find}(?![\\w])`, 'g'), () => { seen += 1; return `<mark class="${seen === found ? 'at' : ''}">${find}</mark>`; });
    const deep = text.length - text.trimStart().length;
    return `<div class="cl${n === current ? ' cur' : ''}${changed.includes(n) ? ' chg' : ''}"><i>${n}</i><code style="--deep:${deep}ch">${text || ' '}</code></div>`;
  }).join('');
}

/** Breaks a text into lines of `cols` signs, the way Claude Code does, with the second line hanging. */
function wrap(text, cols, first, hang) {
  const lines = [];
  let line = first;
  for (const word of text.split(' ')) {
    const bare = line.replace(/<[^>]+>/g, '');
    if (bare.length + word.length + (bare.trim() ? 1 : 0) > cols && bare.trim()) { lines.push(line); line = hang + word; } else line += (line === first || line === hang ? '' : ' ') + word;
  }
  return [...lines, line];
}

const tool = (name, what) => `<b class="g">●</b> <b>${name}</b>(${esc(what)})`;
const row = (cls, line) => `<div class="tl ${cls}">${line || ' '}</div>`;

/** The end of a session with Claude Code in a terminal of `cols` columns. `long` adds what stands above it on a computer. */
export function claude(cols, { long = false, tail = true } = {}) {
  const source = SPLIT_TS.split('\n');
  const at = source.findIndex((line) => line.startsWith('export function place')) + 1;
  const code = (n) => paintTs(source[n - 1]);
  const number = (n, mark = ' ') => `<span class="ln">     ${String(n).padStart(2)} ${mark}</span>`;
  const say = (text) => wrap(text, cols, '● ', '  ').map((line) => row('', line.startsWith('●') ? `<span class="hi">●</span>${esc(line.slice(1))}` : esc(line)));
  const ask = (text) => wrap(text, cols, '❯ ', '  ').map((line) => row('ask', line.startsWith('❯') ? `<span class="d">❯</span>${esc(line.slice(1))}` : esc(line)));
  const out = [];
  if (long) {
    out.push(row('', tool('Bash', 'git switch -c split-edge')), row('', '<span class="d">  ⎿  Switched to a new branch \'split-edge\'</span>'), row('', ''));
    out.push(...ask('The edge between the picture and the mouse area jumps back when I open the screen again. Keep it where I put it, for each PC.'), row('', ''));
    out.push(row('', tool('Search', 'pattern: "split", path: "src/screen"')), row('', '<span class="d">  ⎿  Found 4 files</span>'), row('', ''));
    out.push(row('', tool('Read', 'src/screen/split.ts')), row('', `<span class="d">  ⎿  Read ${source.length - 2} lines</span>`), row('', ''));
  }
  out.push(...say('I keep the place per PC, upright and sideways apart, and read it when the screen opens.'), row('', ''));
  out.push(row('', tool('Update', 'src/screen/split.ts')), row('', '<span class="d">  ⎿  Added 3 lines, removed 1 line</span>'));
  out.push(row('num', `${number(at)} ${code(at)}`));
  out.push(row('num del', `${number(at + 1, '-')} <span>  return upright ? 0.5 : 0.3;</span>`));
  for (const n of [at + 1, at + 2, at + 3]) out.push(row('num add', `${number(n, '+')} ${code(n)}`));
  out.push(row('num', `${number(at + 4)} ${code(at + 4)}`), row('', ''));
  out.push(row('', tool('Bash', 'npx vitest run src/screen')));
  out.push(row('', '  <span class="d">⎿</span>  <span class="g">✓</span> split.test.ts <span class="d">(14 tests) 212 ms</span>'));
  out.push(row('', '     <span class="d">Test Files</span>  <span class="g">1 passed</span> <span class="d">(1)</span>'), row('', ''));
  if (tail) out.push(...say('All 14 pass. Now the double tap and the open phone keyboard.'), row('', ''));
  out.push(row('', '<span class="o">✻ Testing the double tap…</span> <span class="d">(1m 12s · ↓ 2.4k tokens)</span>'), row('', ''));
  out.push(row('rule', ''), row('', '<span class="hi">❯</span> <u class="cur"> </u>'), row('rule', ''));
  out.push(row('', '  <span class="m">⏵⏵ accept edits on</span> <span class="d">(shift+tab to cycle)</span>'));
  return `<div class="lines">${out.join('')}</div>`;
}

const PROMPT = (where, branch) => `<span class="g">mercy</span> <span class="b">${where}</span>${branch ? ` <span class="m">${branch}</span>` : ''} <span class="hi">❯</span>`;

/** A shell beside it: git and the tests. */
export function shell({ short = false } = {}) {
  const lines = [
    `${PROMPT('~/assist/web', 'split-edge')} git status -sb`,
    '<span class="d">##</span> <span class="g">split-edge</span><span class="d">...</span><span class="r">origin/split-edge</span> <span class="d">[ahead 2]</span>',
    ' <span class="r">M</span> src/screen/split.ts',
    ' <span class="r">M</span> src/screen/split.test.ts',
    '<span class="r">??</span> src/screen/SplitHandle.tsx',
    `${PROMPT('~/assist/web', 'split-edge')} git diff --stat`,
    ' src/screen/split.ts      | 11 <span class="g">+++++++++</span><span class="r">--</span>',
    ' src/screen/split.test.ts | 38 <span class="g">++++++++++++++++++++++</span>',
    ' 2 files changed, 47 insertions(+), 2 deletions(-)',
    `${PROMPT('~/assist/web', 'split-edge')} npm run build`,
    '<span class="d">vite v8.4.5 building for production...</span>',
    '<span class="g">✓</span> 412 modules transformed.',
    '<span class="d">dist/assets/</span><span class="c">main.css</span>   41.60 kB <span class="d">│ gzip:</span>  9.12 kB',
    '<span class="d">dist/assets/</span><span class="c">main.js</span>   318.44 kB <span class="d">│ gzip:</span> 98.03 kB',
    '<span class="g">✓ built in 1.84s</span>',
    `${PROMPT('~/assist/web', 'split-edge')} <u class="cur"> </u>`,
  ];
  return `<div class="lines">${(short ? lines.slice(5) : lines).map((line) => row('', line)).join('')}</div>`;
}
