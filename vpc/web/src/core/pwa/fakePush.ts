import { vi } from 'vitest';
import { b64u, unb64u, utf8 } from '../lib/bytes.ts';
import { sha256 } from '../lib/crypto.ts';
import type { PushChoice } from './push.ts';

type Sub = { endpoint: string; key: string };
type Answer = { postMessage: (message: unknown) => void };

/** A browser with service workers and notifications, as far as the page uses them. No request leaves it. */
export class FakeBrowser {
  permission: NotificationPermission = 'default';
  /** What he answers when the browser asks. */
  answer: NotificationPermission = 'granted';
  asked = 0;
  /** Subscribing throws this. */
  refuses: Error | null = null;
  subs = new Map<string, Sub | null>();                    // scope -> its subscription; the key says that it is registered
  messages: object[] = [];
  updates = 0;
  #listeners: ((event: { data: unknown; ports: Answer[] }) => void)[] = [];
  #count = 0;

  install(): this {
    const browser = this;
    vi.stubGlobal('Notification', {
      get permission() { return browser.permission; },
      requestPermission: async () => { browser.asked += 1; if (browser.permission === 'default') browser.permission = browser.answer; return browser.permission; },
    });
    vi.stubGlobal('PushManager', class {});
    Object.defineProperty(navigator, 'serviceWorker', { configurable: true, value: {
      register: async (_file: string, { scope }: { scope: string }) => { if (!browser.subs.has(scope)) browser.subs.set(scope, null); return browser.#registration(scope); },
      // As a browser does: for an address below no registration of its own it names the one around it.
      getRegistration: async (scope: string) => (browser.subs.has(scope) ? browser.#registration(scope) : browser.subs.has('/') ? browser.#registration('/') : undefined),
      getRegistrations: async () => [...browser.subs.keys()].map((scope) => browser.#registration(scope)),
      addEventListener: (_: string, listener: (event: { data: unknown; ports: Answer[] }) => void) => { browser.#listeners.push(listener); },
    } });
    return this;
  }

  remove(): void {
    Reflect.deleteProperty(navigator, 'serviceWorker');
    vi.unstubAllGlobals();
  }

  /** A message of the worker to the page, which answers through `ports`. */
  say(data: unknown, ports: Answer[] = []): void { this.#listeners.forEach((listener) => listener({ data, ports })); }

  #registration(scope: string) {
    const browser = this;
    const view = ({ endpoint, key }: Sub) => ({
      endpoint, options: { applicationServerKey: unb64u(key).buffer }, getKey: (name: string) => (name === 'auth' ? new Uint8Array(16) : new Uint8Array(65).fill(4)).buffer,
      unsubscribe: async () => { browser.subs.set(scope, null); return true; },
    });
    return {
      scope: `https://pc.docketrun.in${scope}`, active: { state: 'activated', postMessage: (message: object) => browser.messages.push(message) },
      update: async () => { browser.updates += 1; },
      unregister: async () => browser.subs.delete(scope),
      pushManager: {
        getSubscription: async () => { const sub = browser.subs.get(scope); return sub ? view(sub) : null; },
        subscribe: async (options: { userVisibleOnly: boolean; applicationServerKey: Uint8Array }) => {
          if (browser.refuses) throw browser.refuses;
          if (browser.permission !== 'granted' || !options.userVisibleOnly) throw new DOMException('no', 'NotAllowedError');
          if (browser.subs.get(scope)) throw new DOMException('another key', 'InvalidStateError');
          const sub = { endpoint: `https://fcm.googleapis.com/fcm/send/${scope.replaceAll('/', '_')}${browser.#count += 1}`, key: b64u(options.applicationServerKey) };
          browser.subs.set(scope, sub);
          return view(sub);
        },
      },
    };
  }
}

const hash = async (endpoint: string) => Array.from((await sha256(utf8(endpoint))).slice(0, 8), (byte) => byte.toString(16).padStart(2, '0')).join('');

/** The verbs `push.*` of one PC (contracts 19.3), without its checks. */
export class FakePushPc {
  key: string;
  kinds: string[] | null = null;
  quiet = '';
  endpoint: string | null = null;
  fails: Error | null = null;
  tests = 0;

  constructor(seed: number) { this.key = b64u(new Uint8Array(65).fill(seed)); }

  act = async (id: string, args: { kinds?: string[]; quiet?: string }, secret?: { endpoint?: string }): Promise<PushChoice | boolean> => {
    if (this.fails) throw this.fails;
    if (id === 'push.test') { this.tests += 1; return true; }
    if (id === 'push.off') { this.kinds = null; this.quiet = ''; this.endpoint = null; return true; }
    if (id === 'push.set') { this.kinds = args.kinds!; this.quiet = args.quiet ?? this.quiet; this.endpoint = secret?.endpoint ?? this.endpoint; }
    const all = ['access', 'change', 'job', 'disk', 'away', 'forward'].map((kind) => ({ kind, on: kind !== 'forward' }));
    return { key: this.key, sub: this.endpoint && await hash(this.endpoint), kinds: this.kinds, quiet: this.quiet, all };
  };
}
