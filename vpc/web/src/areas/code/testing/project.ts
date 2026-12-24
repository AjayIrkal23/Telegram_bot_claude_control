import type { Entry, Hit, Repository } from '../types/code.ts';
import { AT, FakeDisk, PROJECT } from './disk.ts';

/** A small project for the scenes: real programs in several languages, so that colours, folds and long lines can be judged. */

export const APP = `import { holdPage, type Reason } from '../core/hold.ts';
import type { Camera, Face } from './types.ts';

/** How long a face may be away before the screen is locked. */
const AWAY_MS = 30_000;
const NAMES = new Map<string, Face>([['mercy', { id: 7, score: 0.94 }]]);

export type State = 'open' | 'locked' | 'learning';

/** Looks at every picture of the camera, and says who is there. */
export async function* guard(camera: Camera, limit = AWAY_MS): AsyncGenerator<State> {
  let seen = Date.now();
  let state: State = 'open';
  for await (const frame of camera.frames({ every: 250, size: [640, 480] })) {
    const found = frame.faces.filter(({ score }) => score > 0.8 && NAMES.has(frame.nameOf(score) ?? ''));
    if (found.length) seen = frame.at;                          // somebody whom it knows
    const next = frame.at - seen > limit ? 'locked' : 'open';
    if (next === state) continue;
    state = next;
    if (state === 'locked') {
      return hold(\`nobody for \${Math.round((frame.at - seen) / 1000)} s\`);
    }
    yield state;
  }
}

function hold(reason: Reason): void {
  const release = holdPage();
  try { camera.pause(); } finally { release(); }
  console.info('locked:', reason, /^nobody for (\\d+) s$/.test(reason) ? null : undefined);
}

export class Learning {
  #faces: Face[] = [];
  static readonly least = 12;

  add(face: Face): boolean {
    this.#faces.push(face);
    return this.#faces.length >= Learning.least;
  }
}
`;
export const GUARD = `"""Looks whether somebody he knows sits at the PC."""
import asyncio
from dataclasses import dataclass, field

LIMIT = 30


@dataclass
class Guard:
    camera: str
    seen: dict[str, float] = field(default_factory=dict)

    async def watch(self, frames, limit: int = LIMIT) -> None:
        # a face that is only half in the picture does not count
        async for frame in frames:
            name = frame.name or "nobody"
            if name not in self.seen and frame.score > 0.8:
                print(f"new face: {name!r} at {frame.at:.1f}")
            self.seen[name] = frame.at
            if frame.at - max(self.seen.values(), default=0) > limit:
                raise TimeoutError("nobody for 30 s")
`;
const README = '# Face guard\n\nLocks the screen when **nobody** he knows sits there.\n\n```ts\nconst guard = new Guard();\n```\n\n- [x] one camera\n- [ ] two cameras, see [the plan](docs/plan.md)\n';
const LONG = 'migration_of_the_recording_server_to_the_new_database_with_all_attachments_and_a_name_that_no_phone_can_show.test.ts';

export const files = (): Record<string, string> => ({
  [AT]: APP, [`${PROJECT.root}/src/guard.py`]: GUARD, [`${PROJECT.root}/README.md`]: README, [`${PROJECT.root}/package.json`]: '{\n  "name": "face_detect",\n  "version": "1.4.0",\n  "private": true\n}\n',
  [`${PROJECT.root}/.env`]: 'CAMERA=/dev/video0\nTHRESHOLD=0.8\n', [`${PROJECT.root}/src/${LONG}`]: `// ${'a line that goes on and on, '.repeat(12)}\nexport const one = 1;\n`,
  [`${PROJECT.root}/src/types.ts`]: 'export type Face = { id: number; score: number };\n',
});

const entry = (name: string, type: Entry['type'] = name.includes('.') ? 'file' : 'dir'): Entry => ({ name, type, size: 2048 });
export const FOLDERS: Record<string, Entry[]> = {
  [PROJECT.root]: [...['.git', '.github', 'docs', 'models', 'node_modules', 'src', 'tests'].map((name) => entry(name, 'dir')), ...['.env', '.gitignore', 'package.json', 'pyproject.toml', 'README.md', 'tsconfig.json'].map((name) => entry(name, 'file'))],
  [`${PROJECT.root}/src`]: [entry('camera', 'dir'), entry('app.ts'), entry('guard.py'), entry('hold.ts'), entry(LONG), entry('new_face.py'), entry('types.ts')],
  [`${PROJECT.root}/src/camera`]: [entry('frames.ts'), entry('usb.ts')], [`${PROJECT.root}/tests`]: [entry('app.test.ts'), entry('guard_test.py')],
};
export const list = ({ path, page }: { path: string; page: number }) => ({ path, parent: null, entries: page ? [] : FOLDERS[path] ?? [], total: FOLDERS[path]?.length ?? 0, page_size: 200 });

export const GIT: Repository = {
  root: PROJECT.root, branch: 'camera-by-name', detached: false, upstream: 'origin/camera-by-name', ahead: 2, behind: 0, ignored: ['node_modules/', '.env'], more: false,
  rows: [{ path: 'src/app.ts', index: '.', work: 'M' }, { path: 'src/guard.py', index: 'M', work: 'M' }, { path: 'src/hold.ts', from: 'src/keep.ts', index: 'R', work: '.' }, { path: 'src/new_face.py', index: '.', work: '?' }, { path: 'tests/old_test.py', index: '.', work: 'D' }],
};
export const OLD_APP = APP.replace("score > 0.8 && NAMES.has(frame.nameOf(score) ?? '')", 'score > 0.6').replace('    if (next === state) continue;\n', '').replace('  static readonly least = 12;\n', '  static readonly least = 8;\n  static readonly most = 40;\n');

export const HITS: Hit[] = [
  { path: 'src/app.ts', line: 11, col: 23, len: 5, text: 'export async function* guard(camera: Camera, limit = AWAY_MS): AsyncGenerator<State> {' }, { path: 'src/guard.py', line: 9, col: 6, len: 5, text: 'class Guard:' },
  { path: 'README.md', line: 1, col: 7, len: 5, text: '# Face guard' }, { path: 'README.md', line: 6, col: 6, len: 5, text: 'const guard = new Guard();' },
  { path: 'tests/guard_test.py', line: 88, col: 412, len: 5, text: `${'x = check(1, 2, 3); '.repeat(6)}guard.watch(frames) and then a lot more that nobody can read on a phone`, at: 120 },
];
export const TERMS = [
  { id: 't00000001', title: 'build', root: false, folder: `${PROJECT.root}/src`, command: 'node', created: 1_766_480_000, dead: false, status: null, viewers: 0 },
  { id: 't00000002', title: 'notes', root: false, folder: '/home/mercy', command: 'zsh', created: 1_766_480_000, dead: false, status: null, viewers: 0 },
];
export { AT, FakeDisk, LONG, PROJECT };
