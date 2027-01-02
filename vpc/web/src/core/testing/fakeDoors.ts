import { b64u, lp, unb64u, type Bytes } from '../lib/bytes.ts';
import { deviceId, hmac, random, sha256, webNumber } from '../lib/crypto.ts';
import { verify } from './fakeKeys.ts';
import { fail, now, type Refusal } from './fakeLogin.ts';
import type { Device, FakePc, Waiting } from './fakePc.ts';

/** One socket before it knows whom it talks to. */
export type Knocking = {
  fake: FakePc; host: string; nonce: Bytes;
  send: (message: object) => void;
  close: (code: number) => void;
  /** After a good `auth`: the device and what the app sent. */
  enter: (id: string, known: Device, auth: object) => Promise<void>;
  reveal?: (message: any) => Promise<void>;
};

/** A month of looking for a browser that signed in (25.2). */
const LOOK_S = 30 * 86400;

/** The messages that let somebody in (contracts 5.1 to 5.3 and 25). False: it was none of them. */
export async function knock(door: Knocking, m: any): Promise<boolean> {
  const { fake, host, nonce, send } = door;
  try {
    if (m.t === 'auth') {
      if (m.pass) {
        const taken = await fake.login.take(m.pass, m.pub, host);
        await fake.welcome(unb64u(m.pub), taken.own, taken.until);
      }
      const known = fake.devices.get(m.device) ?? fail('unknown_device', `${fake.pc.name} does not know this device.`);
      if (!await verify(known.pub, m.sig, lp('vpc1 auth', host, nonce))) fail('bad_signature', 'Bad signature');
      await door.enter(m.device, known, m);
    } else if (m.t === 'login') {
      await fake.login.check(m, fake.root, host, nonce);
      send({ t: 'signed_in', device: await fake.welcome(unb64u(m.pub), m.own, now() + LOOK_S) });
    } else if (m.t === 'pair') {
      const pub = unb64u(m.pub);
      const { code } = fake.options;
      if (!code || m.mac !== await hmac(code, lp('vpc1 pair', host, pub))) fail('refused', 'wrong code, 2 tries left');
      await fake.know(pub, m.label, m.platform === 'android' || m.platform === 'ios');
      send({ t: 'paired', device: await deviceId(pub), root_pub: b64u(fake.root.pub), mac: await hmac(code!, lp('vpc1 pair ok', host, pub, fake.root.pub)) });
    } else if (m.t === 'web_begin') await begin(door, m);
    else if (m.t === 'web_reveal') await door.reveal!(m);
    else if (m.t === 'web_resume') {
      const { waiting } = fake;
      if (!waiting || m.req !== waiting.req || !await verify(waiting.pub, m.sig, lp('vpc1 web resume', host, nonce, m.req))) {
        fail('not_found', 'This request has ended. Start again.');
      }
      Object.assign(waiting!, { tell: send, resumed: waiting!.resumed + 1 });
      if (waiting!.approved) await waiting!.answer(true);
    } else return false;
  } catch (error) {
    const { code = 'failed', msg = String(error), extra = {} } = error as Refusal;
    send({ t: 'refused', code, msg, extra });
    door.close(4001);
  }
  return true;
}

/** A browser that asks to be let in by its number: the number counts when he types it on his phone. */
async function begin(door: Knocking, m: any): Promise<void> {
  const { fake, host, send } = door;
  if (fake.crowded && m.window !== fake.crowded) fail('busy', 'Too many browsers have asked. Try again in ten minutes, or connect with a code.');
  const [pub, req, nonceP] = [unb64u(m.pub), b64u(random(16)), random(32)];
  send({ t: 'web_challenge', req, root_pub: b64u(fake.root.pub), nonce_p: b64u(nonceP) });
  door.reveal = async (r) => {
    const nB = unb64u(r.n_b);
    if (b64u(await sha256(lp('vpc1 web commit', host, pub, nB))) !== m.commit) { door.close(4001); return; }
    const waiting: Waiting = {
      req, pub, number: await webNumber(host, pub, nB, fake.root.pub, nonceP), resumed: 0, approved: false, tell: send,
      answer: async (approved) => {
        waiting.approved = approved;
        if (approved) (await fake.know(pub, 'Browser', false)).until = now() + 15 * 60;
        waiting.tell({ t: 'web_result', req, approved, ...(approved ? { device: await deviceId(pub) } : {}) });
      },
    };
    fake.waiting = waiting;
    send({ t: 'web_wait', req, expires: now() + 300 });
  };
}
