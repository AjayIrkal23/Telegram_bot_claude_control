"""Files of root over HTTP: the agent carries the bytes between the browser and vpc-root's `stream` (contracts 8)."""
import asyncio
import json

from ..common.protocol import VpcError

PIECE = 256 * 1024
ANSWER = 120                            # seconds for vpc-root to finish a file


async def receive(root, token) -> tuple:
    """A download -> (size or None, writer, connection). The connection to vpc-root is already open when this returns;
    the writer closes it, and whoever never calls the writer does."""
    data, reader, stream = await root.open("stream", sid=token.ctx.sid, token=token.root)
    size = data.get("size")

    async def writer(write) -> None:
        try:
            if size is None:
                await _unpack(reader, write)
            else:                               # whoever called compares what has come with the size
                while piece := await reader.read(PIECE):
                    await write(piece)
        finally:
            stream.close()
    return size, writer, stream


async def _unpack(reader: asyncio.StreamReader, write) -> None:
    """A zip has no size, so its pieces come behind their length, and one of length 0 says that it is whole."""
    try:
        while left := int.from_bytes(await reader.readexactly(4), "big"):
            while left:
                piece = await reader.readexactly(min(left, PIECE))
                await write(piece)
                left -= len(piece)
    except asyncio.IncompleteReadError:
        raise VpcError("failed", "The download was cut.") from None


async def drop(app, sid: str | None, about: dict | None) -> None:
    """He stopped an upload as root: only vpc-root can delete its part. One that it keeps goes after a day."""
    if about:
        try:
            await app.root.call("upload_drop", sid=sid, about=about)
        except VpcError as error:
            app.log.warning("a part of an upload as root stays (%s)", error.code)


async def send_on(root, token, offset: int, pieces, sum: str | None = None) -> dict:
    """An upload -> what vpc-root says at the end: {"saved"}, {"offset"} or its error. `sum`: it compares what lies on
    its disk with it before the file gets its name."""
    more = {"sum": sum} if sum else {}
    data, reader, stream = await root.open("stream", sid=token.ctx.sid, token=token.root, **more)
    end = None
    try:
        if data.get("offset") != offset:
            return {"offset": data.get("offset")}
        end = asyncio.ensure_future(reader.readline())
        try:
            async for piece in pieces:
                if end.done():                  # it stops in the middle: the disk is full, or the unlock has ended
                    break
                stream.write(piece)
                await stream.drain()
            if not end.done():
                stream.write_eof()
        except OSError:                         # it closed its side, and has said why before
            pass
        try:
            line = await asyncio.wait_for(end, ANSWER)
            answer = json.loads(line)
        except (OSError, ValueError, asyncio.TimeoutError):
            raise VpcError("failed", "The root service did not say whether the file is saved.") from None
        if not answer.get("ok"):
            raise VpcError(str(answer.get("code") or "failed"), str(answer.get("msg") or ""), answer.get("extra"))
        return answer["data"]
    finally:
        if end:
            end.cancel()
        stream.close()
