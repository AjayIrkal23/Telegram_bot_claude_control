// What scenarios 6, 11, 12, 13, 14 and 24 (tests.md 2) read of a PC in test mode: the commands of vpc-root and the
// actions of the agent that a press has caused, and that no secret stands in either.
import { existsSync, readFileSync } from 'node:fs';
import { expect, type World } from '../world.ts';

/** What vpc-root reads by itself, whoever asks for nothing: the board of a server and a restart that is planned. */
const BY_ITSELF = [['ipmitool'], ['smartctl'], ['busctl', '--json=short', 'get-property', 'org.freedesktop.login1']];

/** The line of a file that vpc-root would put back has no argv: it stands in the list as `['restore']`. */
const commands = (world: World, pc: string) => world.exec(pc).map((argv) => argv ?? ['restore'])
  .filter((argv) => !BY_ITSELF.some((start) => start.every((word, i) => argv[i] === word)));

/** From now on: the commands (without the reads above) and the actions. */
export function since(world: World, pc = 'mercy') {
  const [ran, did] = [commands(world, pc).length, world.acts(pc).length];
  return { ran: () => commands(world, pc).slice(ran), did: () => world.acts(pc).slice(did) };
}

/** Neither log holds `secret`, from the start of the stack on. */
export function nowhere(world: World, secret: string, pc = 'mercy') {
  const { exec_log, acts_log } = world.about.pcs[pc];
  for (const log of [exec_log, acts_log]) expect(existsSync(log) ? readFileSync(log, 'utf8') : '').not.toContain(secret);
}
