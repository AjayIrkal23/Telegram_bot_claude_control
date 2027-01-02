import { inject, vi } from 'vitest';
import { VpcError } from '../../../../core/net/error.ts';
import { startApp } from '../../../../core/state/app.ts';
import { FakeLink } from '../../../../core/testing/fakeLink.ts';
import { CAPS } from '../../../../core/testing/fixtures.ts';
import type { AreaDef } from '../../../../core/index.ts';
import { sumOf } from '../lib/sum.ts';

const join = (parts: Uint8Array[]): Uint8Array => { const all = new Uint8Array(parts.reduce((n, one) => n + one.length, 0)); let at = 0; for (const one of parts) { all.set(one, at); at += one.length; } return all; };
/** A loop: `Uint8Array.from` takes twenty times as long, which is half the time of a test with 33 MB on a busy PC. */
export const data = (size: number, seed = 1): Uint8Array => { const made = new Uint8Array(size); for (let i = 0; i < size; i += 1) made[i] = (i * 7 * seed + (i >> 5)) & 255; return made; };
export const file = (name: string, bytes: Uint8Array | number = 5000, more: { at?: number; way?: string } = {}): File => {
  const made = new File([(typeof bytes === 'number' ? data(bytes) : bytes) as BlobPart], name, { lastModified: more.at ?? 1_700_000_000_000 });
  if (more.way) Object.defineProperty(made, 'webkitRelativePath', { value: more.way });
  return made;
};

type Address = { path: string; size: number; key: string; overwrite: boolean };
type Refusal = VpcError | null | undefined;

/** The disk of a PC as contracts 15 and 22.6 say it: parts that go on, sums before the name, addresses that are over, names that are taken. */
export class Disk {
  files = new Map<string, Uint8Array>();
  folders = new Set<string>(['/d']);
  parts = new Map<string, Uint8Array>();
  asked: { id: string; args: any }[] = [];
  free = 1e12;
  /** Stands before everything else: what an action is answered with. */
  refuse: (id: string, args: any) => Refusal = () => null;
  more: Record<string, (args: any) => unknown> = {};
  #addresses = new Map<string, Address>();
  #count = 0;

  act = async (id: string, args: any): Promise<any> => {
    this.asked.push({ id, args });
    const refused = this.refuse(id, args);
    if (refused) throw refused;
    if (this.more[id]) return this.more[id](args);
    const exists = () => new VpcError('refused', 'There is already something with that name.', { reason: 'exists' });
    if (id === 'files.room') return { free: this.free, total: 2e12 };
    if (/files\.mkdir$/.test(id)) { if (this.folders.has(args.path) || this.files.has(args.path)) throw exists(); this.folders.add(args.path); return null; }
    if (/files\.upload$/.test(id)) {
      const path = `${args.dir}/${args.name}`;
      if (this.files.has(path) && !args.overwrite) throw exists();
      const key = `${path} ${args.size} ${args.mtime}`;
      const url = `/up/${id.startsWith('r') ? 'root' : 'user'}${this.#count += 1}`;
      this.#addresses.set(url, { path, size: args.size, key, overwrite: args.overwrite });
      return { url, offset: this.parts.get(key)?.length ?? 0, id: `row${this.#count}` };
    }
    return true;
  };
  of = (id: string): any[] => this.asked.filter((one) => one.id === id).map(({ args }) => args);
  /** Every address is over, as after Lock everything. */
  forget(): void { this.#addresses.clear(); }

  async take(url: string, offset: number, body: Uint8Array): Promise<{ status: number; response: any }> {
    const [path, sum] = url.split('?sum=');
    const address = this.#addresses.get(path);
    if (!address) return { status: 404, response: null };
    const have = this.parts.get(address.key) ?? new Uint8Array();
    if (offset !== have.length) return { status: 200, response: { offset: have.length } };
    const now = join([have, body]);
    this.parts.set(address.key, now);
    if (now.length < address.size || sum === 'later') return { status: 200, response: { offset: now.length } };
    if (await sumOf(new Blob([now as BlobPart])) !== sum) {
      this.parts.delete(address.key);
      return { status: 422, response: { ok: false, code: 'failed', msg: 'What has arrived is not what was sent. It was thrown away.', extra: { reason: 'sum' } } };
    }
    this.parts.delete(address.key);
    this.files.set(address.path, now);
    this.#addresses.delete(path);
    return { status: 200, response: { saved: address.path } };
  }
}

/** What happens to the requests that carry something: `breaks`: after how many bytes the line breaks, one number for each; none left: it holds. `down`: nothing at all gets through. */
export const line = { breaks: [] as number[], down: false, spoil: 0, sent: [] as { host: string; offset: number; bytes: number }[], most: 0, open: 0, hold: null as Promise<void> | null };

/** XMLHttpRequest with the disks behind it, by host. */
export function fakeXhr(disks: Record<string, Disk>): void {
  Object.assign(line, { breaks: [], down: false, spoil: 0, sent: [], most: 0, open: 0, hold: null });
  vi.stubGlobal('XMLHttpRequest', class {
    upload: { onprogress?: (event: { loaded: number }) => void } = {};
    onload?: () => void; onerror?: () => void; onabort?: () => void; onloadend?: () => void;
    status = 0; response: any = null; responseType = '';
    #url = new URL('https://x/'); #offset = 0; #over = false; #counted = false;
    open(_: string, address: string) { this.#url = new URL(address); }
    setRequestHeader(_: string, value: string) { this.#offset = Number(value); }
    #end(how?: () => void) { if (this.#counted) line.open -= 1; this.#counted = false; how?.(); this.onloadend?.(); }
    async send(body: Blob | null) {
      let bytes = new Uint8Array();
      if (line.down) { await Promise.resolve(); this.#end(this.onerror); return; }
      if (body) {
        line.open += 1;
        this.#counted = true;
        line.most = Math.max(line.most, line.open);
        try { bytes = new Uint8Array(await body.arrayBuffer()); } catch { if (!this.#over) this.#end(this.onerror); return; }
        if (line.hold) { this.upload.onprogress?.({ loaded: Math.floor(bytes.length / 2) }); await line.hold; }
      }
      if (this.#over) return;
      const cut = body ? line.breaks.shift() : undefined;
      const part = cut === undefined ? bytes : bytes.slice(0, cut);
      if (body) { this.upload.onprogress?.({ loaded: part.length }); line.sent.push({ host: this.#url.host, offset: this.#offset, bytes: part.length }); }
      if (line.spoil && part.length) { line.spoil -= 1; part[0] ^= 1; }
      const answer = await disks[this.#url.host].take(this.#url.pathname + this.#url.search, this.#offset, part);
      if (this.#over) return;
      if (cut !== undefined) { this.#end(this.onerror); return; }
      Object.assign(this, answer);
      this.#end(this.onload);
    }
    abort() { if (this.#over) return; this.#over = true; this.#end(this.onabort); }
  });
}

/** Both PCs, each with a disk, and the page connected with them. */
export function twoPcs(areas: AreaDef[] = []): { mercy: Disk; girni: Disk; links: Record<string, FakeLink> } {
  const { pcs, actions, topics } = inject('registry');
  const disks = { mercy: new Disk(), girni: new Disk() };
  const links = Object.fromEntries(pcs.map((pc) => [pc.name, new FakeLink(pc, {
    actions: actions[pc.name], levels: topics, caps: CAPS[pc.name], topics: { transfers: { rows: [] } }, act: disks[pc.name as 'mercy'].act,
  })]));
  startApp({ pc: pcs[0].name, build: 't', bot: 'b', caa: true, pcs }, Object.values(links), areas);
  fakeXhr(Object.fromEntries(pcs.map(({ name, host }) => [host, disks[name as 'mercy']])));
  return { ...disks, links };
}
