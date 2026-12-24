/** Why the PC should send little: data saving is on, it is mobile data, or this phone does not say what it is (every iPhone). */
export type Thrift = 'saving' | 'mobile' | 'unknown' | null;

type Line = EventTarget & { type?: string; saveData?: boolean };
const line = (): Line | undefined => (navigator as { connection?: Line }).connection;

/** A phone counts as being on mobile data until it says that it is on Wi-Fi: the other mistake would cost him money. */
export function thrift(phone: boolean): Thrift {
  const { type, saveData } = line() ?? {};
  if (saveData) return 'saving';
  if (type === 'cellular') return 'mobile';
  return !phone || type === 'wifi' || type === 'ethernet' ? null : 'unknown';
}

/** He leaves the house, or comes home. */
export function onNetwork(changed: () => void): () => void {
  const now = line();
  now?.addEventListener?.('change', changed);
  return () => now?.removeEventListener?.('change', changed);
}
