import { MOST_TABS } from '../lib/kept.ts';
import type { Desk } from './desk.ts';
import { OpenFile } from './file.ts';

/** The thirteenth takes the place of the one that he has not looked at for the longest time; undefined: all of them hold something unsaved, and the page says so. */
export function add(desk: Desk, path: string, root = false): OpenFile | undefined {
  if (desk.files.length >= MOST_TABS) {
    const [oldest] = desk.files.filter((file) => !file.dirty && !file.saving && file !== desk.second).sort((a, b) => a.used - b.used);
    if (!oldest) { desk.onFull(); return undefined; }
    remove(desk, oldest);
  }
  const file = new OpenFile(path, root);
  desk.files = [...desk.files, file];
  return file;
}

/** Closes a tab, with what of it is not saved: he has been asked. */
export function remove(desk: Desk, file: OpenFile): void {
  const at = desk.files.indexOf(file);
  if (at < 0) return;
  desk.files = desk.files.filter((one) => one !== file);
  if (desk.second === file) { desk.second = null; desk.inSecond = false; }
  if (desk.active === file) {
    const rest = desk.files.filter((one) => one !== desk.second);
    desk.active = rest[Math.min(at, rest.length - 1)] ?? desk.second;
    if (desk.active === desk.second) { desk.second = null; desk.inSecond = false; }
  }
  desk.drafts.drop(file);
  desk.write();
  desk.changed();
  if (desk.active?.phase === 'waiting') void desk.read(desk.active);
}

/** Two files side by side. A text stands in one place only, so the one in front makes room when he wants that very one beside. */
export function beside(desk: Desk, path: string): void {
  const file = desk.find(path) ?? add(desk, path);
  if (!file) return;
  if (file === desk.active) {
    const other = desk.second ?? desk.files.find((one) => one !== file) ?? null;
    if (!other) return;
    desk.active = other;
    if (other.phase === 'waiting') void desk.read(other);
  }
  desk.second = file;
  void desk.show(file);
}
export function endBeside(desk: Desk): void {
  desk.second = null;
  desk.inSecond = false;
  desk.changed();
}

/** He gave a file or a folder another name: what is open of it goes along, with everything that is not saved. */
export function renamed(desk: Desk, from: string, to: string): void {
  for (const file of desk.files) {
    const rest = file.path.slice(from.length);
    if (file.root || !file.path.startsWith(from) || !/^([/\\]|$)/.test(rest)) continue;
    desk.drafts.drop(file);
    file.moveTo(to + rest);
    desk.drafts.note(file);
  }
  desk.write();
  desk.changed();
}
