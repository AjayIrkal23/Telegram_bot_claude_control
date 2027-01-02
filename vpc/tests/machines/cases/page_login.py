"""The rows of signing in with a name and a password (contracts 25; ui-shell.md 4.4), each in a browser that was never
there. The sheet that sets them lives inside Telegram only, which a real vpc-root cannot be made to believe
(device.py), so `.set` sets them at the PC, as that sheet says one may."""
import json
import secrets

from vpc.common.protocol import b64u
from vpc.tests.data.transfer.onmachine import fresh
from vpc.tests.machines.bench import pair_code
from vpc.tests.machines.case import keep, sh, until
from vpc.tests.machines.cases.browser import row
from vpc.tests.machines.cases.join import SECOND, once
from vpc.tests.machines.cases.overview import act, again
from vpc.tests.machines.cases.users import stored
from vpc.tests.machines.device import Device

NAME = "ajay"
# of a test machine only
PASSWORD, NEXT = "only-for-a-test-machine-login-1", "only-for-a-test-machine-login-2"

HELPERS = r"""
const heading = page.getByRole('heading', { name: 'Sign in' });
const stay = page.getByRole('checkbox', { name: 'Stay signed in on this device' });
// Without the tick the key lives in the page only, and vpc-root drops the browser with its last tab.
const sign = async (password) => {
  await page.locator('input[name=username]').fill(job.args.user);
  await page.locator('input[name=password]').fill(password);
  await stay.check();
  await press(button('Sign in'));
};
const signedIn = async () => {
  await page.goto(`https://${job.host}/`);
  await heading.waitFor({ timeout: 20000 });
  await sign(job.args.password);
  await heading.waitFor({ state: 'hidden', timeout: 30000 });
  await page.waitForTimeout(1500);
};
const says = (words) => page.getByRole('alert').getByText(words).first().waitFor({ timeout: 20000 });
"""

LOGIN = HELPERS + r"""
await page.goto(`https://${job.host}/`);
await heading.waitFor({ timeout: 20000 });
if (new RegExp(`\\b${job.pc}\\b`, 'i').test(await page.locator('body').innerText())) throw new Error('the sign-in page names the PC');
await shot('the sign-in page names no PC');
if (await stay.isChecked()) throw new Error('"Stay signed in" is on in a browser that is not an installed app');
await sign('this-is-not-the-password');
await says('Name or password is wrong.');
await shot('a wrong password is said, and only that');
await sign(job.args.password);
await heading.waitFor({ state: 'hidden', timeout: 30000 });
await page.waitForTimeout(1500);
await shot('signed in: what a browser that only looks sees');
await page.reload(); await page.waitForTimeout(3000);
if (await heading.isVisible()) throw new Error('loaded anew, it asks for the password again');
await press(button('Sign out').first());
await press(page.getByRole('dialog').getByRole('button', { name: 'Sign out', exact: true }));
await heading.waitFor({ timeout: 30000 });
await shot('signed out');
"""

SET = HELPERS + r"""
await signedIn();
await ask('new_password');
await heading.waitFor({ timeout: 30000 });
await shot('a new password at the PC threw this browser out');
await sign(job.args.password);
await says('Name or password is wrong.');
await sign(job.args.next);
await heading.waitFor({ state: 'hidden', timeout: 30000 });
await shot('only the new one gets in');
"""

FIRST_CONTROL = HELPERS + r"""
await signedIn();
await go([job.pc, 'overview']);
await press(button(`Unlock ${job.pc}`).first());
const sheet = page.getByRole('dialog', { name: /Confirm this browser/ });
await sheet.waitFor();
await shot('the first time it wants more than to look: confirm on the phone, once');
await press(sheet.getByRole('button', { name: 'I have a code' }));
await sheet.getByRole('textbox', { name: 'Pairing code' }).fill(await ask('code'));
await press(sheet.getByRole('button', { name: 'Connect', exact: true }));
await sheet.waitFor({ state: 'hidden', timeout: 20000 });
await unlock();
await button(`Unlock ${job.pc}`).first().waitFor({ state: 'hidden', timeout: 20000 });
await shot('confirmed once, the PIN controls');
"""

NOT_ME = HELPERS + r"""
await signedIn();
await ask('not_me');
await heading.waitFor({ timeout: 30000 });
await shot('"Not me" in the chat threw this browser out');
await sign(job.args.password);
await says(/opens nothing since "Not me"|lets nobody in any more/);
await shot('the password lets nobody in any more');
"""

PASS = HELPERS + r"""
await signedIn();
await go([]);
if (job.size === 'phone') {                     // one table for both, a column for each
  const table = page.getByRole('table').filter({ has: page.getByRole('columnheader', { name: job.args.second }) });
  await table.getByRole('columnheader', { name: job.pc }).waitFor({ timeout: 60000 });
  await table.getByRole('row', { name: /CPU/ }).getByRole('cell').filter({ hasText: /\d+ ?%/ }).nth(1).waitFor({ timeout: 60000 });
} else {                                        // a column for each PC, its figures in it
  for (const name of [job.pc, job.args.second]) {
    await page.locator(`[data-pc="${name}"]`).getByText(/\d+ ?%/).first().waitFor({ timeout: 60000 });
  }
}
await shot('one password: both PCs show their figures');
"""


async def _set(world, password: str) -> None:
    await sh(world.m, f"printf '{NAME}\\n{password}\\n{password}\\n' | vpc login 2>&1")


async def _off(world, *_) -> None:
    await sh(world.m, "vpc login off 2>&1; true")


async def _new_browser(world, size) -> tuple[dict, dict]:
    """A login set at the PC, and a browser profile that nobody has used."""
    await fresh(world)
    await _set(world, PASSWORD)
    return {"user": NAME, "password": PASSWORD, "next": NEXT, "profile": f"login-{secrets.token_hex(4)}", "hosts": []}, {}


async def _set_before(world, size):
    args, asks = await _new_browser(world, size)

    async def new_password():
        await _set(world, NEXT)
    return args, asks | {"new_password": new_password}


async def _not_me_before(world, size):
    told = world.s.telegram
    told.started.add(world.s.who["owner"])              # he has written to the bot, as at every setup
    await sh(world.m, "systemctl restart vpc-root")     # it tells of a new sign-in six times an hour, then no more
    await again(world)
    args, asks = await _new_browser(world, size)
    mark = len(told.sent)

    async def not_me():
        async def look():
            for message in reversed(told.sent[mark:]):
                markup = str(message.get("reply_markup", ""))
                if "signed in at" in message.get("text", "") and "vpc:notme:" in markup:
                    data = "vpc:notme:" + markup.split("vpc:notme:")[1].split('"')[0].split("'")[0]
                    return data, message["message_id"]
            return None
        data, panel = await until("the message of this sign-in with [Not me] in the chat", look, 40, 1)
        told.tap(data, panel, world.s.who["owner"])
    return args, asks | {"not_me": not_me}


async def _pass_before(world, size):
    await once(world)                                   # the second PC gets the release and joins with an invitation
    args, asks = await _new_browser(world, size)
    other = next(one for one in (await world.d.topic("pcs"))["peers"] if one["name"] == SECOND)
    pin = world.s.who["pin"]
    there = Device(world.s, other["host"])
    async with there:
        await there.pair(await pair_code(world.m2))
        await there.unlock(pin)
        key = (await act(world, "vpc.login.get"))["key"]
        await there.act("vpc.login.trust", {"host": world.s.who["host"], "key": key, "on": True}, pin=pin)
        await act(world, "vpc.login.show", {"host": other["host"], "root_pub": b64u(there.root_pub)})
    return args | {"second": SECOND, "hosts": [other["host"]]}, asks


async def _in(world, size) -> list[dict]:
    """The browsers that vpc-root holds as signed in with the password."""
    entries = (await stored(world, "devices"))["devices"].values()
    keep(world, f"{size}-devices.json", [{"label": one.get("label"), "control": one.get("control"), "login": one.get("login")}
                                         for one in entries])
    return [one for one in entries if one.get("login")]


async def _signed_in(world, size, args, got):
    assert await _in(world, size), "no browser is signed in with the new password"


async def _confirmed(world, size, args, got):
    assert any(one.get("control") for one in await _in(world, size)), "no browser with the password got control"


async def _held(world, size, args, got):
    assert not await _in(world, size), "a browser with the password is still in"


async def _there(world, size, args, got):
    rc, out, _ = await world.m2.run("cat /var/lib/vpc/devices.json", user="root")
    assert rc == 0 and any(one.get("login") for one in json.loads(out)["devices"].values()), \
        "the second PC holds no browser that came in with a pass"


CASES = {
    "page.login": row(LOGIN, _new_browser, _held, undo=_off),
    "page.set": row(SET, _set_before, _signed_in, undo=_off),
    "page.first_control": row(FIRST_CONTROL, _new_browser, _confirmed, undo=_off),
    "page.notme": row(NOT_ME, _not_me_before, _held, undo=_off),
    "page.pass": row(PASS, _pass_before, _there, undo=_off, needs="two", seconds=500),
}
