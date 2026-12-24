// What only a real window shows of the files, in the installed Chrome with the built page: an upload whose line breaks arrives whole, and a folder of 20,000
// files is scrolled without a halt. No server; everything ends with the command.   node src/areas/files/check.mjs   (VPC_DIST: a folder that is built already)
import { createHash } from 'node:crypto';
import { withBuild } from '../../../scripts/built.mjs';
import { stage } from '../../../scripts/stage.mjs';
import { scenes } from './scenes.mjs';

let failed = 0;
const say = (good, what, more = '') => { if (!good) failed += 1; console.log(`${good ? 'ok  ' : 'FAIL'} ${what}${more && ` (${more})`}`); };
const sha = (data) => createHash('sha256').update(data).digest('hex');
const show = (name) => scenes.find((scene) => scene.name === name).set;
const DATA = Buffer.from(Uint8Array.from({ length: 5_000_000 }, (_, i) => (i * 7 + (i >> 8)) & 255));

async function upload(dist) {
  let [there, tries] = [Buffer.alloc(0), 0];
  const set = show('home');
  const { pcs } = set;
  pcs.mercy.acts['files.upload'] = () => ({ url: '/up/T0K3N', offset: there.length });
  const now = await stage({ ...set, pcs, door: 'web', size: 'desk', dist });
  await now.page.route('**/up/T0K3N', async (route) => {
    const request = route.request();
    const headers = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Methods': 'PUT', 'Access-Control-Allow-Headers': 'x-offset' };
    if (request.method() === 'OPTIONS') { await route.fulfill({ status: 204, headers }); return; }
    const say_ = (answer) => route.fulfill({ headers, contentType: 'application/json', body: JSON.stringify(answer) });
    const [offset, body] = [Number(request.headers()['x-offset']), request.postDataBuffer() ?? Buffer.alloc(0)];
    tries += 1;
    if (offset !== there.length) { await say_({ offset: there.length }); return; }
    if (tries < 3) { there = Buffer.concat([there, body.subarray(0, 1_300_007)]); await route.abort('connectionreset'); return; }        // a part came through
    there = Buffer.concat([there, body]);
    await say_({ saved: '/home/mercy/film.mp4' });
  });
  await now.page.getByRole('button', { name: 'Upload' }).waitFor();
  await now.page.locator('input[type=file]').setInputFiles({ name: 'film.mp4', mimeType: 'video/mp4', buffer: DATA });
  await now.page.getByText('1 arrived').waitFor({ timeout: 15_000 });
  say(tries === 3 && sha(there) === sha(DATA), 'an upload whose line broke twice arrives whole', `${tries} requests, ${there.length} bytes, sha256 ${sha(there).slice(0, 12)} and ${sha(DATA).slice(0, 12)}`);
  await now.close();
}

async function many(dist) {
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
  for (const part of [upload, many]) { try { await part(dist); } catch (error) { say(false, part.name, String(error).split('\n').slice(0, 3).join(' ')); } }
});
console.log(failed ? `${failed} failed` : 'all good');
process.exitCode = failed ? 1 : 0;
