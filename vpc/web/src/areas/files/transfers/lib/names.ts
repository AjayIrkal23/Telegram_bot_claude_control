import type { SystemWords } from '../../../../core/index.ts';
import { concat, lp, utf8 } from '../../../../core/lib/bytes.ts';
import { sha256 } from './hash.ts';

const LONGEST = 255;                       // bytes, on every disk that counts

/** Cuts the stem and keeps the ending, so that a film stays a film. */
export function short(name: string, most = LONGEST): string {
  if (utf8(name).length <= most) return name;
  const dot = name.lastIndexOf('.');
  const ending = dot > 0 && utf8(name.slice(dot)).length <= most / 4 ? name.slice(dot) : '';
  let stem = name.slice(0, name.length - ending.length);
  while (utf8(stem + ending).length > most) stem = Array.from(stem).slice(0, -1).join('');
  return stem.trimEnd() + ending;
}

/** The name as the PC takes it: without characters that nobody sees (its own check refuses them), not too long. A name that is fine stays letter by letter. */
export function fitName(name: string, { validName }: SystemWords['path']): string {
  const seen = short(name.replace(/[\p{Cc}\p{Cs}]/gu, ''));
  if (validName(seen)) return seen;
  const plain = seen.replace(/[<>:"/\\|?*]/g, '_').replace(/[ .]+$/, '');
  return validName(plain) ? plain : `_${plain || 'file'}`;
}

/** The row of an upload in the topic `transfers`, as `id_of` in `vpc/agent/transferbook.py`: tells whether a file is the one that was not finished. */
export async function rowOf(folder: string, name: string, size: number, mtime: number): Promise<string> {
  return (await sha256(concat(lp(folder, name, String(size), String(mtime))))).slice(0, 12);
}

/** `lastModified` as the PC wants it: whole milliseconds, never before 1970. */
export const timeOf = (file: File): number => Math.max(0, Math.round(file.lastModified));
