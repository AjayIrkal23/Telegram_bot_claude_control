import { unifiedMergeView } from '@codemirror/merge';
import type { Extension, Text } from '@codemirror/state';

/** How long it may look for the smallest difference before it says "all of this". */
const LIMITS = { scanLimit: 500, timeout: 500 };

/** The PC's version above his own, piece by piece, in the editor itself: he goes on writing in it, and Undo knows every step. */
export function besideHis(original: Text, pc: string): Extension {
  return unifiedMergeView({
    original, diffConfig: LIMITS,
    mergeControls: (type, action) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = type === 'reject' ? `Take ${pc}'s` : 'Keep mine';
      button.onmousedown = (event) => event.preventDefault();          // the cursor, and with it the keyboard of a phone, stays
      button.onclick = action;
      return button;
    },
  });
}

/** Only to look at: without buttons, with what is the same folded away. */
export const FOLDED = { margin: 3, minSize: 6 };
export const inOneColumn = (original: Text): Extension =>
  unifiedMergeView({ original, diffConfig: LIMITS, mergeControls: false, collapseUnchanged: FOLDED });
export const DIFF = LIMITS;
