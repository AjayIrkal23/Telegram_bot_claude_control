"""The plain HTTP under `faketelegram.py`: requests of python-telegram-bot and of urllib come in, JSON answers with a `Date` go out."""
from __future__ import annotations

import asyncio
import json
import time
from email.parser import BytesParser
from email.utils import formatdate
from urllib.parse import parse_qs, urlsplit


class Refuse(Exception):
    def __init__(self, code: int, text: str):
        super().__init__(text)
        self.code = code


def _value(text: str):
    return json.loads(text) if text[:1] in ("{", "[") else text


def _args(body: bytes, kind: str) -> dict:
    if kind.startswith("multipart/"):
        parts = BytesParser().parsebytes(b"Content-Type: " + kind.encode() + b"\r\n\r\n" + body).get_payload()
        return {p.get_param("name", header="content-disposition"):
                p.get_payload(decode=True) if p.get_filename() else _value(p.get_payload(decode=True).decode()) for p in parts}
    text = body.decode()
    return json.loads(text) if text.startswith("{") else {k: _value(v[0]) for k, v in parse_qs(text, keep_blank_values=True).items()}


async def serve(fake, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """One connection, for as many requests as come over it. `fake` is the FakeTelegram."""
    fake.writers.add(writer)
    try:
        while True:
            first, *lines = (await reader.readuntil(b"\r\n\r\n")).decode().split("\r\n")
            head = {name.lower(): value.strip() for name, _, value in (line.partition(":") for line in lines if line)}
            body = await reader.readexactly(int(head.get("content-length", 0)))
            path = urlsplit(first.split()[1]).path.strip("/").split("/")
            args, method = _args(body, head.get("content-type", "")), path[-1].lower()
            if fake.silent and path[0] != "control":
                fake.held.append(writer)
                await reader.read()
                return
            lose = method in fake.lost and fake.lost.remove(method) is None
            try:
                if path[0] == "file":       # a download, /file/bot<token>/documents/<file_id>: the bytes themselves
                    status, text = (200, fake.files[path[-1]]) if path[-1] in fake.files else (404, b"")
                else:
                    result = fake.control(method, args) if path[0] == "control" else await fake.answer(path[0][3:], method, args, reader)
                    status, text = 200, json.dumps({"ok": True, "result": result}).encode()
            except Refuse as e:
                status, text = e.code, json.dumps({"ok": False, "error_code": e.code, "description": str(e)}).encode()
            if lose or reader.at_eof():
                return                      # it was done, and the answer is never seen
            date = formatdate(time.time() + fake.skew, usegmt=True)
            writer.write(f"HTTP/1.1 {status} x\r\nContent-Type: application/json\r\nDate: {date}\r\nContent-Length: {len(text)}"
                         f"\r\n\r\n".encode() + text)
            await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionError):
        pass
    finally:
        fake.writers.discard(writer)
        writer.close()
