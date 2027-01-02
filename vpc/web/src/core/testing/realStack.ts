/**
 * The page's side of testing/realPc.py: the real front, doors, vpc-agent and vpc-root of two PCs on this machine, in their
 * test mode. Only the browser's socket is replaced: that program carries it. Not able without Go or vpc/.venv.
 */
import { execFileSync, spawn } from 'node:child_process';
import { vi } from 'vitest';
import { setActive } from '../state/visible.ts';

const PYTHON = '../.venv/bin/python';

export const able = (): boolean => {
  try {
    execFileSync('go', ['version'], { encoding: 'utf8' });
    execFileSync(PYTHON, ['-c', 'import aiohttp, cryptography'], { encoding: 'utf8' });
    return true;
  } catch {
    return false;
  }
};

export type RealStack = {
  pin: string;
  init_data: string;
  /** What `vpc` does at that PC, as root would. */
  admin: (cmd: string, args?: object, pc?: string) => Promise<any>;
  /** What the programs of both PCs have written, for a test that fails. */
  logs: () => Promise<string>;
  stop: () => Promise<void>;
};

export async function realStack(): Promise<RealStack> {
  const answers: ((line: any) => void)[] = [];
  const sockets = new Map<number, Socket>();
  let buffered = '';
  let trouble = '';
  let count = 0;
  const helper = spawn(PYTHON, ['-B', 'src/core/testing/realPc.py']);
  const order = (message: object) => helper.stdin.write(`${JSON.stringify(message)}\n`);
  const answer = () => new Promise<any>((done) => { answers.push(done); });

  class Socket {
    static OPEN = 1;
    readyState = 0;
    onmessage: ((event: { data: string }) => void) | null = null;
    onclose: ((event: { code: number }) => void) | null = null;
    #number = (count += 1);
    constructor(address: string) {
      sockets.set(this.#number, this);
      order({ sock: this.#number, open: new URL(address).host });
    }
    send(text: string): void { order({ sock: this.#number, send: text }); }
    close(): void {
      this.readyState = 3;
      sockets.delete(this.#number);
      order({ sock: this.#number, close: true });
    }
  }

  const heard = (line: any) => {
    if (line.sock === undefined) { answers.shift()?.(line); return; }
    const socket = sockets.get(line.sock);
    if (!socket) return;
    if (line.opened) socket.readyState = 1;
    else if (line.data !== undefined) socket.onmessage?.({ data: line.data });
    else { socket.readyState = 3; sockets.delete(line.sock); socket.onclose?.({ code: line.closed }); }
  };

  helper.stdout.setEncoding('utf8');
  helper.stderr.setEncoding('utf8');
  helper.stderr.on('data', (text) => { trouble += text; });
  helper.stdout.on('data', (text) => {
    const lines = (buffered + text).split('\n');
    buffered = lines.pop()!;
    lines.forEach((line) => heard(JSON.parse(line)));
  });
  const exited = new Promise<void>((done) => { helper.on('exit', () => done()); });
  const real = await Promise.race([answer(), exited.then(() => { throw new Error(`the PCs did not come up\n${trouble}`); })]);
  vi.stubGlobal('WebSocket', Socket);

  const ask = async (message: object) => {
    const said = answer();
    order(message);
    const { data, error } = await said;
    if (error) throw new Error(error);
    return data;
  };
  return {
    pin: real.pin,
    init_data: real.init_data,
    admin: (cmd, args = {}, pc) => ask({ admin: cmd, args, pc }),
    logs: async () => `${await ask({ admin: 'logs' })}\n${trouble}`,
    stop: async () => {
      // The pages of the test go out of sight first: a link that loses its PC now waits, and does not try again when the test's
      // document is gone (`document is not defined` in net/link.ts, which made a whole run of these tests fail now and then).
      setActive(false);
      vi.unstubAllGlobals();
      helper.stdin.end();
      await exited;
    },
  };
}
