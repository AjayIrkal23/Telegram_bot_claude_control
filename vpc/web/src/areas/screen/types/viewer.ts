import type { Direct, DirectEvents } from '../line/direct.ts';
import type { Socket } from '../line/line.ts';
import type { OpenEngine, Picture } from '../picture/engine.ts';
import type { openPlayer } from '../sound/player.ts';
import type { FromPc, Rate } from './wire.ts';

/** What a `Viewer` needs of the page around it. */
export type ViewerNeed = {
  /** A ticket from the PC. `asked`: he tapped for it, so a locked PC opens the unlock sheet. */
  open(args: object, asked: boolean): Promise<{ ticket: string }>;
  socket(ticket: string): Socket;
  direct: ((on: DirectEvents) => Direct) | null;
  rate(): Rate;
  paint(picture: Picture): void;
  /** Where the PC's pointer is and what it looks like. */
  pointer(message: Extract<FromPc, { t: 'pointer' | 'cursor' | 'video' }>): void;
  /** Something is held down on the PC. */
  held(): boolean;
  /** Let go of everything, and tell the PC. */
  release(): void;
  /** The PC has let go by itself. */
  forget(): void;
  warn(text: string): void;
  codecs?: () => Promise<string[]>;
  engine?: OpenEngine;
  player?: typeof openPlayer;
};
