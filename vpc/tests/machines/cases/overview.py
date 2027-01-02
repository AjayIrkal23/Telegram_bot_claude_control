"""The rows of the overview's topics (contracts 10.4), and the few steps that the other files of system and network cases
take from here: a press as the app sends it, a topic, a job, a change that is kept or left."""
import asyncio
import json
import os

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from vpc.common import registry
from vpc.common.protocol import b64u, lp, unb64u
from vpc.tests.machines.case import Case, keep, says, sh, until
from vpc.tests.machines.device import Refused

SERVER = {"server": "the row belongs to the desktop, and a server has none"}


def pin_for(world, action: str) -> str | None:
    """A press of a `D` action, on a shared PC too, carries the PIN."""
    entry = registry.load()[action]
    return world.s.who["pin"] if "D" in (entry["level"], entry.get("level_shared")) else None


async def act(world, action: str, args: dict | None = None, **more):
    return await world.d.act(action, args, pin=pin_for(world, action), **more)


async def refused(world, action: str, args: dict | None, code: str) -> str:
    try:
        await act(world, action, args)
    except Refused as error:
        assert error.code == code, f"{action}: {error}"
        return str(error)
    raise AssertionError(f"{action} was allowed; {code} was expected")


async def secret_act(world, action: str, args: dict | None, secret: dict | None = None, **inside):
    """A signed action with a secret (or more: `new_pin`) in its seal, and the answer that comes back sealed
    (contracts 6.1)."""
    d, own = world.d, ec.generate_private_key(ec.SECP256R1())
    ikm = own.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), d.root_pub))

    def key(info: bytes) -> AESGCM:                 # the seal and its answer each have their own (contracts 6.1)
        return AESGCM(HKDF(hashes.SHA256(), 32, unb64u(d.ready["sid"]), info).derive(ikm))
    d.sealed = max(d.sealed + 1, int(asyncio.get_running_loop().time() * 1000) + 1_800_000_000_000)
    plain = {"n": d.sealed} | ({"pin": pin_for(world, action)} if pin_for(world, action) else {})
    plain |= ({"secret": secret} if secret else {}) | inside
    iv = os.urandom(12)
    public = own.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    seal = {"epk": b64u(public), "iv": b64u(iv),
            "ct": b64u(key(b"vpc1 seal").encrypt(iv, json.dumps(plain).encode(), lp("vpc1 seal", d.pc.host)))}
    answer = d._data(await d.signed(action, args, seal=seal))
    if isinstance(answer, dict) and "reply" in answer:
        box = answer["reply"]
        return json.loads(key(b"vpc1 seal reply").decrypt(unb64u(box["iv"]), unb64u(box["ct"]),
                                                          lp("vpc1 reply", d.pc.host)))
    return answer


async def topic(world, name: str, args: dict | None = None):
    try:
        return await world.d.topic(name, args)
    except asyncio.TimeoutError:
        said = next((m for m in world.d.seen if m.get("id") == world.d.number and m["t"] == "res"), {})
        raise AssertionError(f"the topic {name} gave nothing: {said.get('code')} {said.get('msg')}") from None


async def rows(world, name: str, args: dict | None = None, key: str = "rows") -> list:
    return (await topic(world, name, args))[key]


async def one(world, name: str, test, args: dict | None = None, key: str = "rows", seconds: float = 30) -> dict:
    """The first row of a topic that fits, waited for."""
    async def look():
        return next((row for row in await rows(world, name, args, key) if test(row)), None)
    return await until(f"a row of {name}", look, seconds, 1)


async def told(m, command: str, pattern: str, user: str = "root", seconds: float = 20) -> str:
    """What the system says, once it says this."""
    last = [""]

    async def look():
        rc, out, error = await m.run(command, user=user)
        last[0] = out + error
        try:
            says(last[0], pattern)
        except AssertionError:
            return None
        return last[0].strip() or "(nothing)"
    try:
        return await until(command[:80], look, seconds, 0.5)
    except AssertionError:
        says(last[0], pattern)
        raise


async def job(world, answer: dict, seconds: float = 900, state: str = "done") -> dict:
    ident = answer["job"]

    async def look():
        found = next((j for j in await rows(world, "jobs") if j["id"] == ident), None)
        return found if found and found["state"] != "running" else None
    done = await until(f"the job {ident}", look, seconds, 2)
    assert done["state"] == state, f"the job ended {done['state']}: {done.get('line')}"
    return done


async def again(world) -> None:
    """The socket anew, as the page does after the door has cut it, unlocked."""
    async def back():
        try:
            if world.d.ws and not world.d.ws.closed:
                await world.d.ws.close()
            world.d.seen.clear()
            await world.d.connect()
            await world.d.auth()
            await world.d.unlock(world.s.who["pin"])
            return True
        except (Exception, asyncio.TimeoutError):        # the link of the door is not there yet
            return None
    await until("the page comes back", back, 90, 2)


async def change_state(world, ident: str, states: tuple, seconds: float = 90) -> dict:
    async def look():
        try:
            message = await world.d.wait("change", seconds=5)
        except asyncio.TimeoutError:
            return None
        except (ConnectionError, OSError):
            await again(world)
            return None
        found = message["change"]
        return found if found["id"] == ident and found["state"] in states else None
    return await until(f"the change in {states}", look, seconds, 0.2)


async def kept(world, answer: dict) -> None:
    """Keep, over a socket that was opened after the change was made. A change of the network may cut the line without a
    word: the page opens anew when it hears nothing for 4 s (web/src/core/net/changes.ts), and so does the case."""
    change = answer["change"]
    if change.get("net"):
        await asyncio.sleep(5)                      # the PC applies 1 s after its answer
        await again(world)                          # which names every change that still holds
    await change_state(world, change["id"], ("pending", "failed"))
    if change.get("net"):
        await again(world)                          # Keep counts only over a line opened after the change was applied
    await act(world, change.get("keep_act") or "change.keep", {"id": change["id"]})
    await change_state(world, change["id"], ("kept",))


def pressed(action: str, args, ask: str, becomes: str, back=None, user: str = "root", keeps: bool = False,
            seconds: float = 30, **more) -> Case:
    """One press. `args`: a dict, or `async (world) -> dict`. `ask`: what the system says, by another tool than the app;
    after the press it has to say `becomes` (a pattern). `back`: the command that puts the system as it was."""
    async def do(world):
        before = (await world.m.run(ask, user=user))[1]
        given = await args(world) if callable(args) else args
        answer = await act(world, action, given)
        if isinstance(answer, dict) and "change" in answer and keeps:
            await kept(world, answer)
        return given, before, answer

    async def proof(world, found):
        given, before, answer = found
        after = await told(world.m, ask, becomes, user, seconds)
        keep(world, "proof.json", {"sent": given, "answer": answer, "before": before, "after": after})

    async def undo(world):
        await sh(world.m, back, user)
    return Case(do, proof, undo if back else None, **more)


# --- what this PC does now

async def _live(world):
    return await topic(world, "live")


async def _live_proof(world, found):
    total = int((await sh(world.m, "awk '/^MemTotal/{print $2}' /proc/meminfo")).strip()) * 1024
    cores = int(await sh(world.m, "nproc"))
    up = float((await sh(world.m, "cat /proc/uptime")).split()[0])
    keep(world, "live.json", found)
    assert found["mem"]["total"] == total and len(found["cpu"]["cores"]) == cores
    assert abs(found["uptime_s"] - up) < 30 and 0 <= found["cpu"]["pct"] <= 100


async def _slow(world):
    return await topic(world, "slow")


async def _slow_proof(world, found):
    total = (await sh(world.m, "df -B1 --output=size / | tail -1")).strip()
    keep(world, "slow.json", found)
    assert next(d for d in found["disks"] if d["mount"] == "/")["total"] == int(total)


async def _identity(world):
    return await topic(world, "identity")


async def _identity_proof(world, found):
    kernel = (await sh(world.m, "uname -r")).strip()
    release = (await sh(world.m, ". /etc/os-release; echo $VERSION_ID")).strip()
    keep(world, "identity.json", found)
    assert found["kernel"] == kernel and release in found["os"] and found["threads"] == int(await sh(world.m, "nproc"))


CASES = {
    "topic.live": Case(_live, _live_proof), "topic.slow": Case(_slow, _slow_proof),
    "topic.identity": Case(_identity, _identity_proof),
}
