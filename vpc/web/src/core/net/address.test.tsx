import { afterEach, expect, test, vi } from 'vitest';
import { holds } from '../state/hold.ts';
import { renderArea } from '../testing.tsx';
import { ticketSocket, url } from './address.ts';

class Socket extends EventTarget {
  sent: string[] = [];
  address: string;
  constructor(address: string) { super(); this.address = address; }
  send(text: string): void { this.sent.push(text); }
}
const leaving = () => window.dispatchEvent(new Event('beforeunload', { cancelable: true }));

afterEach(() => { vi.unstubAllGlobals(); });

test('a ticket goes to its own PC, in the first message and not in the address, and the page is held until the socket closes', () => {
  vi.stubGlobal('WebSocket', Socket);
  renderArea(<p />);
  expect(leaving()).toBe(true);
  const socket = ticketSocket('girni', '/ws/term', 'secret-ticket') as unknown as Socket;
  expect(socket.address).toBe('wss://pc-girni.docketrun.in/ws/term');
  expect(socket.sent).toEqual([]);
  socket.dispatchEvent(new Event('open'));
  expect(socket.sent).toEqual(['{"ticket":"secret-ticket"}']);
  expect(holds.get()).toBe(1);
  expect(leaving()).toBe(false);          // the browser asks before it closes the page
  socket.dispatchEvent(new Event('close'));
  expect(holds.get()).toBe(0);
  expect(leaving()).toBe(true);
});

test('an address is only made for a PC of config.json', () => {
  renderArea(<p />);
  expect(url('mercy', '/dl/abc')).toBe('https://pc.docketrun.in/dl/abc');
  expect(() => url('somebody', '/dl/abc')).toThrow('no PC is called somebody');
});
