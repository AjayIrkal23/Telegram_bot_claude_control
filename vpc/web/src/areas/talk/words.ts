import { formatTime, inTelegram, isPhone, type VpcError } from '../../core/index.ts';
import type { Reason, TalkState, TalkTopic } from './types.ts';

/** The texts of the specification of talking (4.1, 4.2 and 5.5), letter by letter. */
export const stillThere = (): string => `Still there? ${isPhone ? 'Tap' : 'Click'} to go on talking.`;

const MISSING = {
  none: 'This PC has no microphone and speaker.', no_mic: 'This PC has no microphone.', no_speaker: 'This PC has no speaker.',
  nobody: 'Nobody is logged in at this PC.',
};

/** The line below the button while no conversation of this app runs. `own`: the id of this device. `away`: that the PC does not answer. */
export function idleLine(data: TalkTopic | null, own: string | undefined, away: string | false, error: VpcError | null): string {
  if (away) return away;
  // A locked PC asks for its PIN by itself; its line stays empty.
  if (!data) return error && error.code !== 'locked' ? error.msg || 'The microphone and speaker of this PC could not be read.' : '';
  if (data.why) return MISSING[data.why];
  if (data.by && data.by !== own) return data.since === null ? '' : `In use since ${formatTime(data.since)}.`;
  return data.speaker?.name ?? '';
}

/** Of the rows of 4.2 that hold, the lowest one, without a second sentence that is not true then. */
export function statusText({ step, room, muted, speakerMuted }: TalkState, pc: string): string {
  if (step === 'waiting' || step === 'paused') return `The line is interrupted. The microphone of ${pc} is closed.`;
  if (speakerMuted) {
    return room === 'on' ? `The speaker of ${pc} is muted there. They cannot hear you.`
      : `The speaker and the microphone of ${pc} are off. Neither side hears the other.`;
  }
  const open = step === 'open';
  if (room !== 'on') {
    const off = room === 'muted' ? 'The room has switched its microphone off.'
      : room === 'mic_off' ? `The microphone of ${pc} is muted there.`
        : `${pc} is locked and cannot show the notice, so its microphone is off.`;
    return open && !muted ? `${off} They still hear you.` : off;
  }
  if (muted) return open ? 'Your microphone is off. You still hear the room.' : 'Your microphone is off.';
  if (open) return 'You and the room can hear each other.';
  if (step === 'ringing') return `The tone is ringing at ${pc}.`;
  return step === 'calling' ? `Calling ${pc}…` : 'Allow the microphone to talk.';
}

const ENDED: Record<Reason, string> = {
  ended: '',
  ended_here: 'It was ended at {pc}. For 2 minutes its microphone stays off until somebody there switches it on.',
  device: 'The microphone or speaker of {pc} was unplugged.',
  no_tone: '{pc} could not play the tone, so its microphone stayed closed.',
  no_notice: '{pc} cannot show the notice, so its microphone stayed closed.',
  paused: 'The app was in the background for a minute.',
  lost: 'The line to {pc} was lost.',
  quiet: 'You did not touch the app for 15 minutes.',
  moved: '',
  failed: 'The sound of {pc} stopped.',
};

/** What this device could not do: the PC was never asked, or the microphone went away. */
const HERE = {
  no_microphone: 'This device has no microphone.',
  old_browser: 'This browser cannot send your voice. On an iPhone it needs iOS 26.',
  microphone_gone: 'This device took the microphone away.',
};

/** `began`: the line was open once. Before that there is no conversation that could be over. */
export function overText(over: NonNullable<TalkState['over']>, pc: string, began: boolean): string {
  if (typeof over !== 'string') return over.msg;
  if (over === 'refused') {
    return inTelegram ? 'Telegram did not allow the microphone. Allow it for this bot, or talk in your browser.'
      : 'The microphone is blocked for this page. Allow it in the settings of the browser.';
  }
  if (over in HERE) return HERE[over as keyof typeof HERE];
  return `${began ? 'The conversation is over. ' : ''}${ENDED[over as Reason].replace('{pc}', pc)}`.trim();
}
