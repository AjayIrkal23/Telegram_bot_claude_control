import { expect, it } from 'vitest';
import { snug } from './snug.ts';

/** What Chrome says of Cascadia Mono, measured on 23 December. Whether a frame really has no gap, check.mjs looks at in a window. */
const cascadia = (px: number) => ({ line: { up: Math.round(px * 0.928), down: Math.round(px * 0.234) }, frame: { up: px * 0.953, down: px * 0.25 } });

it('leaves a size alone at which a frame fills its line, and takes the nearest one else', () => {
  // At a density like 2.625 a row begins in the middle of a pixel and needs a little more: there the next step is taken.
  expect([1, 2, 2.625, 3].map((density) => snug(14, density, cascadia))).toEqual([14, 14, 14.125, 14]);
  for (const density of [1, 1.5, 2, 2.25, 2.625, 2.75, 3, 3.5]) {
    for (let px = 8; px <= 24; px += 1) {
      const size = snug(px, density, cascadia);
      expect(Math.abs(size - px)).toBeLessThanOrEqual(1.5);
      if (size === px) continue;
      const { line, frame } = cascadia(size);
      expect(Math.min(frame.up - line.up, frame.down - line.down), `${px} px at ${density}`).toBeGreaterThan(0);
    }
  }
});

it('leaves the size alone when nobody can measure, or none near by is right', () => {
  const none = { up: 0, down: 0 };
  expect(snug(13, 2, () => ({ line: none, frame: none }))).toBe(13);
  expect(snug(13, 2, () => ({ line: { up: 12, down: 3 }, frame: none }))).toBe(13);
});
