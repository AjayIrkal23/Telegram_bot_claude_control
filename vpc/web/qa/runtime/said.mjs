// What a press gets as a refusal that the tool makes up: the words of the app for the code (core/pages/auditText.ts), so that no picture
// shows a sentence that no PC says.
import { readFileSync } from 'node:fs';

const FAILED = readFileSync(new URL('../../src/core/pages/auditText.ts', import.meta.url), 'utf8').match(/const FAILED[^{]*\{([^}]*)\}/)[1];
// For `refused` those words are the code itself, which the sheet has said already: one sentence that a PC does send (common/protect_rules.py).
const REFUSED = readFileSync(new URL('../../../common/protect_rules.py', import.meta.url), 'utf8').match(/^SSH = "([^"]*)"/m)[1];

export function refusal(code, pc) {
  if (code === 'refused') return REFUSED.replace('{pc}', pc);
  const words = FAILED.match(new RegExp(`\\b${code}: '([^']*)'`))?.[1];
  if (!words) throw new Error(`core/pages/auditText.ts has no words for ${code}`);
  return `${words[0].toUpperCase()}${words.slice(1)}.`;
}
