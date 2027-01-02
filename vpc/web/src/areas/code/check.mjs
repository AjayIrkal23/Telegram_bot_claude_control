// What only a real window shows of the editor, in the installed Chrome with the built page and the headers of the door: what a phone's keyboard writes, a finger that
// marks, the row of signs above the keyboard, 2 MiB, drafts in the real database, and that Claude's change does not move the page away under him.
// No server; everything ends with the command.   node src/areas/code/check.mjs [part…]   (VPC_DIST: a folder that is built already with code and terminal)
import { withBuild } from '../../../scripts/built.mjs';
import * as hands from './checks/hands.mjs';
import * as keeping from './checks/keeping.mjs';
import { result, say } from './checks/window.mjs';

const { keyboard, quick, oddEnds, finger, changed, expression, deep, above } = hands;
const { place, difference, large, drafts, lock, later, terminal } = keeping;
const PARTS = { keyboard, quick, oddEnds, finger, changed, expression, deep, above, place, difference, large, drafts, lock, later, terminal };
const wanted = process.argv.slice(2);
await withBuild(['code', 'terminal'], async (dist) => {
  for (const [name, part] of Object.entries(PARTS)) {
    if (wanted.length && !wanted.includes(name)) continue;
    try { await part(dist); } catch (error) { say(false, name, String(error).split('\n').slice(0, 3).join(' ')); }
  }
});
console.log(result.failed ? `${result.failed} failed` : 'all good');
process.exitCode = result.failed ? 1 : 0;
