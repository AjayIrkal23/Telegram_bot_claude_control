const UNITS = ['B', 'KB', 'MB', 'GB', 'TB', 'PB'];

/** 1 KB = 1024 B, as the PCs count their memory. One decimal below 10, none above. */
export const formatBytes = (bytes: number): string => amount(bytes, 10);
/** A rate moves: 11.4 MB/s says more than 11. */
export const formatRate = (bytesPerSecond: number): string => `${amount(bytesPerSecond, 100)}/s`;

function amount(bytes: number, tenthsBelow: number): string {
  let value = Math.max(0, bytes);
  let unit = 0;
  while (Math.round(value) >= 1000 && unit < UNITS.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${unit && value < tenthsBelow - 0.05 ? value.toFixed(1) : Math.round(value)} ${UNITS[unit]}`;
}

export function formatDuration(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s`;
  const min = Math.floor(s / 60);
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  if (h < 24) return min % 60 ? `${h} h ${min % 60} min` : `${h} h`;
  const d = Math.floor(h / 24);
  return h % 24 ? `${d} d ${h % 24} h` : `${d} d`;
}

/** 4:12, for something that counts down. */
export function formatClock(seconds: number): string {
  const s = Math.max(0, Math.ceil(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export function formatAgo(unixSeconds: number, now = Date.now() / 1000): string {
  const s = now - unixSeconds;
  if (s < 45) return 'just now';
  if (s < 90 * 60) return `${Math.max(1, Math.round(s / 60))} min ago`;
  if (s < 36 * 3600) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} days ago`;
}

export function formatTime(unixSeconds: number): string {
  return new Date(unixSeconds * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
}

/** The time today; the day and the time before that. */
export function formatWhen(unixSeconds: number, now = new Date()): string {
  const date = new Date(unixSeconds * 1000);
  if (date.toDateString() === now.toDateString()) return formatTime(unixSeconds);
  const year = date.getFullYear() === now.getFullYear() ? undefined : 'numeric';
  return `${date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year })}, ${formatTime(unixSeconds)}`;
}
