import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  // Tests read shared vectors in `vpc/tests/data`. Without this a `?raw` import of them is refused whenever the test file
  // comes from the cache and the vectors have changed, because only a fresh transform of the importer allows it.
  server: { fs: { allow: ['..'] } },
  test: {
    environment: 'jsdom',
    environmentOptions: { jsdom: { url: 'https://pc.docketrun.in/' } },
    include: ['src/**/*.test.{ts,tsx}'],
    globalSetup: ['src/core/testing/registry.mjs'],
    setupFiles: ['src/core/testing/setup.ts'],
    css: { include: [/tokens\.css/], modules: { classNameStrategy: 'non-scoped' } },
  },
});
