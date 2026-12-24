"""PUT /up/<token> (contracts 15, 22.6). With `sum` the PC compares what lies on its disk before the file gets its name,
so one that arrived damaged never takes the place of another."""

import asyncio
import os

from aiohttp import web

from ..common.files import Upload
from ..common.protocol import VpcError
from .dispatch import Dispatch
from .env import finished, in_thread
from .roottransfer import send_on
from .transferbook import drop_part, id_of
from .transfersum import SHAPE, Sum

STALL = 60  # seconds without a byte
LATER = "later"  # the page is still counting: the file waits whole, but without its name
PATIENCE = 60  # seconds for the rest of a sum in one request; then the page asks again
SUMS = 32  # that are kept for uploads which may go on


async def pieces(request):
    """The body as it comes. It simply ends when the browser is cut off or falls silent."""
    while True:
        try:
            data = await asyncio.wait_for(request.content.readany(), STALL)
        except (asyncio.TimeoutError, web.RequestPayloadError, ConnectionError):
            return
        if not data:
            return
        yield data


def damaged() -> VpcError:
    return VpcError("failed", "What has arrived is not what was sent. It was thrown away.", {"reason": "sum"})


def asked(request) -> tuple[int, str | None]:
    """(X-Offset, sum) of the request."""
    offset, want = request.headers.get("X-Offset", ""), request.query.get("sum")
    if not (offset.isascii() and offset.isdecimal() and len(offset) <= 18):
        raise VpcError("bad_args", "X-Offset is missing.")
    if want not in (None, LATER) and not SHAPE.fullmatch(want):
        raise VpcError("bad_args", "That is no sum.")
    return int(offset), want


class Up:
    def __init__(self, transfers, request, token):
        self.transfers, self.app, self.book, self.request, self.token = (
            transfers,
            transfers.app,
            transfers.book,
            request,
            token,
        )
        self.row: dict | None = None

    async def run(self) -> dict:
        """What the page hears: {"saved"} or {"offset"}. A refusal is raised."""
        try:
            offset, want = asked(self.request)
            answer = await (self._root(offset, want) if self.token.root else self._save(offset, want))
        except (VpcError, OSError, ValueError) as error:
            known = error if isinstance(error, VpcError) else VpcError("failed", "")
            self._ended("failed", known.extra.get("reason") or known.code)
            raise
        except asyncio.CancelledError:
            self._ended("waiting")
            raise
        if "saved" in answer:
            self._ended("done")
            if not self.token.root:  # of root vpc-root writes the line itself
                await self.token.ctx.root.log("use", Dispatch.detail(self.token.ctx))
        else:
            self._ended("waiting")
        return answer

    def _ended(self, state: str, code: str | None = None) -> None:
        if not self.row or self.row["state"] != "running":  # he may have stopped it
            return
        if self.token.copy:
            self.transfers.copied.ended(self.row, self.token, state)
        else:
            self.book.end(self.row, state, code)

    # as the user

    async def _save(self, offset: int, want: str | None) -> dict:
        opening = asyncio.ensure_future(asyncio.to_thread(Upload, *self.token.file))
        try:
            part = await finished(opening)
        except asyncio.CancelledError:
            if not opening.exception():
                opening.result().close()  # else its lock would stay
            raise
        folder, place = os.path.dirname(part.path), os.path.join(os.path.dirname(part.path), part.part)
        try:
            total, key = self._sum(part)
            if self.token.copy:
                self.row = self.transfers.copied.begin(self.token, part, folder)
            else:
                self.row = self.book.begin(
                    id_of(folder, part.name, *self.token.file[2:4]),
                    "up",
                    part.name,
                    folder,
                    part.size,
                    device=self.token.label,
                    done=part.offset,
                )
            self.token.row = self.row
            self.row["parts"] = [one for one in self.row["parts"] if one != place] + [place]
            if offset != part.offset:
                return {"offset": part.offset}

            def take(data: bytes) -> None:
                part.write(data)
                if want:  # along the way, so that nobody waits at the end; what lies on the disk counts
                    total.read(part.fd, part.offset, 0.05)

            def forget() -> None:
                self.transfers.sums.pop(key, None)
                self.row["parts"] = [one for one in self.row["parts"] if one != place]

            async for data in pieces(self.request):
                await in_thread(take, data)
                self._move(part.offset)
            if part.offset == part.size and want:
                if want == LATER or not await in_thread(total.read, part.fd, part.size, PATIENCE):
                    return {"offset": part.size}
                if total.hex() != want:
                    forget()
                    await in_thread(drop_part, place)
                    raise damaged()
            answer = await in_thread(part.finish)
            if "saved" in answer:
                forget()
            return answer
        finally:
            part.close()  # what has come stays, and the next try goes on there

    def _move(self, done: int) -> None:
        if self.token.copy:
            self.transfers.copied.move(self.row, self.token, done)
        else:
            self.book.move(self.row, done)

    def _sum(self, part: Upload) -> tuple[Sum, tuple]:
        """What an earlier try has counted of this very part file is still true: only we write into it."""
        sums, found = self.transfers.sums, os.fstat(part.fd)
        key = (found.st_dev, found.st_ino, part.part)
        total = sums.pop(key, None)
        if total is None or total.at > part.offset:
            total = Sum()
        sums[key] = total
        while len(sums) > SUMS:
            del sums[next(iter(sums))]
        return total, key

    # as root: vpc-root writes, and does not know sums. The agent counts what it hands on, and holds the last piece back
    # until it fits; a file of which a part came in an earlier request cannot be compared, and the answer says so.

    async def _root(self, offset: int, want: str | None) -> dict:
        folder, name, whole, _ = about = tuple(self.token.about.values())
        self.row = self.token.row = self.book.begin(
            id_of(*about), "up", name, folder, whole, device=self.token.label, done=offset, root=True
        )
        total = Sum()

        async def passing():
            held = b""
            async for data in pieces(self.request):
                if held:
                    yield held
                total.add(data)
                held = data
                self.book.move(self.row, offset + total.at)
            if held:
                if want and want != LATER and offset == 0 and total.at == whole and total.hex() != want:
                    raise damaged()
                yield held

        answer = await send_on(self.app.root, self.token, offset, passing())
        if "saved" in answer:
            self.row["checked"] = bool(want and want != LATER and offset == 0 and total.at == whole)
            if want:
                answer["checked"] = self.row["checked"]
        return answer


def refusal(error: VpcError) -> web.Response:
    status = 422 if error.extra.get("reason") == "sum" else 400
    return web.json_response({"ok": False, "code": error.code, "msg": error.msg, "extra": error.extra}, status=status)
