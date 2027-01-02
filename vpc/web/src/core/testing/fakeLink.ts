import { VpcError } from '../net/error.ts';
import { started, withPrefs } from '../net/state.ts';
import type { Link, LinkEvent, LinkState, TopicHandle, TopicState } from '../types/link.ts';
import type { Pc } from '../types/pc.ts';
import type { ActionMeta, Level } from '../types/registry.ts';
import type { Proof, Ready } from '../types/wire.ts';

export type FakeLinkOptions = {
  caps?: LinkState['caps']; switches?: Record<string, unknown>; topics?: Record<string, unknown>;
  act?: (id: string, args: any) => unknown; unlocked?: boolean; actions?: ActionMeta[];
  /** `registry.TOPICS`: what needs the unlock answers `locked` before it, as the PC does. */
  levels?: Record<string, Level>;
  pages?: string[];
};

/** A PC without a connection: it is there at once, answers from what the test gives, and takes every PIN. */
export class FakeLink implements Link {
  readonly pc: Pc;
  #options: FakeLinkOptions;
  #state: LinkState;
  #listeners = new Set<() => void>();
  #events = new Set<(event: LinkEvent) => void>();
  #topics = new Map<string, { state: TopicState; listeners: Set<() => void> }>();
  /** Every action that ran, in order. */
  ran: { id: string; args: any; signed: boolean; secret?: object }[] = [];

  constructor(pc: Pc, options: FakeLinkOptions) {
    this.pc = pc;
    this.#options = options;
    const unlocked = options.unlocked ?? true;
    this.#state = {
      ...started, state: 'ready', unlocked, unlockedUntil: unlocked ? Date.now() / 1000 + 900 : null, methods: ['pin'], caps: options.caps ?? {},
      switches: { danger_minutes: 0, idle_minutes: 15, ...options.switches }, actions: new Map((options.actions ?? []).map((meta) => [meta.id, meta])),
      ready: {
        sid: 'test', device: { id: 'test', label: 'Test', door: 'tg', phone: true }, build: 'test', prefs: {}, pages: options.pages,
        pc: { name: pc.name, host: pc.host, os: pc.system === 'windows' ? 'Windows 11' : 'Ubuntu', system: pc.system, shared: pc.shared, caa: true },
      } as unknown as Ready,
    };
  }

  get = (): LinkState => this.#state;
  subscribe = (listener: () => void) => { this.#listeners.add(listener); return () => { this.#listeners.delete(listener); }; };
  on = (listener: (event: LinkEvent) => void) => { this.#events.add(listener); return () => { this.#events.delete(listener); }; };
  set(patch: Partial<LinkState>): void {
    const { unlocked } = this.#state;
    this.#state = { ...this.#state, ...patch };
    this.#listeners.forEach((listener) => listener());
    if (unlocked !== this.#state.unlocked) this.#topics.forEach((_, key) => this.#again(key));
  }
  emit(event: LinkEvent): void { this.#events.forEach((listener) => listener(event)); }

  /** New data of a topic, for a test that changes it. An `Error` becomes the topic's error. */
  tell(topic: string, data: unknown): void {
    this.#options.topics = { ...this.#options.topics, [topic]: data };
    for (const key of this.#topics.keys()) if (key.split(' ')[0] === topic) this.#again(key);
  }

  #again(key: string): void {
    const entry = this.#topics.get(key)!;
    entry.state = this.#read(key.split(' ')[0], entry.state);
    entry.listeners.forEach((listener) => listener());
  }
  readAnew = (): void => { this.#topics.forEach((_, key) => this.#again(key)); };

  #read(topic: string, old?: TopicState): TopicState {
    const given = this.#options.topics?.[topic];
    const locked = this.#options.levels?.[topic] === 'U' && !this.#state.unlocked;
    const data = locked ? new VpcError('locked', `${this.pc.name} is locked.`) : typeof given === 'function' ? given() : given;
    if (data instanceof Error) return { data: old?.data ?? null, error: data as VpcError, stale: true, at: old?.at ?? null };
    return data === undefined ? { data: null, error: null, stale: true, at: null } : { data, error: null, stale: false, at: Date.now() };
  }

  topic(topic: string, args: object = {}): TopicHandle {
    const key = `${topic} ${JSON.stringify(args)}`;
    if (!this.#topics.has(key)) this.#topics.set(key, { state: this.#read(topic), listeners: new Set() });
    const entry = this.#topics.get(key)!;
    return { get: () => entry.state, subscribe: (listener) => { entry.listeners.add(listener); return () => { entry.listeners.delete(listener); }; } };
  }

  async #run(id: string, args: any, signed: boolean, proof?: Proof): Promise<any> {
    this.ran.push({ id, args, signed, ...(proof?.secret ? { secret: proof.secret } : {}) });
    const answer = await this.#options.act?.(id, args);
    if (id === 'vpc.prefs.set') this.set(withPrefs(this.#state, { ...this.#state.ready?.prefs, [args.key]: JSON.parse(args.value) }));
    return answer === undefined ? true : answer;
  }

  request = (act: string, args: object) => this.#run(act, args, false);
  root = (act: string, args: object, proof?: Proof) => this.#run(act, args, true, proof);
  async unlock() {
    const unlocked_until = Date.now() / 1000 + 900;
    this.set({ unlocked: true, unlockedUntil: unlocked_until });
    return { unlocked_until };
  }
  setPin = () => this.unlock();
  passkeyOptions = () => Promise.reject(new VpcError('not_supported', 'No passkey in tests'));
  // With the types of the link, so that a test can put one in their place that looks at what it is given.
  pair: Link['pair'] = async () => {};
  probe = async () => true;
  signIn: Link['signIn'] = async () => {};
  offer: Link['offer'] = async () => {};
  loginPass: Link['loginPass'] = () => Promise.reject(new VpcError('not_shown', 'No pass in tests'));
  askByNumber: Link['askByNumber'] = async () => {};
  cancelNumber = () => {};
  active = () => {};
  answered = () => this.set({ ask: null });
  retry = async () => {};
  reopen = () => {};
}
