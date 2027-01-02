// The Vite plugin of the qa build: wraps what no JSX attribute carries (places.mjs).
import { relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { rewrite, shown } from './places.mjs';

const MARKS = fileURLToPath(new URL('./marks.js', import.meta.url));

/** `root`: the folder whose `src/` is marked. */
export function marks(root) {
  return {
    name: 'qa-marks',
    enforce: 'pre',
    transform(code, id) {
      const rel = relative(root, id).replaceAll('\\', '/');
      if (!rel.startsWith('src/') || !shown(rel)) return null;
      const out = rewrite(rel, code, MARKS);
      return out.code === code ? null : { code: out.code, map: null };
    },
  };
}
