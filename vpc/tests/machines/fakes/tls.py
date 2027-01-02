"""TLS in front of a stand-in that speaks plain HTTP on 127.0.0.1: the bytes go through unchanged, both ways."""
import asyncio
import contextlib
import ssl
from pathlib import Path


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    with contextlib.suppress(ConnectionError, ssl.SSLError):
        while data := await reader.read(1 << 16):
            writer.write(data)
            await writer.drain()
    writer.close()


class Relay:
    def __init__(self, to: int, cert: Path, key: Path):
        self.to, self.port, self.server, self.open = to, 0, None, set()
        self.context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        self.context.load_cert_chain(cert, key)

    async def __aenter__(self) -> "Relay":
        self.server = await asyncio.start_server(self._serve, "127.0.0.1", 0, ssl=self.context)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def _serve(self, reader, writer) -> None:
        self.open.add(writer)
        try:
            inner_reader, inner_writer = await asyncio.open_connection("127.0.0.1", self.to)
            self.open.add(inner_writer)
            await asyncio.gather(_pipe(reader, inner_writer), _pipe(inner_reader, writer))
            self.open.discard(inner_writer)
        except ConnectionError:
            writer.close()
        finally:
            self.open.discard(writer)

    async def __aexit__(self, *_) -> None:
        self.server.close()
        for writer in list(self.open):
            writer.close()
        await asyncio.sleep(0)
