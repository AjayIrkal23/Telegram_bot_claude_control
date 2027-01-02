/** The words for what he holds. */
import { inTelegram, isPhone } from '../telegram/telegram.ts';

export const held = (): string => (isPhone ? 'this phone' : inTelegram ? 'this computer' : 'this browser');

/** Where the phone itself is meant (only a phone closes a "not ready" line): on a computer it is not in his hand. */
export const hisPhone = (): string => (isPhone ? 'this phone' : 'your phone');
