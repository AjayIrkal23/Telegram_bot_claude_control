/** Above and below the base line, in pixels: of a line as the browser rounds it, and of the letter that draws frames. */
export type Measure = (px: number) => { line: { up: number; down: number }; frame: { up: number; down: number } };

const STEP = 0.125;
const FURTHEST = 1.5;

/**
 * The size nearest to the wanted one at which a frame has no gaps. The browser rounds what a line has above and below its base line, each for itself, so at
 * many sizes the letter `│` ends before the line does. At the densities of phones (2.625, 2.75) a row also begins in the middle of a pixel, and the letters
 * jump to a whole one: there it needs a little more. Without such a size near by: the wanted one.
 */
export function snug(wanted: number, density: number, measure: Measure): number {
  const spare = (density % 1 ? 0.95 : 0.1) / density;
  for (let off = 0; off <= FURTHEST; off += STEP) {
    for (const px of off ? [wanted + off, wanted - off] : [wanted]) {
      const { line, frame } = measure(px);
      const height = line.up + line.down;
      if (!height) return wanted;
      const rest = (Math.ceil(height * density) / density - height) / 2;           // a row is whole pixels high; the rest is shared
      if (frame.up >= line.up + rest + spare && frame.down >= line.down + rest + spare) return px;
    }
  }
  return wanted;
}

/** The same numbers that xterm.js takes. The frame is measured large, where nothing is rounded. */
export function measureOf(family: string): Measure {
  const nothing = { up: 0, down: 0 };
  const context = document.createElement('canvas').getContext('2d');
  if (!context) return () => ({ line: nothing, frame: nothing });
  context.font = `1000px ${family}`;
  const { actualBoundingBoxAscent: up, actualBoundingBoxDescent: down } = context.measureText('│');
  return (px) => {
    context.font = `${px}px ${family}`;
    const line = context.measureText('W');
    return { line: { up: line.fontBoundingBoxAscent, down: line.fontBoundingBoxDescent }, frame: { up: (up * px) / 1000, down: (down * px) / 1000 } };
  };
}
