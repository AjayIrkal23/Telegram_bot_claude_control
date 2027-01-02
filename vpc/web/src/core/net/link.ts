import { isVisible, onVisible } from '../state/visible.ts';
import type { Link, LinkEvent, LinkState, TopicHandle } from '../types/link.ts';
import type { Pc } from '../types/pc.ts';
import type { Message, NumberWho, Pairing, Ready } from '../types/wire.ts';
import { Calls } from './calls.ts';
import { Changes } from './changes.ts';
import { VpcError, asVpcError, isRefusal } from './error.ts';
import { authenticate, greet, type Door, type Greeted } from './handshake.ts';
import type { Keyring } from './keyring.ts';
import { NumberDoor } from './numberDoor.ts';
import { credentials, Passes, type PassSource } from './pass.ts';
import { atItsEnd, lastSeen, remember, started, withJob, withoutPrefs, withReady } from './state.ts';
import { errorOf, pulse, Talk } from './talk.ts';
import { Topics } from './topics.ts';
import { offered, pairDevice, signIn, type Way } from './ways.ts';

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
  #waiting: ((talk: Talk) => void)[] = [];      // for the next session: taps whose answer was lost
  #attempt = 0;          // counts the tries of `connect`: an older one that comes back late is dropped
  #failures = 0;
  #timer = 0;
  #welcome = false;      // let in by its number, and no session has begun since
  #calls: Calls;
  #passes: Passes;
  #way: Way;

  request: Link['request'];
  root: Link['root'];
  unlock: Link['unlock'];
  setPin: Link['setPin'];
  passkeyOptions: Link['passkeyOptions'];
  loginPass: Link['loginPass'];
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
      connected: (greeted, pairing) => { this.#welcome = true; return this.#enter(greeted, pairing); },
    });
    this.#passes = new Passes((pass) => this.#talk!.ask({ t: 'pass', pass }), (lookUntil) => this.#set({ lookUntil }));
    this.#way = {
      pc, keyring, door, enter: (greeted, pairing) => this.#enter(greeted, pairing),
      begin: () => { this.#attempt += 1; clearTimeout(this.#timer); },
    };
    const calls = this.#calls = new Calls({
      pc, talk: () => this.#talk, get: this.get, set: (patch) => this.#set(patch), restart: () => this.#topics.restart(), emit: (event) => this.#emit(event),
      hideChanges: () => this.#changes.hide(), next: () => new Promise((resolve) => this.#waiting.push(resolve)),
      lookEnded: () => void this.#passes.renew(), reopen: () => this.reopen(),
    });
    this.request = calls.request;
    this.root = calls.root;
    this.unlock = calls.unlock;
    this.setPin = calls.setPin;
    this.passkeyOptions = calls.passkeyOptions;
    this.loginPass = calls.loginPass;
    this.active = calls.active;
    onVisible((visible) => {
      this.#topics.hide(!visible);
      if (visible) this.#again();
      this.#pulse();
    });
    window.setInterval(() => this.#pulse(), PULSE_MS);
    // Another network: what was open may be dead without having been closed.
    window.addEventListener('online', () => { this.#again(); this.#pulse(); });
  }

  /** He or the network is back: a PC that did not answer is tried at once, and so is a door for browsers that may be open again. */
  #again(): void {
    if (this.#state.state === 'offline' || this.#state.refusal?.code === 'door_closed') void this.retry();
  }

  get = (): LinkState => this.#state;
  subscribe = (listener: () => void) => { this.#listeners.add(listener); return () => this.#listeners.delete(listener); };
  on = (listener: (event: LinkEvent) => void) => { this.#events.add(listener); return () => this.#events.delete(listener); };
  topic = (topic: string, args?: object): TopicHandle => this.#topics.use(topic, args);
  readAnew = (): void => this.#topics.restart();
  takePasses = (source: PassSource): void => { this.#passes.source = source; };

  /** Connects if this device is known there. If not, nothing at all is sent: not even an address is opened. */
  async connect(): Promise<void> {
    const attempt = ++this.#attempt;
    clearTimeout(this.#timer);
    try {
      const { pairing, pass, refusal } = await credentials(this.pc, this.#keyring, this.#passes);
      if (attempt !== this.#attempt) return;
      if (!pairing) {
        this.#set({ state: 'unpaired', refusal: refusal ?? null });
        void this.#number.resume();
        return;
      }
      const greeted = await greet(this.pc);
      if (attempt !== this.#attempt) { greeted.wire.close(); return; }
      await this.#authenticate(greeted, pairing, attempt, pass);
    } catch (error) {
      if (attempt === this.#attempt) this.#failed(asVpcError(error));
    }
  }

  async #authenticate(greeted: Greeted, pairing: Pairing, attempt: number, pass?: string): Promise<void> {
    try {
      const ready = await authenticate(greeted, this.pc, pairing, this.#door, pass);
      if (attempt !== this.#attempt) throw new VpcError('cancelled', '');
      if (pass) await this.#keyring.keep(this.pc.host, pairing);
      this.#begin(greeted, pairing, ready);
    } catch (error) {
      greeted.wire.close();
      throw error;
    }
  }

  /** The first login after a pairing, on the same socket. The PC knows this device now, so whatever goes wrong here is tried again. */
  async #enter(greeted: Greeted, pairing: Pairing): Promise<void> {
    const attempt = ++this.#attempt;
    clearTimeout(this.#timer);
    await this.#authenticate(greeted, pairing, attempt).catch((error) => { if (attempt === this.#attempt) this.#failed(asVpcError(error)); });
  }

  #begin({ wire, hello }: Greeted, pairing: Pairing, ready: Ready): void {
    this.#hangUp();
    this.#failures = 0;
    const talk = this.#talk = new Talk(this.pc, pairing, wire, ready, (ms) => this.#set({ rtt: Math.round(ms) }));
    if (pairing.own) remember(this.pc.host);
    if (!ready.unlocked_until) this.#topics.restart();    // locked: what a page that he has left had read is not of this answer
    this.#set({ ...withReady(ready), loginOffered: Boolean(hello.login), guest: !pairing.own, lastSeen: Date.now(), offlineSince: null, refusal: null, ask: null, jobs: [], number: null });
    this.#changes.connected(wire.openedAt);
    wire.listen((message) => this.#receive(talk, message), () => { if (talk === this.#talk) this.#dropped(); });
    this.#topics.connected({ sub: (topic, args, id) => talk.subscribe(topic, args, id), nextId: talk.nextId,
      saidLocked: () => { if (this.#state.unlocked) this.#calls.locked('expired'); },      // as after a refused call: the page says so, not a row of it
      unsub: (id) => { if (!wire.closed) wire.send({ t: 'unsub', id }); } });
    this.#waiting.splice(0).forEach((go) => go(talk));
    this.#passes.renewAt(ready.look_until);
    if (this.#welcome) this.#emit({ type: 'connected', own: pairing.own });
    this.#welcome = false;
  }

  #pulse(): void {
    const talk = this.#talk;
    if (!talk) this.#set(atItsEnd(this.#state));
    else if (isVisible()) pulse(talk, () => { if (talk === this.#talk) this.reopen(); });
  }

  #hangUp(): void {
    const talk = this.#talk;
    this.#talk = null;
    this.#passes.stop();
    talk?.wire.close();
    talk?.end();
    this.#topics.disconnected();
  }

  /**
   * Whatever ended a session, the next login says what it was. A `locked` before the end does not: `revoked` also comes
   * when only the door for browsers was closed, and `off` when the PC was told to stop listening.
   */
  #dropped(): void {
    if (!this.#state.guest) remember(this.pc.host);
    this.#set({ lastSeen: Date.now() });
    this.#failed(new VpcError('offline', ''));
  }

  /** A refusal waits for him; everything else is tried again, slower each time. */
  #failed(error: VpcError): void {
    this.#hangUp();
    if (isRefusal(error)) {
      if (GONE.has(error.code)) void this.#keyring.forget(this.pc).catch(() => {});
      this.#changes.hide();
      this.#welcome = false;
      this.#set({ ...withoutPrefs(this.#state), state: 'unpaired', refusal: { code: error.code, msg: error.msg }, unlocked: false, unlockedUntil: null, lookUntil: null, jobs: [], ask: null });
      return;
    }
    this.#set({ ...atItsEnd(this.#state), state: 'offline', offlineSince: this.#state.offlineSince ?? Date.now(), rtt: null, outdated: error.extra.outdated });
    clearTimeout(this.#timer);
    const wait = RETRY_MS[Math.min(this.#failures++, RETRY_MS.length - 1)];
    this.#timer = window.setTimeout(() => { if (isVisible()) void this.connect(); }, wait);
  }

  retry = (): Promise<void> => { this.#failures = 0; return this.connect(); };
  reopen = (): void => {
    this.#hangUp();
    this.#set({ state: 'connecting', offlineSince: this.#state.offlineSince ?? Date.now() });
    void this.retry();
  };

  /** Whether a PC that does not know this device answers at all. Only its greeting is read. */
  probe = async (): Promise<boolean> => greet(this.pc).then(({ wire }) => { wire.close(); return true; }, () => false);

  pair =(code: string, label: string): Promise<void> => pairDevice(this.#way, code, label);
  signIn = (user: string, password: string, own: boolean, code?: string): Promise<void> => signIn(this.#way, user, password, own, code);
  offer = async (): Promise<void> => { this.#set({ loginOffered: await offered(this.pc) }); };

  askByNumber = (who: NumberWho) => this.#number.ask(who);
  cancelNumber = (): void => this.#number.cancel();

  answered = (askId: string): void => { if (this.#state.ask?.id === askId) this.#set({ ask: null }); };

  #receive(talk: Talk, message: Message): void {
    if (talk !== this.#talk) return;
    switch (message.t) {
      case 'res': if (!talk.answer(message) && !message.ok) this.#topics.failed(message.id!, errorOf(message)); break;
      case 'ev': this.#topics.event(message.id!, message.data); break;
      case 'change': this.#changes.receive(message.change); break;
      case 'job':
        this.#set({ jobs: withJob(this.#state.jobs, message.job) });
        this.#emit({ type: 'job', job: message.job });
        break;
      case 'prefs': this.#calls.prefs(message.prefs); break;
      case 'ask': if (message.ask.kind === 'done') this.answered(message.ask.id); else this.#set({ ask: message.ask }); break;
      case 'locked': this.#calls.locked(message.reason); break;
      case 'toast': this.#emit({ type: 'toast', kind: message.kind, text: message.text }); break;
      case 'refused': this.#failed(new VpcError(message.code, message.msg ?? '', { refused: true })); break;
    }
  }

  #set(patch: Partial<LinkState>): void {
    if (!Object.keys(patch).length) return;
    this.#state = { ...this.#state, ...patch };
    this.#listeners.forEach((listener) => listener());
  }

  #emit(event: LinkEvent): void {
    this.#events.forEach((listener) => listener(event));
  }
}
