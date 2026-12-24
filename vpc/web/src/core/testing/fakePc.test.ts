import { afterEach, expect, test, vi } from 'vitest';
import { fakeNet, paired } from './fakeNet.ts';

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

/** `fakeNet` hands the messages over one by one. A page in Chrome (scripts/stage.mjs) does not wait for the answer to the one before. */
test('two signed actions in one moment are taken in their order, and a slow one holds up nobody', async () => {
  const net = await fakeNet({ mercy: { acts: { 'vpc.devices.rename': ({ device }: { device: string }) => (device === 'a' ? new Promise((done) => { setTimeout(done, 80); }) : true) } } });
  const link = await paired(net, 'mercy');
  await link.connect();
  const [client] = net.pcs.mercy.clients;
  const { receive } = client;
  client.receive = async (text) => { void receive(text); };
  const verify = crypto.subtle.verify.bind(crypto.subtle);
  vi.spyOn(crypto.subtle, 'verify').mockImplementationOnce(async (...args) => {
    await new Promise((done) => { setTimeout(done, 40); });
    return verify(...args);
  });
  const answered: string[] = [];
  await Promise.all(['a', 'b'].map((device) => link.root('vpc.devices.rename', { device, label: 'x' }).then(() => answered.push(device))));
  expect(net.pcs.mercy.ran.map(({ args }) => args.device)).toEqual(['a', 'b']);
  expect(answered).toEqual(['b', 'a']);
});
