// The build of the visual check: the app of `vite.config.ts`, with JSX that says where each element was written and with the
// other handlers wrapped. Nothing of it is in the build that ships. QA_ROOT: another folder with `index.html` and `src/`.
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, mergeConfig } from 'vite';
import shipped from '../vite.config.ts';
import { marks } from './runtime/transform.mjs';

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url));

export default defineConfig((env) => {
  const root = process.env.QA_ROOT ? resolve(process.env.QA_ROOT) : here('..');
  const config = mergeConfig(shipped(env), {
    root,
    plugins: [marks(root)],
    resolve: { alias: { 'qa-jsx': here('./runtime'), react: here('../node_modules/react') } },
    oxc: { jsx: { runtime: 'automatic', development: true, importSource: 'qa-jsx' } },
  });
  if (process.env.QA_ROOT) config.build = { ...config.build, rolldownOptions: {} };
  return config;
});
