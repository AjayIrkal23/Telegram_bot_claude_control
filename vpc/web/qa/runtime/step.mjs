// What a step of qa/steps does is a picture pair of its own: a listener that it runs has no control that could be pressed, and
// these two pictures are then all that shows it.
import { join } from 'node:path';
import { drawnSince, ranOf, ranSince, sentSince, settle, wordsSeen, world } from '../world.mjs';
import { faultsOf } from './judge.mjs';

/** Takes the step on an open page and returns the record of it, in the form of a press. */
export async function takeStep(shown, step, { place, scene, size, number, shot, root, placeOf, expect }) {
  const { page, pcs = {}, errors = [] } = shown;
  const [before, after] = [`${number}-before.png`, `${number}-after.png`];
  await page.screenshot({ path: join(shot, before), scale: 'css' });
  const [ran, said, sending, drawing] = [await ranOf(page), errors.length, sentSince(pcs), await drawnSince(page, root)];
  await step(page, world(shown));
  await settle(page);
  await page.screenshot({ path: join(shot, after), scale: 'css' });
  const sent = sending();
  const places = [...new Set((await ranSince(page, ran)).map(placeOf))];
  const console = errors.slice(said);
  // Never "dead": what a finger that has left the chart changed may be gone again.
  const { faults } = faultsOf({ how: 'step', sent, ran: places, off: true, place, console }, expect);
  const text = await wordsSeen(page);
  const label = place.split('#').at(-1);
  return { place, scene: scene.name, size, how: 'step', label, sent, dead: false, console, faults, places, drawn: await drawing(), text, before, after };
}
