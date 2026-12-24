import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv, type Plugin } from 'vite';

/** `VPC_AREAS=files,terminal`: a page with these areas only, so that whoever builds one is not stopped by another (scripts/look.mjs). */
function onlyAreas(names: string | undefined): Plugin {
  return {
    name: 'only-areas',
    enforce: 'pre',
    transform(code, id) {
      if (names === undefined || !id.endsWith('/core/loadAreas.ts')) return null;
      const list = names.split(',').filter(Boolean).map((name) => `'../areas/${name}/index.tsx'`);
      return code.replace('\'../areas/*/index.tsx\'', `[${list.join(', ')}]`);
    },
  };
}

// Two pages from one source: `/` for a browser, `/tg/` for Telegram. The door serves them with `font-src 'self'`,
// so nothing may be inlined as a data: address.
export default defineConfig(({ mode }) => ({
  plugins: [onlyAreas(loadEnv(mode, '.', 'VPC_').VPC_AREAS), react()],
  build: {
    target: 'es2022',
    assetsInlineLimit: 0,
    modulePreload: { polyfill: false },
    chunkSizeWarningLimit: 1200,
    rolldownOptions: { input: { main: 'index.html', tg: 'tg/index.html' } },
  },
}));
