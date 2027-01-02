"""The rows of the accounts, the PIN and the paired devices (contracts 10.3, 16). What the PC says (`getent`, the files of
vpc-root, its log, `vpc status`) is the proof."""
import hashlib
import json
import os
import secrets

from vpc.common.protocol import b64u, lp, unb64u
from vpc.tests.machines.bench import pair_code
from vpc.tests.machines.case import Case, keep, says, sh, until
from vpc.tests.machines.cases.overview import act, again, refused, secret_act, told, topic
from vpc.tests.machines.device import Device, Refused
from vpc.tests.machines.machine import USER

_PERSON = "vpc-test-u"


async def stored(world, name: str) -> dict:
    """A file of vpc-root's state: JSON with spaces behind it."""
    return json.loads(await sh(world.m, f"cat /var/lib/vpc/{name}.json"))


async def logged(world, act_: str) -> str:
    """The line that vpc-root wrote into its log for this action."""
    return await told(world.m, f"grep -h '\"act\":\"{act_}\"' /var/log/vpc/audit-*.log | tail -1", "act")


async def with_state(world, name: str, code: str) -> None:
    """vpc-root stopped, its state file `name` changed by `code` (on the dict `d`), and started again."""
    script = (f"import json\np='/var/lib/vpc/{name}.json'\ntry: d=json.load(open(p))\nexcept FileNotFoundError: d={{}}\n"
              f"{code}\nopen(p,'w').write(json.dumps(d))")
    await sh(world.m, f"systemctl stop vpc-root && umask 077 && python3 - <<'E'\n{script}\nE\nsystemctl start vpc-root")


def mine(world) -> str:
    return hashlib.sha256(world.d.pub).hexdigest()[:16]


async def second(world, code: str | None = None) -> str:
    """One more device that was paired with a code, gone from the line again."""
    other = Device(world.s, world.s.who["host"])
    await other.__aenter__()
    try:
        await other.pair(code or await pair_code(world.m))
        return hashlib.sha256(other.pub).hexdigest()[:16]
    finally:
        await other.__aexit__(None, None, None)


# --- accounts

async def _new_person(world) -> None:
    await sh(world.m, f"id {_PERSON} >/dev/null 2>&1 || useradd -m {_PERSON}; echo '{_PERSON}:{secrets.token_hex(8)}' "
                      "| chpasswd")


async def _gone(world) -> None:
    await sh(world.m, f"userdel -r {_PERSON} >/dev/null 2>&1; true")


async def _add(world):
    await secret_act(world, "user.add", {"name": _PERSON, "full": "Test Person", "admin": False},
                     {"password": secrets.token_hex(8)})


async def _add_proof(world, _):
    said = await sh(world.m, f"getent passwd {_PERSON}; passwd -S {_PERSON}; id -nG {_PERSON}")
    keep(world, "person.txt", said)
    says(said, r":Test Person:/home/vpc-test-u:/bin/bash")
    says(said, rf"{_PERSON} P ")
    assert "sudo" not in said.splitlines()[-1].split()


async def _delete(world):
    await _new_person(world)
    said = [await refused(world, "user.delete", {"name": who, "remove_files": False}, "refused")
            for who in (USER, "root")]
    await act(world, "user.delete", {"name": _PERSON, "remove_files": True})
    return said


async def _delete_proof(world, said):
    left = await told(world.m, f"getent passwd {_PERSON} || echo gone; ls -d /home/{_PERSON} 2>&1; true", "No such")
    keep(world, "proof.json", {"refused": said, "after": left})
    says(left, "^gone")


async def _admin(world):
    await _new_person(world)
    await act(world, "user.admin", {"name": _PERSON, "on": True})


async def _admin_proof(world, _):
    said = await told(world.m, f"id -nG {_PERSON}", r"\bsudo\b")
    await act(world, "user.admin", {"name": _PERSON, "on": False})
    after = await sh(world.m, f"id -nG {_PERSON}")
    keep(world, "groups.txt", f"on: {said}\noff: {after}")
    assert "sudo" not in after.split()


async def _password(world):
    await _new_person(world)
    before = await sh(world.m, f"getent shadow {_PERSON} | cut -d: -f2 | sha256sum")
    await secret_act(world, "user.password", {"name": _PERSON}, {"password": secrets.token_hex(8)})
    return before


async def _password_proof(world, before):
    after = await sh(world.m, f"getent shadow {_PERSON} | cut -d: -f2 | sha256sum")
    said = await sh(world.m, f"passwd -S {_PERSON}")
    keep(world, "proof.json", {"the hash changed": before != after, "passwd -S": said})
    assert before != after
    says(said, rf"{_PERSON} P ")


async def _users(world):
    return await topic(world, "users")


async def _users_proof(world, found):
    said = await sh(world.m, "getent passwd | awk -F: '$3>=1000 && $3<60000{print $1}'; getent group sudo | cut -d: -f4")
    lines = said.split()
    keep(world, "proof.json", {"the app": found, "getent": said})
    assert [row["name"] for row in found["rows"]] == lines[:-1]
    assert {row["name"] for row in found["rows"] if row["admin"]} == set(lines[-1].split(",")) & set(lines[:-1])


# --- the PIN and the lock

async def _lock(world):
    await act(world, "auth.lock")
    try:
        await act(world, "vpc.devices.rename", {"device": mine(world), "label": "locked"})
    except Refused as error:
        return error.code
    raise AssertionError("a locked device may still change things")


async def _lock_proof(world, code):
    keep(world, "proof.json", {"then": code, "log": await logged(world, "auth.lock")})


async def _unlock(world):
    await world.d.unlock(world.s.who["pin"])


async def _signout(world):
    await act(world, "auth.signout")


async def _signout_proof(world, _):
    async def gone():
        return mine(world) not in (await stored(world, "devices"))["devices"]
    await until("the device is off the list", gone, 30, 1)
    keep(world, "proof.json", {"device": mine(world), "log": await logged(world, "auth.signout")})


async def _anew(world) -> None:
    """vpc-root was started again: the socket anew, signed in and not unlocked."""
    async def back():
        try:
            if world.d.ws and not world.d.ws.closed:
                await world.d.ws.close()
            world.d.seen.clear()
            await world.d.connect()
            await world.d.auth()
            return True
        except Exception:                                   # the link of the door is not there yet
            return None
    await until("the page comes back", back, 90, 2)


async def _pin_hash(world) -> str:
    return (await stored(world, "pin"))["hash"]


async def _pin_set(world):
    await sh(world.m, "systemctl stop vpc-root; rm /var/lib/vpc/pin.json")
    await with_state(world, "state", "d['pin_known']=False")
    await _anew(world)
    new = f"{secrets.randbelow(10**8):08d}7"
    await secret_act(world, "auth.pin.set", {}, new_pin=new)
    return new


async def _pin_set_proof(world, new):
    said = await told(world.m, "vpc status", "PIN: +set")
    await world.d.unlock(new)
    keep(world, "proof.json", {"status": said, "hash is there": bool(await _pin_hash(world))})


async def _pin_change(world):
    before, new = await _pin_hash(world), f"{secrets.randbelow(10**8):08d}7"
    await secret_act(world, "auth.pin.change", {}, new_pin=new)
    return before, new


async def _pin_change_proof(world, found):
    before, new = found
    try:
        await world.d.unlock(world.s.who["pin"])
    except Refused as error:
        old = error.code
    else:
        raise AssertionError("the old PIN still unlocks")
    await world.d.unlock(new)
    assert await _pin_hash(world) != before
    keep(world, "proof.json", {"old PIN": old, "new PIN": "unlocks"})


async def _bio(world):
    await with_state(world, "devices", f"d['devices']['{mine(world)}']['bio']={{'since':d['t'],'hashes':['00']}}")
    await again(world)
    assert (await stored(world, "devices"))["devices"][mine(world)]["bio"]
    await act(world, "auth.bio.remove")


async def _bio_proof(world, _):
    found = (await stored(world, "devices"))["devices"][mine(world)]
    keep(world, "device.json", {k: found[k] for k in ("id", "label", "bio")})
    assert not found["bio"]


CASES = {
    "user.add": Case(_add, _add_proof, _gone), "user.delete": Case(_delete, _delete_proof, _gone),
    "user.admin": Case(_admin, _admin_proof, _gone), "user.password": Case(_password, _password_proof, _gone),
    "topic.users": Case(_users, _users_proof),
    "auth.lock": Case(_lock, _lock_proof, _unlock), "auth.signout": Case(_signout, _signout_proof, breaks=True),
    "auth.pin.set": Case(_pin_set, _pin_set_proof, breaks=True),
    "auth.pin.change": Case(_pin_change, _pin_change_proof, breaks=True),
    "auth.bio.remove": Case(_bio, _bio_proof),
}
