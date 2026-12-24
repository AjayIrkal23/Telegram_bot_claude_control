import { bindButton, bindField, bindSurface } from '../input/bind.ts';
import { Hands } from '../input/hands.ts';
import { MiniMap } from '../picture/minimap.ts';
import { Surface } from '../picture/surface.ts';
import type { FingerMode } from '../types/view.ts';
import type { ToPc } from '../types/wire.ts';
import { place } from './fakes.ts';

/**
 * Everything between the events of the page and the messages for the PC, without a line: a box of 400 x 300 at (10, 20), in which a monitor of
 * 1920 x 1080 is drawn 400 x 225, with 37.5 px above and below, and a mouse area under it.
 */
export function table(mode: FingerMode = 'trackpad', { full = () => false, cmdIsCtrl = false }: { full?: () => boolean; cmdIsCtrl?: boolean } = {}) {
  const [box, canvas, mark, area] = ['div', 'canvas', 'span', 'div'].map((tag) => document.createElement(tag));
  const field = document.createElement('textarea');
  box.append(canvas, mark);
  document.body.replaceChildren(box, area, field);
  place(box, 10, 20, 400, 300);
  place(area, 10, 330, 400, 300);
  const state = { mode, low: true };                                        // `low`: the style puts the small map at the lower edge
  const sent: ToPc[] = [];
  const pasted: string[] = [];
  const zooms: number[] = [];
  const surface: Surface = new Surface({ box, canvas, mark }, { w: 1920, h: 1080 }, () => zooms.push(surface.view.zoom));
  const [map, small, part] = [document.createElement('div'), document.createElement('canvas'), document.createElement('span')];
  document.body.append(map);
  const miniMap = new MiniMap({ map, small, part }, surface, canvas as HTMLCanvasElement);
  /** Gives the picture another room, as the edge does, and the map its place in the corner. */
  const room = (w: number, h: number) => {
    place(box, 10, 20, w, h);
    surface.measure();
  };
  Object.defineProperty(map, 'offsetTop', { get: () => (state.low ? surface.frame.box.h - 28 - 67.5 : 12) });
  map.getBoundingClientRect = () => {
    const [left, top] = [map.dataset.side === 'left' ? 22 : 10 + surface.frame.box.w - 12 - 120, 20 + map.offsetTop];
    return { left, top, width: 120, height: 67.5, right: left + 120, bottom: top + 67.5, x: left, y: top, toJSON: () => '' };
  };
  const hands = new Hands({
    surface, field, full, mode: () => state.mode, cmdIsCtrl: () => cmdIsCtrl, paste: (text) => pasted.push(text), changed: () => {},
    sink: { send: (message) => sent.push(message), position: (x, y, sure) => sent.push({ t: 'mv', x, y, ...(sure ? { sure } : {}) } as ToPc) },
  });
  const [left, right] = [document.createElement('button'), document.createElement('button')];
  document.body.append(left, right);
  const offs = [
    bindSurface(box, hands, true, () => field.focus()), bindSurface(area, hands, false, () => {}), bindField(field, hands, (text) => pasted.push(text)),
    bindButton(left, hands, 0), bindButton(right, hands, 2),
  ];
  return {
    box, area, field, left, right, mark, canvas: canvas as HTMLCanvasElement, hands, surface, sent, pasted, zooms, state, map, small, part, room, miniMap,
    /** What the PC got, without the places on the way. */
    get acts(): string[] {
      return sent.filter(({ t }) => t !== 'mv' && t !== 'ping').map((message) => {
        if (message.t === 'btn') return `${message.down ? 'down' : 'up'} ${message.b}`;
        if (message.t === 'key') return `${message.code} ${message.down ? 'down' : 'up'}`;
        if (message.t === 'tap') return [...(message.mods ?? []), message.code].join('+');
        if (message.t === 'text') return `"${message.s}"`;
        return message.t;
      });
    },
    get last(): { x: number; y: number } { return sent.findLast(({ t }) => t === 'mv') as unknown as { x: number; y: number }; },
    wheel(): { dx: number; dy: number } {
      const all = sent.filter((message) => message.t === 'wheel');
      return { dx: all.reduce((sum, { dx }) => sum + dx, 0), dy: all.reduce((sum, { dy }) => sum + dy, 0) };
    },
    stop: () => { offs.forEach((off) => off()); hands.stop(); miniMap.stop(); surface.stop(); document.body.replaceChildren(); },
  };
}
