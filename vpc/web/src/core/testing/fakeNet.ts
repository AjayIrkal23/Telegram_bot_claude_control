import { inject, vi } from 'vitest';
import { Keyring, memoryStore, type KeyStore } from '../net/keyring.ts';
import { PcLink } from '../net/link.ts';
import { FakePc, type Client, type FakeOptions } from './fakePc.ts';
import { acts, CAPS, topics } from './fixtures.ts';

/** A network with the fake PCs in it: `WebSocket` in the page reaches them by their host. `store` is what the browser keeps over a reload. */
export type FakeNet = { pcs: Record<string, FakePc>; opened: string[]; store: KeyStore; keyring: Keyring; link: (name: string) => PcLink };

/** Somebody between the page and this PC, who changes what it says. */
export function tamper(pc: FakePc, change: (text: string) => string): void {
  const { accept } = pc;
  pc.accept = function changed(out, end, tg) { return accept.call(this, (text) => out(change(text)), end, tg); };
}

export async function fakeNet(options: Record<string, Partial<FakeOptions>> = {}, door: 'tg' | 'web' = 'tg'): Promise<FakeNet> {
  const registry = inject('registry');
  const pcs: Record<string, FakePc> = {};
  for (const pc of registry.pcs) {
    pcs[pc.name] = await new FakePc({
      pc, actions: registry.actions[pc.name], levels: registry.topics, ...options[pc.name], caps: { ...CAPS[pc.name], ...options[pc.name]?.caps },
      topics: { ...topics(pc.shared), ...options[pc.name]?.topics }, acts: { ...acts, ...options[pc.name]?.acts },
    }).start();
  }
  const opened: string[] = [];

  class Socket extends EventTarget {
    static OPEN = 1;
    readyState = 0;
    onmessage: ((event: { data: string }) => void) | null = null;
    onclose: ((event: { code: number }) => void) | null = null;
    #client: Client | null = null;
    #left = false;
    #inbox: Promise<void> = Promise.resolve();

    constructor(address: string) {
      super();
      opened.push(address);
      const pc = Object.values(pcs).find((one) => one.pc.host === new URL(address).host);
      queueMicrotask(() => {
        if (!pc?.online) { this.#end(1006); return; }
        this.readyState = 1;
        this.#client = pc.accept((text) => queueMicrotask(() => { if (!this.#left) this.onmessage?.({ data: text }); }), (code) => this.#end(code), door === 'tg');
      });
    }

    #end(code: number): void {
      if (this.readyState === 3) return;
      this.readyState = 3;
      setTimeout(() => this.onclose?.({ code }), 0);        // after what was said before
    }

    send(text: string): void { this.#inbox = this.#inbox.then(() => this.#client?.receive(text)); }
    close(): void { this.#left = true; this.readyState = 3; this.#client?.ended(); }
  }
  vi.stubGlobal('WebSocket', Socket);

  const store = memoryStore();
  const keyring = new Keyring(store);
  return {
    pcs, opened, store, keyring,
    link: (name) => new PcLink(pcs[name].pc, keyring, { platform: door === 'tg' ? 'android' : 'browser', initData: door === 'tg' ? 'signed-by-telegram' : '' }),
  };
}

/** Makes this page known to a PC, as an earlier pairing would have. */
export async function paired(net: FakeNet, name: string, unlocked = true): Promise<PcLink> {
  const key = await net.keyring.deviceKey();
  const pc = net.pcs[name];
  const device = await pc.know(key.pub);
  if (unlocked) device.until = Date.now() / 1000 + 600;
  const [id] = [...pc.devices.keys()].slice(-1);
  await net.keyring.keep(pc.pc.host, { key, device: id, rootPub: pc.root.pub, own: true });
  return net.link(name);
}
