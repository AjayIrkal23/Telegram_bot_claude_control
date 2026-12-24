"""A root terminal on /ws/term (contracts 8, 13): the agent only carries the frames between the browser and vpc-root,
`[u8 type][u32 BE length][payload]` there, binary and text messages here."""
import asyncio
import json
import struct

from aiohttp import WSMsgType

FRAME = 4 * 1024 * 1024
BYTES, JSON = 0, 1
ATTACH = "vpc-root's ticket"            # the parameter of our ticket that no area's own can have by accident


async def carry(ctx, ws, params: dict) -> None:
    data, reader, writer = await ctx.app.root.open("term_attach", sid=ctx.sid, attach=params[ATTACH],
                                                   cols=params["cols"], rows=params["rows"])
    try:
        known = data if isinstance(data, dict) else {}
        await ws.send_str(json.dumps({"t": "ok", "id": params["id"], "title": "", "root": True} | known))
        up = asyncio.ensure_future(_up(ws, writer))
        down = asyncio.ensure_future(_down(reader, ws))
        try:
            await asyncio.wait({up, down}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for way in (up, down):
                way.cancel()
            await asyncio.gather(up, down, return_exceptions=True)
    finally:
        writer.close()


async def _up(ws, writer: asyncio.StreamWriter) -> None:
    async for message in ws:
        if message.type == WSMsgType.BINARY:
            kind, payload = BYTES, message.data
        elif message.type == WSMsgType.TEXT:
            kind, payload = JSON, message.data.encode()
        else:
            return
        writer.write(struct.pack(">BI", kind, len(payload)) + payload)
        await writer.drain()


async def _down(reader: asyncio.StreamReader, ws) -> None:
    try:
        while True:
            kind, length = struct.unpack(">BI", await reader.readexactly(5))
            if length > FRAME:
                return
            payload = await reader.readexactly(length)
            if kind == BYTES:
                await ws.send_bytes(payload)
            elif kind == JSON:
                await ws.send_str(payload.decode("utf-8", "replace"))
    except asyncio.IncompleteReadError:         # vpc-root has closed: the terminal or the unlock ended
        return
