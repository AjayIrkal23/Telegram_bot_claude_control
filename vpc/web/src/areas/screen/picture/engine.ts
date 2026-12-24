/** A decoded picture; `close` gives its memory back, and without it the browser stops decoding after a few. */
export type Picture = { image: CanvasImageSource; w: number; h: number; close(): void };

/** What decodes one codec. The only file that knows WebCodecs. */
export type Engine = {
  put(data: Uint8Array<ArrayBuffer>, key: boolean, seq: number): void;
  /** No more comes: give out what is held back. */
  finish(): void;
  close(): void;
};
export type OpenEngine = (codec: string, out: (seq: number, picture: Picture) => void, failed: () => void) => Engine;

/** `failed` comes once, also when the browser takes the decoder away because it was not used for a while. */
export const openEngine: OpenEngine = (codec, out, failed) => (codec === 'jpeg' ? stills(out, failed) : video(codec, out, failed));

function video(codec: string, out: (seq: number, picture: Picture) => void, failed: () => void): Engine {
  let over = false;
  const fail = () => { if (!over) { over = true; failed(); } };
  const decoder = new VideoDecoder({
    output: (frame) => {
      if (over) frame.close();
      else out(frame.timestamp, { image: frame, w: frame.displayWidth, h: frame.displayHeight, close: () => frame.close() });
    },
    error: fail,
  });
  // Without a `description` the data is Annex B, as the PC sends it.
  decoder.configure({ codec, optimizeForLatency: true });
  return {
    put: (data, key, seq) => decoder.decode(new EncodedVideoChunk({ type: key ? 'key' : 'delta', timestamp: seq, data })),
    finish: () => { decoder.flush().catch(fail); },
    close: () => { over = true; if (decoder.state !== 'closed') decoder.close(); },
  };
}

function stills(out: (seq: number, picture: Picture) => void, failed: () => void): Engine {
  let over = false;
  return {
    put: (data, _key, seq) => {
      createImageBitmap(new Blob([data], { type: 'image/jpeg' })).then((bitmap) => {
        if (over) bitmap.close();
        else out(seq, { image: bitmap, w: bitmap.width, h: bitmap.height, close: () => bitmap.close() });
      }, () => { if (!over) { over = true; failed(); } });
    },
    finish: () => {},
    close: () => { over = true; },
  };
}

/** Draws on the canvas, past the page where the browser can do that. */
export function painter(canvas: HTMLCanvasElement): (picture: Picture) => void {
  const context = canvas.getContext('2d', { alpha: false, desynchronized: true });
  return ({ image, w, h }) => {
    if (!context) return;
    if (canvas.width !== w || canvas.height !== h) [canvas.width, canvas.height] = [w, h];
    context.drawImage(image, 0, 0, w, h);
  };
}
