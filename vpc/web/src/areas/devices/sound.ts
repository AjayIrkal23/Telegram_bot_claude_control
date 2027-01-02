import type { Session } from '../../core/index.ts';
import type { Endpoint, Sound } from './types.ts';

/** Whether an output belongs to a sound card. `caps.sound_out` says it for the moment of the login, before he plugged something in. */
export const real = (sink: Endpoint, caps: Session['caps']): boolean => sink.hardware ?? Boolean(caps.sound_out);

/** The default output in one or two words, for the quick switch and the list of the settings. */
export function level({ sinks }: Sound, caps: Session['caps']): string {
  const out = sinks.find((sink) => sink.default);
  if (!out) return 'No output';
  if (!real(out, caps)) return 'Dummy device';
  return out.mute ? 'Muted' : `${Math.round(out.volume * 100)} %`;
}
