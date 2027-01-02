"""Joining over the link (contracts 27.5): the new PC asks every 10 s until the inviting one has answered; the
inviting one hands the message to vpc-root and sends back what it says. The agents only carry."""
import asyncio
import json
import logging

import aiohttp
from aiohttp import WSMsgType

from ..common.protocol import VpcError
from . import peerwire

log = logging.getLogger("vpc.agent")
EVERY = 10


async def resume(links) -> None:
    """vpc-root says `join` once: a joining that a restart of this agent broke off goes on from here."""
    while True:
        try:
            state = await links.app.root.call("peer_state")
            break
        except VpcError as error:
            if error.code != "failed":          # not only away for a moment: nothing to wait for
                log.info("no state of a joining (%s)", error.code)
                return
            await links.app.clock.sleep(EVERY)
    if joining := isinstance(state, dict) and state.get("joining"):
        for peer in links.listed():
            if peer.name == joining["name"]:
                links.join(peer.host)


async def run(links, host: str) -> None:
    """Until vpc-root says that this PC is no longer joining `host`."""
    while True:
        try:
            if not links.app.off and await _once(links, host):
                return
        except (aiohttp.ClientError, OSError, ValueError, KeyError, TypeError, asyncio.TimeoutError, VpcError) as error:
            log.info("%s was not reached to join (%s)", host, type(error).__name__)
        await links.app.clock.sleep(EVERY)


async def _once(links, host: str) -> bool:
    root = links.app.root
    try:
        begun = await root.call("peer_join_begin", host=host)      # an invitation, or a move (27.5)
    except VpcError as error:
        if error.code == "not_found":
            return True
        raise
    ws = await links.open(host)
    try:
        await ws.send_str(json.dumps(begun["message"]))
        reply = await ws.receive(timeout=peerwire.FIRST)
        if reply.type != WSMsgType.TEXT:
            return False
        done = await root.call("peer_join_end", message=peerwire.read(reply.data, peerwire.FIRST_MOST), host=host)
    finally:
        await ws.close()
    if done.get("peer"):
        links.reload()
        links.redial()          # the calls of before were turned away: the other PC did not know this one yet
        return True
    return False


async def answer(links, ws, message: dict, addr: str) -> None:
    """At the inviting PC: one message in, one out."""
    said = (await links.app.root.call("peer_join", message=message, addr=addr[:64]))["message"]
    await ws.send_str(json.dumps(said))
    if said.get("t") == "join_ok":
        links.redial()          # a PC that was set up anew: this one has called it in vain all the time it was gone
    now, seen = links.app.clock.mono(), links.refused
    # anybody can send a `join` for ever: as many lines in an hour as for refused logins
    if said.get("t") == "join_no" and (len(seen) < seen.maxlen or now - seen[0] > 3600):
        seen.append(now)
        try:
            await links.app.root.call("log", ev="join_try", detail={"code": str(said.get("code"))})
        except VpcError as error:
            log.error("no audit line for join_try (%s)", error.code)
