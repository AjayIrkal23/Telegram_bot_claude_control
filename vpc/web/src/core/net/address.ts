import { getConfig } from '../state/app.ts';
import { holdPage } from '../state/hold.ts';
import type { PcName } from '../types/pc.ts';

function host(pc: PcName): string {
  const found = getConfig().pcs.find(({ name }) => name === pc);
  if (!found) throw new Error(`no PC is called ${pc}`);
  return found.host;
}

/** An address on that PC, for `/dl/<token>` and `/up/<token>`. */
export const url = (pc: PcName, path: string): string => `https://${host(pc)}${path}`;

/** Opens the socket of a terminal, the screen or a talk and hands over the ticket, which is good once and for 30 s. Holds the page until it closes. */
export function ticketSocket(pc: PcName, path: '/ws/term' | '/ws/screen' | '/ws/talk', ticket: string): WebSocket {
  const socket = new WebSocket(`wss://${host(pc)}${path}`);
  socket.binaryType = 'arraybuffer';
  socket.addEventListener('close', holdPage(), { once: true });
  socket.addEventListener('open', () => socket.send(JSON.stringify({ ticket })), { once: true });
  return socket;
}
