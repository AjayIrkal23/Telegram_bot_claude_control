import { openEngine, type OpenEngine } from './engine.ts';
import { SAMPLES } from './samples.ts';

const IN_TIME_MS = 2500;             // a phone's video chip may need a moment to wake up

const bytes = (text: string): Uint8Array<ArrayBuffer> => Uint8Array.from(atob(text), (letter) => letter.charCodeAt(0));

/** Which codec a whole picture is in, read from the picture itself: over the direct path it may come before the message that names it. */
export function codecOf(data: Uint8Array): string | null {
  if (data[0] === 0xff && data[1] === 0xd8) return 'jpeg';
  if (data[0] === 0 && data[1] === 0 && (data[2] === 1 || (data[2] === 0 && data[3] === 1))) return h264(data);
  return data.length > 0 && !(data[0] & 1) ? 'vp8' : null;
}

/** `avc1.` and three bytes of the sequence header (NAL type 7). */
function h264(data: Uint8Array): string | null {
  for (let at = 0; at + 6 < data.length; at += 1) {
    if (data[at] || data[at + 1] || data[at + 2] !== 1) continue;
    const type = data[at + 3] & 0x1f;
    if (type === 7) return `avc1.${[...data.subarray(at + 4, at + 7)].map((byte) => byte.toString(16).padStart(2, '0')).join('').toUpperCase()}`;
    if (type === 1 || type === 5) return null;
    at += 2;
  }
  return null;
}

/** Decodes the built-in picture. `isConfigSupported` is not asked: it says yes where nothing comes out, and no where it works. */
export const decodes = (codec: string, data: string, open: OpenEngine = openEngine): Promise<boolean> => new Promise((done) => {
  const timer = window.setTimeout(() => end(false), IN_TIME_MS);
  const end = (works: boolean) => { clearTimeout(timer); engine?.close(); done(works); };
  let engine: ReturnType<OpenEngine> | undefined;
  try {
    engine = open(codec, (_, picture) => { picture.close(); end(true); }, () => end(false));
    engine.put(bytes(data), true, 0);
    engine.finish();
  } catch {                                   // no such decoder in this browser
    end(false);
  }
});

let found: Promise<string[]> | null = null;

/** The codecs that this browser really shows, best first. Tried once; not one is no answer to keep, because a chip can be busy. */
export function workingCodecs(): Promise<string[]> {
  found ??= Promise.all(SAMPLES.map(({ codec, data }) => decodes(codec, data)))
    .then((works) => {
      const codecs = SAMPLES.filter((_, i) => works[i]).map(({ codec }) => codec);
      if (!codecs.length) found = null;
      return codecs;
    });
  return found;
}
