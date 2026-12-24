import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    environmentOptions: { jsdom: { url: 'https://pc.docketrun.in/' } },
    include: ['src/**/*.test.{ts,tsx}'],
    globalSetup: ['src/core/testing/registry.mjs'],
    setupFiles: ['src/core/testing/setup.ts'],
    css: { include: [/tokens\.css/], modules: { classNameStrategy: 'non-scoped' } },
  },
});
