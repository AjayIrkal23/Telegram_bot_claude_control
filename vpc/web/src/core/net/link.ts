import { isVisible, onVisible } from '../state/visible.ts';
import type { Link, LinkEvent, LinkState, TopicHandle } from '../types/link.ts';
import type { Pc } from '../types/pc.ts';
import type { Message, Pairing, Ready } from '../types/wire.ts';
import { Calls } from './calls.ts';
import { Changes } from './changes.ts';
import { VpcError, asVpcError } from './error.ts';
import { authenticate, greet, pairByCode, type Door, type Greeted } from './handshake.ts';
import type { Keyring } from './keyring.ts';
import { NumberDoor } from './numberDoor.ts';
import { lastSeen, remember, started, withoutPrefs, withPrefs, withReady } from './state.ts';
import { errorOf, pulse, Talk } from './talk.ts';
import { Topics } from './topics.ts';

const RETRY_MS = [1000, 2000, 4000, 8000, 10_000];
const PULSE_MS = 20_000;
/** The PC took this device off its list. */
const GONE = new Set(['unknown_device', 'revoked']);

/** The connection to one PC. It keeps itself up: whoever uses it only reads the state. */
export class PcLink implements Link {
  readonly pc: Pc;
  #keyring: Keyring;
  #door: Door;
  #state: LinkState;
  #listeners = new Set<() => void>();
  #events = new Set<(event: LinkEvent) => void>();
  #topics = new Topics();
  #changes: Changes;
  #number: NumberDoor;
  #talk: Talk | null = null;
  #attempt = 0;          // counts the tries of `connect`: an older one that comes back late is dropped
  #failures = 0;
  #timer = 0;
  #calls: Calls;

  request: Link['request'];
  root: Link['root'];
  unlock: Link['unlock'];
  setPin: Link['setPin'];
  passkeyOptions: Link['passkeyOptions'];
  passkeyRegister: Link['passkeyRegister'];
  active: Link['active'];

  constructor(pc: Pc, keyring: Keyring, door: Door) {
    this.pc = pc;
    this.#keyring = keyring;
    this.#door = door;
    this.#state = { ...started, lastSeen: lastSeen(pc.host) };
    this.#changes = new Changes({
      changed: (changes) => this.#set({ changes }),
      over: (change) => this.#emit({ type: 'change', change }),
      reopen: () => this.reopen(),
    });
    this.#number = new NumberDoor(pc, keyring, {
      show: (number) => this.#set({ number }),
      connected: async (greeted, pairing) => {
        await this.#authenticate(greeted, pairing, ++this.#attempt);
        this.#emit({ type: 'connected', own: pairing.own });
      },
    });
    const calls = this.#calls = new Calls({
      pc, talk: () => this.#talk, get: this.get, set: (patch) => this.#set(patch), restart: () => this.#topics.restart(), emit: (event) => this.#emit(event),
    });
    this.request = calls.request;
    this.root = calls.root;
    this.unlock = calls.unlock;
    this.setPin = calls.setPin;
    this.passkeyOptions = calls.passkeyOptions;
    this.passkeyRegister = calls.passkeyRegister;
    this.active = calls.active;
    onVisible((visible) => {
      this.#topics.hide(!visible);
      if (visible && this.#state.state === 'offline') this.retry();
      this.#pulse();
    });
    window.setInterval(() => this.#pulse(), PULSE_MS);
    window.addEventListener('online', () => { if (this.#state.state === 'offline') this.retry(); });
  }

  get = (): LinkState => this.#state;
  subscribe = (listener: () => void) => { this.#listeners.add(listener); return () => this.#listeners.delete(listener); };
  on = (listener: (event: LinkEvent) => void) => { this.#events.add(listener); return () => this.#events.delete(listener); };
  topic = (topic: string, args?: object): TopicHandle => this.#topics.use(topic, args);

  // --- the connection

  /** Connects if this device is known there. If not, nothing at all is sent: not even an address is opened. */
  async connect(): Promise<void> {
    const attempt = ++this.#attempt;
    clearTimeout(this.#timer);
    let pairing: Pairing | null = null;
    try {
      pairing = await this.#keyring.pairing(this.pc.host);
      if (attempt !== this.#attempt) return;
      if (!pairing) {
        this.#set({ state: 'unpaired', refusal: null });
        void this.#number.resume();
        return;
      }
      const greeted = await greet(this.pc);
      if (attempt !== this.#attempt) { greeted.wire.close(); return; }
      await this.#authenticate(greeted, pairing, attempt);
    } catch (error) {
      if (attempt === this.#attempt) this.#failed(asVpcError(error));
    }
  }

  async #authenticate(greeted: Greeted, pairing: Pairing, attempt: number): Promise<void> {
    try {
      const ready = await authenticate(greeted, this.pc, pairing, this.#door);
      if (attempt !== this.#attempt) throw new VpcError('cancelled', '');
      this.#begin(greeted, pairing, ready);
    } catch (error) {
      greeted.wire.close();
      throw error;
    }
  }

  #begin({ wire }: Greeted, pairing: Pairing, ready: Ready): void {
    this.#hangUp();
    this.#failures = 0;
    const talk = this.#talk = new Talk(this.pc, pairing, wire, ready.sid, (ms) => this.#set({ rtt: Math.round(ms) }));
    remember(this.pc.host);
    this.#set({ ...withReady(ready), guest: !pairing.own, lastSeen: Date.now(), offlineSince: null, refusal: null, ask: null, jobs: [], number: null });
    this.#changes.connected(wire.openedAt);
    wire.listen((message) => this.#receive(talk, message), (code) => { if (talk === this.#talk) this.#dropped(code); });
    this.#topics.connected({ sub: (topic, args, id) => talk.subscribe(topic, args, id), nextId: talk.nextId,
      unsub: (id) => { if (!wire.closed) wire.send({ t: 'unsub', id }); } });
  }

  #pulse(): void {
    const talk = this.#talk;
    if (talk && isVisible()) pulse(talk, () => { if (talk === this.#talk) this.reopen(); });
  }

  #hangUp(): void {
    const talk = this.#talk;
    this.#talk = null;
    talk?.wire.close();
    talk?.end();
    this.#topics.disconnected();
  }

  #dropped(code: number): void {
    remember(this.pc.host);
    this.#set({ lastSeen: Date.now() });
    this.#failed(new VpcError(code === 4003 ? 'locked_out' : 'offline', '', { refused: code === 4001 || code === 4003 }));
  }

  /** A refusal waits for him; everything else is tried again, slower each time. */
  #failed(error: VpcError): void {
    this.#hangUp();
    if (error.extra.refused) {
      if (GONE.has(error.code)) void this.#keyring.forget(this.pc).catch(() => {});
      this.#set({ ...withoutPrefs(this.#state), state: 'unpaired', refusal: { code: error.code, msg: error.msg }, unlocked: false });
      return;
    }
    this.#set({ state: 'offline', offlineSince: this.#state.offlineSince ?? Date.now(), rtt: null, outdated: error.extra.outdated });
    clearTimeout(this.#timer);
    const wait = RETRY_MS[Math.min(this.#failures++, RETRY_MS.length - 1)];
    this.#timer = window.setTimeout(() => { if (isVisible()) void this.connect(); }, wait);
  }

  retry = (): void => { this.#failures = 0; void this.connect(); };
  reopen = (): void => {
    this.#hangUp();
    this.#set({ state: 'connecting', offlineSince: this.#state.offlineSince ?? Date.now() });
    this.retry();
  };

  /** Whether a PC that does not know this device answers at all. Only its greeting is read. */
  probe = async (): Promise<boolean> => greet(this.pc).then(({ wire }) => { wire.close(); return true; }, () => false);

  // --- connecting this device

  async pair(code: string, label: string): Promise<void> {
    const attempt = ++this.#attempt;
    clearTimeout(this.#timer);
    const key = await this.#keyring.deviceKey();
    const greeted = await greet(this.pc);
    try {
      const pairing = await pairByCode(greeted, this.pc, key, code, label, this.#door);
      await this.#keyring.keep(this.pc.host, pairing);
      await this.#authenticate(greeted, pairing, attempt).catch((error) => this.#failed(asVpcError(error)));   // it is paired: try again
    } catch (error) {
      greeted.wire.close();
      throw error;
    }
  }

  askByNumber = (who: { browser: string; os: string; own: boolean }) => this.#number.ask(who);
  cancelNumber = (): void => this.#number.cancel();

  answered = (askId: string): void => { if (this.#state.ask?.id === askId) this.#set({ ask: null }); };

  #receive(talk: Talk, message: Message): void {
    if (talk !== this.#talk) return;
    switch (message.t) {
      case 'res': if (!talk.answer(message) && !message.ok) this.#topics.failed(message.id!, errorOf(message)); break;
      case 'ev': this.#topics.event(message.id!, message.data); break;
      case 'change': this.#changes.receive(message.change); break;
      case 'job': {
        const jobs = this.#state.jobs.filter(({ id }) => id !== message.job.id);
        this.#set({ jobs: message.job.state === 'running' ? [...jobs, message.job] : jobs });
        this.#emit({ type: 'job', job: message.job });
        break;
      }
      case 'prefs': this.#set(withPrefs(this.#state, message.prefs)); break;
      case 'ask': this.#set({ ask: message.ask.kind === 'done' ? null : message.ask }); break;
      case 'locked':
        if (GONE.has(message.reason)) void this.#keyring.forget(this.pc).catch(() => {});
        this.#calls.locked(message.reason);
        break;
      case 'toast': this.#emit({ type: 'toast', kind: message.kind, text: message.text }); break;
      case 'refused': this.#failed(new VpcError(message.code, message.msg ?? '', { refused: true })); break;
    }
  }

  #set(patch: Partial<LinkState>): void {
    this.#state = { ...this.#state, ...patch };
    this.#listeners.forEach((listener) => listener());
  }

  #emit(event: LinkEvent): void {
    this.#events.forEach((listener) => listener(event));
  }
}
