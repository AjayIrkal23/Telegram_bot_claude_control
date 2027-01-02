import { describe, expect, it } from 'vitest';
import type { Pc } from '../../../core/index.ts';
import { systemOf } from '../../../core/system.ts';
import { findPaths, whole } from './paths.ts';

const linux = systemOf({ system: 'linux' } as Pc);
const windows = systemOf({ system: 'windows' } as Pc);
const seen = (text: string, win = false) => findPaths(text, win).map(({ path, line, column }) => [path, line, column].filter((part) => part !== undefined).join('|'));

describe('paths in the output', () => {
  it('knows them with line and column, in every way that tools write them', () => {
    expect(seen('  at hold (src/app.ts:42:7)')).toEqual(['src/app.ts|42|7']);
    expect(seen('src/app.ts(42,7): error TS2304: Cannot find name')).toEqual(['src/app.ts|42|7']);
    expect(seen('  File "/home/x/a b.py", line 12, in run')).toEqual(['/home/x/a b.py|12']);       // the quotes say where it ends
    expect(seen('  File "/home/x/ab.py", line 12, in run')).toEqual(['/home/x/ab.py|12']);
    expect(seen('./x.py ../y/z.go:3 ~/notes.md /etc/hosts app.ts:10: warning')).toEqual(['./x.py', '../y/z.go|3', '~/notes.md', '/etc/hosts', 'app.ts|10']);
    expect(seen('--config=conf/dev.json')).toEqual(['conf/dev.json']);
    expect(seen('modified:   vpc/agent/term/view.py')).toEqual(['vpc/agent/term/view.py']);
  });

  it('marks exactly the characters that belong to it', () => {
    for (const [text, marked] of [['see src/app.ts:4:2: ok', 'src/app.ts:4:2'], ['open "/a b/c.txt".', '/a b/c.txt'], ['in ./x.py.', './x.py']]) {
      const [link] = findPaths(text);
      expect(text.slice(link.from, link.to)).toBe(marked);
    }
  });

  it('knows names of other scripts, and blanks and brackets between quotes', () => {
    expect(seen('ಕನ್ನಡ.py:12 and docs/отчёт.md, src/日本.ts')).toEqual(['ಕನ್ನಡ.py|12', 'docs/отчёт.md', 'src/日本.ts']);
    expect(seen('ls "/tmp/a (1) [b].txt" ./données/é.txt')).toEqual(['/tmp/a (1) [b].txt', './données/é.txt']);
  });

  it('leaves alone what is none', () => {
    for (const text of ['https://claude.ai/code/x', 'and/or', '12/24', 'a / b', '//', 'Dec 23 10:42:07', 'v1.2.3', 'npm test', 'main.ts', '100%', 'ratio 3:4']) {
      expect(seen(text), text).toEqual([]);
    }
  });

  it('knows those of Windows', () => {
    expect(seen('C:\\Users\\x\\app.ts:42:7 and src\\a.ts:3', true)).toEqual(['C:\\Users\\x\\app.ts|42|7', 'src\\a.ts|3']);
  });
});

describe('the whole path', () => {
  it('counts from the folder of the terminal, or from his home folder', () => {
    expect(whole('src/app.ts', '/home/x/face', '/home/x', linux)).toBe('/home/x/face/src/app.ts');
    expect(whole('./a/../b.ts', '/home/x/face', '/home/x', linux)).toBe('/home/x/face/b.ts');
    expect(whole('../../y', '/home/x/face', '/home/x', linux)).toBe('/home/y');
    expect(whole('../../../../../y', '/home/x', '/home/x', linux)).toBe('/y');
    expect(whole('~/notes.md', '/tmp', '/home/x', linux)).toBe('/home/x/notes.md');
    expect(whole('/etc//hosts', '/tmp', '/home/x', linux)).toBe('/etc/hosts');
    expect(whole('src\\a.ts', 'C:\\work', 'C:\\Users\\x', windows)).toBe('C:\\work\\src\\a.ts');
  });
});
