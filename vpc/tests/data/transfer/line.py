"""The way from one PC to another for the tests: a TLS server with a certificate of its own in place of front and door,
which hands everything to the agent of the other PC. A test can break it, spoil bytes, or let it answer by itself."""

import asyncio
import datetime
import ssl
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def certificate(folder: Path, host: str) -> Path:
    """A certificate for `host` that signs itself, with its key in the same file."""
    key = ec.generate_private_key(ec.SECP256R1(), default_backend())
    name, now = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)]), datetime.datetime(2025, 1, 1)
    made = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + datetime.timedelta(days=7300))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(key, hashes.SHA256(), default_backend())
    )
    path = folder / f"{host}.pem"
    path.write_bytes(
        made.public_bytes(serialization.Encoding.PEM)
        + key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    return path


class Line:
    def __init__(self, cert: Path, target: str):
        self.cert, self.target = cert, target  # target: the socket of the other PC's agent
        self.breaks: list[int] = []  # after so many bytes of a request the line breaks, one for each
        self.spoil: list[int] = []  # in which byte of a request one bit turns over
        self.lost = 0  # so many answers "saved" do not get through: the line breaks in their place
        self.answer: bytes | None = None  # what it says by itself, in place of the other PC
        self.heard: list[bytes] = []  # the first lines of what came, in full
        self.slow = 0.0  # seconds for each piece
        self.after: tuple | None = None  # (bytes of a request, what happens then, once)
        self.open: set = set()

    async def start(self, port: int = 0) -> "Line":
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.cert)
        self.server = await asyncio.start_server(self._visitor, "127.0.0.1", port, ssl=context)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def stop(self) -> None:
        self.server.close()
        for writer in list(self.open):
            writer.transport.abort()
        await asyncio.sleep(0)

    async def _visitor(self, reader, writer) -> None:
        self.open.add(writer)
        there = None
        try:
            first = await reader.readuntil(b"\r\n\r\n")
            self.heard.append(first)
            if self.answer is not None:
                writer.write(self.answer)
                await writer.drain()
                return
            back, there = await asyncio.open_unix_connection(self.target)
            there.write(
                first[:-2] + b"Connection: close\r\n\r\n"
            )  # one request for each connection, so that a test can count
            await asyncio.gather(self._there(reader, there, writer), self._back(back, writer))
        except (OSError, asyncio.IncompleteReadError, AttributeError):
            # AttributeError: Python 3.10 reads on from a connection that was cut. There close() alone also waits for ever
            # when the other side is still sending, and the sender would hear of the end only after its own time.
            await asyncio.sleep(0.05)  # an answer may be on its way back
            writer.transport.abort()
        finally:
            self.open.discard(writer)
            for one in (writer, there):
                if one:
                    one.close()

    async def _there(self, reader, there, writer) -> None:
        cut, spoil, passed = self.breaks.pop(0) if self.breaks else None, self.spoil.pop(0) if self.spoil else None, 0
        while data := await reader.read(65536):
            if self.slow:
                await asyncio.sleep(self.slow)
            if self.after and passed >= self.after[0]:
                (_, happens), self.after = self.after, None
                happens()
            if spoil is not None and passed <= spoil < passed + len(data):
                at = spoil - passed
                data = data[:at] + bytes([data[at] ^ 1]) + data[at + 1 :]
            if cut is not None and passed + len(data) >= cut:
                there.write(data[: cut - passed])
                await there.drain()
                await asyncio.sleep(0.05)
                writer.transport.abort()
                raise ConnectionResetError
            passed += len(data)
            there.write(data)
            await there.drain()
        there.close()

    async def _back(self, back, writer) -> None:
        while data := await back.read(65536):
            if self.lost and b'"saved"' in data:
                self.lost -= 1
                raise ConnectionResetError
            writer.write(data)
            await writer.drain()
        writer.close()
