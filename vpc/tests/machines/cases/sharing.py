"""The rows of the web login, the other PCs, the bot and the files of the chat (contracts 10.3, 22.5, 25, 27). What the
PC says (`vpc status`, the files of vpc-root and /etc/vpc, its log) and what the stand-in for Telegram was asked are the
proof."""
import json
import secrets

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from vpc.common.protocol import b64u
from vpc.tests.machines.case import Case, keep, sh
from vpc.tests.machines.cases.overview import act, again, secret_act, told, topic
from vpc.tests.machines.cases.users import logged, stored, with_state

_STATUS = "vpc status"
_PEER = "ghost.machines.internal"
_PCS = "python3 -c 'import json; print(json.load(open(\"/etc/vpc/pcs.json\"))[\"peers\"])'"


def _point() -> str:
    """A public key that is one, of nobody."""
    key = ec.generate_private_key(ec.SECP256R1()).public_key()
    return b64u(key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))


# --- the web login

async def _login(world) -> dict:
    return await stored(world, "login")


async def _set_login(world) -> None:
    await secret_act(world, "vpc.login.set", {}, {"user": "vpctest", "password": secrets.token_urlsafe(18)})


async def _get(world):
    return await act(world, "vpc.login.get")


async def _get_proof(world, found):
    said = await told(world.m, _STATUS, "web login: +not set")
    keep(world, "proof.json", {"the app": found, "status": said})
    assert found["set"] is False and found["control"] == "phone"


async def _set(world):
    await _set_login(world)


async def _set_proof(world, _):
    said = await told(world.m, _STATUS, "web login: +set")
    keep(world, "proof.json", {"status": said, "user": (await _login(world))["user"]})
    assert (await act(world, "vpc.login.get"))["set"] is True


async def _off(world):
    await _set_login(world)
    await act(world, "vpc.login.off")


async def _off_proof(world, _):
    keep(world, "status.txt", await told(world.m, _STATUS, "web login: +off"))


async def _control(world):
    await act(world, "vpc.login.control", {"way": "pin"})


async def _control_proof(world, _):
    assert (await _login(world))["control"] == "pin"
    keep(world, "proof.json", {"the app": await act(world, "vpc.login.get")})
    await act(world, "vpc.login.control", {"way": "phone"})


async def _trust(world):
    key = _point()
    await act(world, "vpc.login.trust", {"host": _PEER, "key": key, "on": True})
    return key


async def _trust_proof(world, key):
    trusts = (await _login(world))["trusts"]
    keep(world, "trusts.json", trusts)
    assert trusts["host"] == _PEER and trusts["key"] == key
    await act(world, "vpc.login.trust", {"host": _PEER, "key": key, "on": False})
    assert not (await _login(world)).get("trusts")


async def _show(world):
    await act(world, "vpc.login.show", {"host": _PEER, "root_pub": _point()})


async def _show_proof(world, _):
    shows = (await _login(world))["shows"]
    keep(world, "shows.json", shows)
    assert list(shows) == [_PEER]
    await act(world, "vpc.login.show", {"host": _PEER})
    assert not (await _login(world))["shows"]


async def _allow(world):
    return await act(world, "vpc.login.allow")


async def _allow_proof(world, found):
    keep(world, "proof.json", {"the app": found, "log": await logged(world, "vpc.login.allow")})
    assert found


# --- the other PCs

async def _peer(world) -> None:
    """A PC on the list that nobody answers for: its word "only you use it" waits for him."""
    entry = {"name": "ghostpc", "host": _PEER, "shared": True, "system": "linux", "page": "none", "since": 1,
             "root_pub": _point(), "claims_alone": "asked"}
    await with_state(world, "peers", f"d={json.dumps({_PEER: entry})!r}; d=json.loads(d)")
    await again(world)


async def _invite(world):
    return await secret_act(world, "vpc.pc.invite", {"bot": False, "login": False})


async def _invite_proof(world, reply):
    invite = (await stored(world, "state"))["invite"]
    keep(world, "proof.json", {"until": reply["until"], "on disk": sorted(invite)})
    assert reply["line"] and invite
    await act(world, "vpc.pc.uninvite")


async def _uninvite(world):
    await secret_act(world, "vpc.pc.invite", {"bot": False, "login": False})
    assert (await stored(world, "state"))["invite"]
    await act(world, "vpc.pc.uninvite")


async def _uninvite_proof(world, _):
    found = (await stored(world, "state"))["invite"]
    keep(world, "invite.json", found)
    assert not found


async def _forget(world):
    await _peer(world)
    assert _PEER in await stored(world, "peers")     # written by hand: pcs.json is made anew at the next change only
    await act(world, "vpc.pc.forget", {"host": _PEER})


async def _forget_proof(world, _):
    said = await told(world.m, _PCS, r"^\[\]")
    keep(world, "proof.json", {"peers": said, "log": await logged(world, "vpc.pc.forget")})
    assert _PEER not in await stored(world, "peers")


async def _alone(world):
    await _peer(world)
    await act(world, "vpc.pc.alone", {"host": _PEER, "yes": True})


async def _alone_proof(world, _):
    entry = (await stored(world, "peers"))[_PEER]
    keep(world, "peer.json", entry)
    assert entry["shared"] is False and not entry.get("claims_alone")
    await act(world, "vpc.pc.forget", {"host": _PEER})


async def _topic(world):
    return await topic(world, "pcs")


async def _topic_proof(world, found):
    me = await sh(world.m, "python3 -c 'import json; d=json.load(open(\"/etc/vpc/page.json\")); print(d)'")
    peers = await sh(world.m, _PCS)
    keep(world, "proof.json", {"the app": found, "page.json": me, "peers": peers})
    assert found["me"]["name"] == "benchbox" and found["me"]["host"] == world.s.who["host"]
    assert found["peers"] == [] and peers.strip() == "[]"


# --- the bot and the files of the chat

_BOTS = "python3 -c 'import json; print(json.load(open(\"/etc/vpc/root.json\"))[\"bot_ids\"])'"


async def _check(world):
    since = len(world.s.telegram.asked)
    had = json.loads(await sh(world.m, _BOTS))
    return since, had, await secret_act(world, "vpc.bot.check", {}, {"token": world.s.who["token"]})


async def _check_proof(world, found):
    since, had, answer = found
    methods = [method for _, method, _ in world.s.telegram.asked[since:]]
    keep(world, "proof.json", {"the app": answer, "Telegram was asked": methods, "bots of root.json": had})
    # "the same bot" is what root.json says of the id that getMe answers
    assert answer["same"] is (answer["id"] in had) and answer["started"] and "getme" in methods


_BOT = "systemctl show -p ActiveEnterTimestampMonotonic --value claude-rc-bot; systemctl is-active claude-rc-bot"


async def _set_bot(world):
    before = await sh(world.m, _BOT)
    answer = await secret_act(world, "vpc.bot.set", {}, {"token": world.s.who["token"]})
    return before, answer


async def _set_bot_proof(world, found):
    before, answer = found
    after = await told(world.m, _BOT, "active")
    keep(world, "proof.json", {"the app": answer, "started before": before, "started after": after})
    assert answer["username"] == "fake_bot" and after.split()[0] != before.split()[0]
    assert int(world.s.who["token"].split(":")[0]) in json.loads(await sh(world.m, _BOTS))      # getMe's id


async def _chat(world):
    return await act(world, "vpc.chat.files", {"minutes": 5})


async def _chat_proof(world, found):
    keep(world, "proof.json", {"until": found["until"], "log": await logged(world, "vpc.chat.files")})
    assert found["until"] > 0
    await act(world, "vpc.chat.close")


async def _close(world):
    await act(world, "vpc.chat.files", {"minutes": 5})
    return await act(world, "vpc.chat.close")


async def _close_proof(world, found):
    keep(world, "proof.json", {"until": found["until"], "log": await logged(world, "vpc.chat.close")})
    assert found["until"] is None


CASES = {
    "vpc.login.get": Case(_get, _get_proof), "vpc.login.set": Case(_set, _set_proof, breaks=True),
    "vpc.login.off": Case(_off, _off_proof, breaks=True), "vpc.login.control": Case(_control, _control_proof),
    "vpc.login.trust": Case(_trust, _trust_proof), "vpc.login.show": Case(_show, _show_proof),
    "vpc.login.allow": Case(_allow, _allow_proof),
    "vpc.pc.invite": Case(_invite, _invite_proof), "vpc.pc.uninvite": Case(_uninvite, _uninvite_proof),
    "vpc.pc.forget": Case(_forget, _forget_proof, breaks=True), "vpc.pc.alone": Case(_alone, _alone_proof, breaks=True),
    "topic.pcs": Case(_topic, _topic_proof),
    "vpc.bot.check": Case(_check, _check_proof), "vpc.bot.set": Case(_set_bot, _set_bot_proof, breaks=True),
    "vpc.chat.files": Case(_chat, _chat_proof), "vpc.chat.close": Case(_close, _close_proof),
}
