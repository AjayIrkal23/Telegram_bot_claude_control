import { afterEach, expect, test, vi } from 'vitest';
import { VpcError } from '../net/error.ts';
import { fakeNet, paired } from './fakeNet.ts';

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

test('a topic that is given as an error is answered with it, so that a page can be seen with it', async () => {
  const net = await fakeNet({ mercy: { topics: { services: new VpcError('failed', 'systemd did not answer') } } });
  const link = await paired(net, 'mercy');
  await link.connect();
  const services = link.topic('services');
  services.subscribe(() => {});
  await vi.waitFor(() => expect(services.get().error).toMatchObject({ code: 'failed', msg: 'systemd did not answer' }));
});

test('a browser that only signed in watches what needs no unlock, and nothing else, as with a real PC', async () => {
  const web = { user: 'ajay', password: 'correct horse battery staple' };
  const net = await fakeNet({ mercy: { web } }, 'web');
  const link = net.link('mercy');
  await link.connect();
  await link.signIn(web.user, web.password, true);
  const [live, pcs] = [link.topic('live'), link.topic('pcs')];
  live.subscribe(() => {});
  pcs.subscribe(() => {});
  await vi.waitFor(() => expect(live.get().data).not.toBeNull());
  await vi.waitFor(() => expect(pcs.get().error).toMatchObject({ code: 'locked' }));
});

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
