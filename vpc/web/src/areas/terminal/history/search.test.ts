import { describe, expect, it } from 'vitest';
import { aside, find, prompts } from './search.ts';

const at = (text: string) => { const lines = text.split('\n'); return prompts(lines).map((line) => lines[line]); };

describe('from prompt to prompt', () => {
  it('finds the commands of bash, also in other folders and as root', () => {
    expect(at('mercy@mercy:~$ ls\na.txt  b.txt\nmercy@mercy:~$ cd /usr\nmercy@mercy:/usr$ echo "5 $ each"\n5 $ each\nmercy@mercy:/usr$'))
      .toEqual(['mercy@mercy:~$ ls', 'mercy@mercy:~$ cd /usr', 'mercy@mercy:/usr$ echo "5 $ each"', 'mercy@mercy:/usr$']);
    expect(at('root@girni:/var/log# tail x\n# a comment in the file\nroot@girni:/var/log#')).toEqual(['root@girni:/var/log# tail x', 'root@girni:/var/log#']);
  });

  it('finds those of a zsh with an arrow, and of one whose prompt has two lines', () => {
    expect(at('➜  face_detect git:(main) ✗ npm test\n42 passed\n➜  face_detect git:(main) ✗')).toHaveLength(2);
    const starship = '\nmercy in ~/CODE_FILES/face_detect on  main via  v24\n❯ npm test\n> vitest run\n ❯ src/a.test.ts\n\nmercy in ~/CODE_FILES on  main\n❯ git push\n\nmercy in ~\n❯';
    expect(at(starship)).toEqual(['❯ npm test', '❯ git push', '❯']);
  });

  it('finds nothing where there is one prompt only, none, or an empty screen', () => {
    expect(at('mercy@mercy:~$')).toEqual([]);
    expect(at('downloading 100%\n95 files done')).toEqual([]);
    expect(at('')).toEqual([]);
    expect(at('100% done\n100% done again\nready')).toEqual([]);
  });
});

describe('sideways to a hit', () => {
  it('stands at the left edge when the hit fits there, stays while the hit shows, and else goes just so far', () => {
    expect(aside(300, 390, 100, 160)).toBe(0);
    expect(aside(300, 390, 500, 560)).toBe(300);
    expect(aside(0, 390, 500, 560)).toBe(170);
    expect(aside(800, 390, 500, 560)).toBe(170);
    expect(aside(0, 100, 200, 500)).toBe(200);                               // wider than the window: its beginning
  });
});

describe('find', () => {
  it('counts every place, with and without the case', () => {
    const lines = ['Error: no error here', 'nothing', 'ERROR'];
    expect(find(lines, 'error', false)).toEqual([{ line: 0, from: 0, to: 5 }, { line: 0, from: 10, to: 15 }, { line: 2, from: 0, to: 5 }]);
    expect(find(lines, 'error', true)).toEqual([{ line: 0, from: 10, to: 15 }]);
    expect(find(lines, '', false)).toEqual([]);
    expect(find(['a.b*c'], '.b*', false)).toHaveLength(1);
    expect(find(['aaaa'], 'aa', true)).toHaveLength(2);
  });

  it('looks through 10,000 lines at once', () => {
    const lines = Array.from({ length: 10_000 }, (_, i) => `${i} the quick brown fox jumps over the lazy dog and finds needle${i % 100}`);
    const began = performance.now();
    expect(find(lines, 'NEEDLE7', false)).toHaveLength(1100);
    expect(performance.now() - began).toBeLessThan(200);
  });
});
