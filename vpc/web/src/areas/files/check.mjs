// What only a real window shows of the files, in the installed Chrome with the built page: files on their way arrive whole (transfers/check.mjs), and a folder of
// 20,000 files is scrolled without a halt. No server; everything ends with the command.
//   node src/areas/files/check.mjs [part of a name]   (VPC_DIST: a folder that is built already)
import { withBuild } from '../../../scripts/built.mjs';
import { stage } from '../../../scripts/stage.mjs';
import { scenes } from './scenes.mjs';
import transfers from './transfers/check.mjs';

let failed = 0;
const say = (good, what, more = '') => { if (!good) failed += 1; console.log(`${good ? 'ok  ' : 'FAIL'} ${what}${more && ` (${more})`}`); };
const show = (name) => scenes.find((scene) => scene.name === name).set;

async function scrolling(dist) {
  for (const [name, size, slower] of [['a computer', 'desk', 1], ['a phone, 4 times slower', 'phone', 4]]) {
    const now = await stage({ ...show('folder-many'), size, dist });
    const list = now.page.getByRole('list', { name: 'Files in many' });
    await list.waitFor();
    if (slower > 1) await (await now.page.context().newCDPSession(now.page)).send('Emulation.setCPUThrottlingRate', { rate: slower });
    const frames = await list.evaluate(async (box) => {
      const took = [];
      let last = performance.now();
      for (let i = 0; i < 90; i += 1) {
        box.scrollTop += i < 60 ? 400 : 12_000;
        await new Promise((done) => { requestAnimationFrame(done); });
        took.push(performance.now() - last);
        last = performance.now();
      }
      return took.sort((a, b) => a - b);
    });
    await now.page.getByRole('button', { name: /^camera-/ }).first().waitFor();
    say(frames[45] < 34 && frames[85] < 100, `20,000 files on ${name}`, `median ${frames[45].toFixed(1)} ms a frame, 95 of 100 below ${frames[85].toFixed(1)} ms`);
    await now.close();
  }
}

await withBuild(['files'], async (dist) => {
  for (const part of [...transfers(stage, show, say), scrolling].filter(({ name }) => name.includes(process.argv[2] ?? ''))) {
    try { await part(dist); } catch (error) { say(false, part.name, String(error).split('\n').slice(0, 3).join(' ')); }
  }
});
console.log(failed ? `${failed} failed` : 'all good');
process.exitCode = failed ? 1 : 0;
