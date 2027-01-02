"""Two real PCs for net/real*.test.ts: the front, a door, vpc-agent and vpc-root of each (vpc/tests/e2e), in test mode and in
folders of their own. It also carries the sockets of the page to the front, because jsdom cannot take the test certificate.
One JSON line when everything is up, then one JSON line per order of stdin and per news of a socket. It ends, and takes
everything with it, when stdin closes."""
import asyncio
import json
import ssl
import sys
import time
from pathlib import Path

import aiohttp

VPC = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(VPC / "tests" / "e2e"), str(VPC.parent)]
from client import MERCY, _Here  # noqa: E402
from stack import PIN, Stack  # noqa: E402


def say(**message) -> None:
    print(json.dumps(message), flush=True)


async def hear(number: int, ws: aiohttp.ClientWebSocketResponse) -> None:
    async for message in ws:
        if message.type == aiohttp.WSMsgType.TEXT:
            say(sock=number, data=message.data)
    say(sock=number, closed=ws.close_code or 1006)


async def serve(stack: Stack) -> None:
    trust = ssl.create_default_context(cafile=str(stack.dir / "pc.pem"))
    sockets: dict[int, aiohttp.ClientWebSocketResponse] = {}
    hearing = set()
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=trust, resolver=_Here(), force_close=True)) as http:
        say(pin=PIN, init_data=stack.telegram.init_data(time.time()))
        while line := await asyncio.to_thread(sys.stdin.readline):
            order = json.loads(line)
            number = order.get("sock")
            if "open" in order:
                try:
                    sockets[number] = await http.ws_connect(f"https://{order['open']}:{stack.port}/ws/rpc",
                                                            headers={"Origin": MERCY})
                except (aiohttp.ClientError, OSError):                  # the PC is off, or its door
                    say(sock=number, closed=1006)
                    continue
                say(sock=number, opened=True)
                hearing.add(asyncio.create_task(hear(number, sockets[number])))
            elif "send" in order and number in sockets:
                try:
                    await sockets[number].send_str(order["send"])
                except (aiohttp.ClientError, OSError):
                    pass                                                # its end is said by `hear`
            elif "close" in order and number in sockets:
                await sockets.pop(number).close()
            elif "admin" in order:
                if order["admin"] == "logs":
                    say(data=stack.logs())
                    continue
                try:
                    pc = stack.pcs[order.get("pc") or "mercy"]
                    say(data=await asyncio.to_thread(pc.admin, order["admin"], **order.get("args", {})))
                except (OSError, RuntimeError) as error:
                    say(error=str(error))
        for ws in sockets.values():
            await ws.close()


def main() -> None:
    with Stack() as stack:
        asyncio.run(serve(stack))


if __name__ == "__main__":
    main()
