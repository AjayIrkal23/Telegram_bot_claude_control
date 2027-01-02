import {
  IconFile, IconFileCode, IconFileText, IconFileTypePdf, IconFileZip, IconFolder, IconLink, IconMovie, IconMusic, IconPhoto,
} from '@tabler/icons-react';
import { formatBytes, formatWhen, type SystemWords } from '../../../core/index.ts';
import type { Item, Kind } from '../types/files.ts';

type Icon = typeof IconFile;
const ENDINGS: [Icon, string][] = [
  [IconPhoto, 'png jpg jpeg gif webp avif svg bmp ico tif tiff heic psd'], [IconMovie, 'mp4 mov mkv webm avi m4v mpg mpeg'], [IconMusic, 'mp3 wav flac ogg opus m4a aac'],
  [IconFileTypePdf, 'pdf'], [IconFileZip, 'zip gz tgz xz bz2 zst 7z rar tar deb whl jar'], [IconFileText, 'txt md log csv tsv rtf doc docx odt xls xlsx ods ppt pptx odp'],
  [IconFileCode, 'js mjs cjs ts tsx jsx py go rs c h cpp hpp java kt sh zsh bash json jsonl yaml yml toml ini conf cfg env xml html css scss sql vue svelte php rb lua swift dart'],
];
const BY_ENDING = new Map(ENDINGS.flatMap(([icon, words]) => words.split(' ').map((ending) => [ending, icon] as const)));

export function iconOf(name: string, type: Kind): Icon {
  if (type === 'dir') return IconFolder;
  if (type === 'link') return IconLink;
  return BY_ENDING.get(name.split('.').at(-1)!.toLowerCase()) ?? IconFile;
}

/** The size of a folder is that of its list, which says nothing. */
export const sizeOf = ({ type, size }: Pick<Item, 'type' | 'size'>): string => (type === 'file' ? formatBytes(size) : type === 'link' ? 'link' : '');

const TEN_MONTHS = 300 * 86_400;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
/** Short enough for a column, as `ls` says it: the time today, the day within some months, else the year. Made by hand, because a list that is scrolled asks for hundreds in a second. */
export function whenOf(mtime: number, now = new Date()): string {
  const date = new Date(mtime * 1000);
  const [day, month, year] = [date.getDate(), date.getMonth(), date.getFullYear()];
  if (day === now.getDate() && month === now.getMonth() && year === now.getFullYear()) return `${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`;
  return Math.abs(now.getTime() / 1000 - mtime) < TEN_MONTHS ? `${day} ${MONTHS[month]}` : String(year);
}
export const noteOf = (item: Item): string =>
  [item.type === 'file' ? formatBytes(item.size) : '', item.mtime ? formatWhen(item.mtime) : '', item.target ? `leads to ${item.target}` : ''].filter(Boolean).join(' · ');

/** Without the home folder in front, as he says it himself: `~/Downloads`. */
export function shortPath(path: string, home: string | undefined, { path: paths }: SystemWords): string {
  if (!home || path === home) return home ? '~' : path;
  const start = paths.join(home, '');
  return path.startsWith(start) ? paths.join('~', path.slice(start.length)) : path;
}
