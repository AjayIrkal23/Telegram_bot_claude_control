// The last step of the build: `<file>.br` and `<file>.gz` beside every text file over 1 KB, which the door sends to a browser that
// takes them (contracts 4). Whatever makes or changes a file of `dist` has to run before this.   node scripts/compress.mjs [folder]
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { brotliCompressSync, constants, gzipSync } from 'node:zlib';

// Not the manifest: the installer puts that of its own PC there, and the door never sends a packed one.
const TEXT = /\.(js|css|html|svg)$/;
const LEAST = 1024;
const dist = resolve(process.argv[2] ?? join(dirname(fileURLToPath(import.meta.url)), '../dist'));
const sum = { files: 0, plain: 0, br: 0 };
for (const entry of readdirSync(dist, { recursive: true, withFileTypes: true })) {
  if (!entry.isFile() || !TEXT.test(entry.name)) continue;
  const path = join(entry.parentPath, entry.name);
  const text = readFileSync(path);
  if (text.length <= LEAST) continue;
  const br = brotliCompressSync(text, { params: { [constants.BROTLI_PARAM_QUALITY]: 11, [constants.BROTLI_PARAM_SIZE_HINT]: text.length } });
  writeFileSync(`${path}.br`, br);
  writeFileSync(`${path}.gz`, gzipSync(text, { level: 9 }));
  sum.files += 1;
  sum.plain += text.length;
  sum.br += br.length;
}
console.log(`compressed ${sum.files} files: ${Math.round(sum.plain / 1024)} KB, as brotli ${Math.round(sum.br / 1024)} KB`);
