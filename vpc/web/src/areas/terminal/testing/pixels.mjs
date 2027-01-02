import { inflateSync } from 'node:zlib';

/** The pixels of a picture as Chrome writes it: 8 bits, no interlacing. `lit` says of one whether something is drawn there, on the dark ground of a terminal. */
export function pixels(png) {
  let [at, width, height, channels] = [8, 0, 0, 0];
  const parts = [];
  while (at < png.length) {
    const [length, kind] = [png.readUInt32BE(at), png.toString('latin1', at + 4, at + 8)];
    if (kind === 'IHDR') [width, height, channels] = [png.readUInt32BE(at + 8), png.readUInt32BE(at + 12), png[at + 17] === 6 ? 4 : 3];
    if (kind === 'IDAT') parts.push(png.subarray(at + 8, at + 8 + length));
    at += length + 12;
  }
  const raw = inflateSync(Buffer.concat(parts));
  const line = width * channels;
  const out = Buffer.alloc(line * height);
  for (let y = 0; y < height; y += 1) {
    const filter = raw[y * (line + 1)];
    for (let x = 0; x < line; x += 1) {
      const [a, b, c] = [x >= channels ? out[y * line + x - channels] : 0, y ? out[(y - 1) * line + x] : 0, x >= channels && y ? out[(y - 1) * line + x - channels] : 0];
      const p = [Math.abs(b - c), Math.abs(a - c), Math.abs(a + b - 2 * c)];
      const guess = [0, a, b, (a + b) >> 1, p[0] <= p[1] && p[0] <= p[2] ? a : p[1] <= p[2] ? b : c][filter];
      out[y * line + x] = (raw[y * (line + 1) + 1 + x] + guess) & 255;
    }
  }
  return { width, height, lit: (x, y) => { const i = y * line + x * channels; return out[i] + out[i + 1] + out[i + 2] > 120; } };
}

/** How many points are lit, looking at every fourth. */
export function points(png) {
  const { width, height, lit } = pixels(png);
  let count = 0;
  for (let y = 0; y < height; y += 4) for (let x = 0; x < width; x += 4) if (lit(x, y)) count += 1;
  return count;
}
