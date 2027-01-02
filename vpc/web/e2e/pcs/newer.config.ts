// The page of a newer version (tests.md 2, scenario 29): the same sources built with another number in vpc/changes.json,
// as the package of a later release would bring it.
import { join } from 'node:path';
import { defineConfig, mergeConfig, type UserConfig, type UserConfigFnObject } from 'vite';
import base from '../../vite.config.ts';

export const NEWER = '2099-01-01.1';
export const NEWS = 'A test says that this is new.';

export default defineConfig((env) => mergeConfig((base as UserConfigFnObject)(env), {
  root: join(import.meta.dirname, '../..'),
  plugins: [{
    name: 'newer-build', enforce: 'pre',
    transform: (code: string, id: string) => (id.endsWith('/vpc/changes.json') ? JSON.stringify([{ build: NEWER, what: [NEWS] }, ...JSON.parse(code)]) : null),
  }],
} satisfies UserConfig));
