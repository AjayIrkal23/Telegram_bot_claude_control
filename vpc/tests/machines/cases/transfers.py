"""The rows of files on their way (contracts 15, 22): the body over HTTP as the page sends it, a cut line, a full disk,
the idle lock, Lock and Stop as root, downloads, and files both ways through the chat of the stand-ins. `sha256sum` and
`ls` in the machine are the proof."""
import asyncio
import hashlib
import io
import json
import os
import shlex
import zipfile

from vpc.common.files.checksum import Sum
from vpc.tests.data.transfer import chat
from vpc.tests.data.transfer.onmachine import MINE, ROOTS, does, fixture, fresh
from vpc.tests.machines.case import Case, keep, sh, until
from vpc.tests.machines.cases.overview import act, again, topic
from vpc.tests.machines.device import Refused
from vpc.tests.machines.machine import USER

PIECE, MTIME = 256 * 1024, 1_750_000_000_000
FULL, IDLE_MINUTES = "/mnt/vpc-full", ("import json,sys\npath='/etc/vpc/root.json'\ndata=json.load(open(path))\n"
                                      "data.setdefault('switches',{})['idle_minutes']=int(sys.argv[1])\n"
                                      "json.dump(data,open(path,'w'))")


def total(data: bytes) -> str:
    made = Sum()
    made.add(data)
    return made.hex()


async def address(world, side, folder: str, name: str, data: bytes) -> dict:
    return await does(world, side, "upload", {"dir": folder, "name": name, "size": len(data), "mtime": MTIME,
                                              "overwrite": False})


async def body(data: bytes, pause: float = 0):
    """Chunked, so that a body that ends early is a line that broke, not a fault of the client."""
    for start in range(0, len(data), PIECE):
        yield data[start:start + PIECE]
        if pause:
            await asyncio.sleep(pause)


async def put(world, url: str, data: bytes, offset: int = 0, sum: str | None = None, pause: float = 0) -> dict:
    """As the page's PUT: what the PC says, with the status."""
    async with world.d.http.put(world.d.url(url), data=body(data, pause), params={"sum": sum} if sum else {},
                                headers={"Origin": world.d.origin, "X-Offset": str(offset)}) as answer:
        text = await answer.text()
    try:
        return {"status": answer.status, **json.loads(text)}
    except ValueError:
        return {"status": answer.status, "text": text[:200]}


async def digest(world, path: str, user: str) -> tuple[str, str]:
    """(sha256, owner) as the machine says."""
    said = await sh(world.m, f"sha256sum {shlex.quote(path)} && stat -c %U {shlex.quote(path)}", user)
    return said.split()[0], said.split()[-1]


async def parts(world, folder: str, user: str) -> list[str]:
    said = await sh(world.m, f"ls -A {shlex.quote(folder)}", user)
    return [name for name in said.split("\n") if name.endswith(".vpc-part")]


# --- uploads

async def _upload(world):
    top = await fixture(world, MINE, "upload")
    data, name = os.urandom(5 << 20), "up 'x' \u00fc.bin"
    first = await address(world, MINE, f"{top}/dest", name, data)
    cut = await put(world, first["url"], data[:2 << 20], 0, total(data))            # the line breaks after 2 MB
    again_ = await address(world, MINE, f"{top}/dest", name, data)
    said = await put(world, again_["url"], data[again_["offset"]:], again_["offset"], total(data))
    await sh(world.m, f"mkdir -p {FULL} && mount -t tmpfs -o size=2M,mode=1777 tmpfs {FULL}")
    try:
        full = await put(world, (await address(world, MINE, FULL, "too big.bin", data))["url"], data, 0, total(data))
    except Refused as error:        # the free space is looked at when the address is asked for
        full = {"code": error.code, "msg": error.answer.get("msg"), "extra": error.answer.get("extra")}
    return top, name, data, (cut, again_["offset"], said, full)


async def _upload_proof(world, got):
    top, name, data, (cut, offset, said, full) = got
    sha, owner = await digest(world, f"{top}/dest/{name}", USER)
    left = await sh(world.m, f"ls -A {FULL}")
    keep(world, "upload.json", {"cut": cut, "went on at": offset, "end": said, "full disk": full, "left": left})
    assert cut["offset"] == 2 << 20 and offset == 2 << 20 and said["saved"].endswith(name)
    assert (sha, owner) == (hashlib.sha256(data).hexdigest(), USER), "what arrived is not what was sent"
    assert "saved" not in full and "full" in json.dumps(full).lower(), f"a full disk was not said: {full}"
    assert not [one for one in left.split() if not one.endswith(".vpc-part")], f"half a file has its name: {left}"


async def _unmount(world):
    await sh(world.m, f"umount {FULL}")


async def _switch(world, minutes: int) -> None:
    await sh(world.m, f"python3 - {minutes} <<'VPC_PY'\n{IDLE_MINUTES}\nVPC_PY\nsystemctl restart vpc-root")
    await again(world)


async def _root_upload(world):
    top = await fixture(world, ROOTS, "upload")
    folder, data = f"{top}/dest", os.urandom(3 << 20)
    one = await put(world, (await address(world, ROOTS, folder, "whole.bin", data))["url"], data, 0, total(data))
    await _switch(world, 1)
    held = await address(world, ROOTS, folder, "idle.bin", data)            # asked while unlocked
    world.d.seen.clear()
    # His page reads and answers pings for as long as the file is on its way: a socket that nobody reads is cut, and
    # with it the session and the upload.
    reading = asyncio.ensure_future(world.d.wait("nothing comes", seconds=180))
    over = await put(world, held["url"], data, 0, total(data), pause=80 / (len(data) // PIECE))      # 80 s on the way
    reading.cancel()
    await asyncio.wait({reading})
    locked = next((one for one in world.d.seen if one["t"] == "locked"), None)      # the unlock did end on the way
    await fresh(world)
    hand = await address(world, ROOTS, folder, "hand.bin", data)
    await world.d.act("auth.lock", {})
    after = await put(world, hand["url"], data, 0, total(data))
    await fresh(world)
    stop = await address(world, ROOTS, folder, "stop.bin", data)
    half = await put(world, stop["url"], data[:1 << 20], 0, total(data))
    before = await parts(world, folder, "root")
    await act(world, "transfers.cancel", {"id": stop["id"]})

    async def gone():
        return not any(part.startswith(".stop.bin.") for part in await parts(world, folder, "root"))
    await until("the part of the stopped file is gone", gone, 30, 1)
    return folder, data, {"whole": one, "over the idle lock": over, "lock": locked, "after Lock": after,
                          "half": half, "parts before Stop": before}


async def _root_upload_proof(world, got):
    folder, data, said = got
    keep(world, "upload.json", said)
    for name in ("whole.bin", "idle.bin"):
        assert await digest(world, f"{folder}/{name}", "root") == (hashlib.sha256(data).hexdigest(), "root"), name
    assert said["over the idle lock"].get("checked") and (said["lock"] or {}).get("reason") in ("idle", "expired")
    assert "saved" not in said["after Lock"], f"Lock by hand did not end the upload: {said['after Lock']}"
    assert (await world.m.run(f"test -e {shlex.quote(folder)}/hand.bin"))[0] != 0
    assert any(part.startswith(".stop.bin.") for part in said["parts before Stop"])


async def _root_upload_undo(world):
    await _switch(world, 15)


# --- downloads and room

async def _fetch(world, url: str) -> bytes:
    async with world.d.http.get(world.d.url(url), headers={"Origin": world.d.origin}) as answer:
        assert answer.status == 200, f"{answer.status}: {await answer.text()}"
        return await answer.read()


def _download(side) -> Case:
    async def do(world):
        top = await fixture(world, side, "download")
        one = await does(world, side, "download", {"items": [f"{top}/src/big.bin"]})
        file = await _fetch(world, one["url"])
        folder = await does(world, side, "download", {"items": [f"{top}/src"]})
        return top, file, folder["name"], await _fetch(world, folder["url"])

    async def proof(world, got):
        top, file, name, packed = got
        sha, _ = await digest(world, f"{top}/src/big.bin", side.user)
        inside = zipfile.ZipFile(io.BytesIO(packed)).namelist()
        keep(world, "download.json", {"name": name, "in the zip": inside})
        assert hashlib.sha256(file).hexdigest() == sha and name == "src.zip"
        assert any(one.endswith("a b/two/three/deep.txt") for one in inside), "the third folder is not in the zip"
    return Case(do, proof)


async def _room(world):
    await fresh(world)
    return await world.d.act("files.room", {"path": "/home/tester"})


async def _room_proof(world, found):
    said = (await sh(world.m, "df -B1 --output=avail,size /home/tester | tail -1")).split()
    keep(world, "room.json", {"the app": found, "df": said})
    assert found["total"] == int(said[1]) and abs(found["free"] - int(said[0])) < 200 << 20


# --- stopping and clearing

async def _started(world, name: str) -> tuple[str, str]:
    """A third of an upload that then stands still: (the folder, the id)."""
    top = await fixture(world, MINE, name)
    data = os.urandom(3 << 20)
    held = await address(world, MINE, f"{top}/dest", f"{name}.bin", data)
    await put(world, held["url"], data[:1 << 20], 0, total(data))
    return f"{top}/dest", held["id"]


async def _cancel(world):
    folder, ident = await _started(world, "cancel")
    before = await parts(world, folder, USER)
    await world.d.act("transfers.cancel", {"id": ident})

    async def gone():
        return not await parts(world, folder, USER)
    await until("what had come is deleted", gone, 30, 1)
    return before, ident, (await topic(world, "transfers"))["rows"]


async def _cancel_proof(world, got):
    before, ident, rows = got
    keep(world, "rows.json", {"parts before": before, "rows": rows})
    assert before and next(row for row in rows if row["id"] == ident)["state"] == "cancelled"


async def _clear(world):
    await _started(world, "clear")
    folder, ident = await _started(world, "clear2")
    await world.d.act("transfers.cancel", {"id": ident})
    await world.d.act("transfers.clear", {})
    return ident, (await topic(world, "transfers"))["rows"]


async def _clear_proof(world, got):
    ident, rows = got
    keep(world, "rows.json", rows)
    assert ident not in [row["id"] for row in rows]
    assert not [row for row in rows if row["state"] in ("done", "cancelled", "failed")]


CASES = {
    "files.upload": Case(_upload, _upload_proof, _unmount),
    "rfiles.upload": Case(_root_upload, _root_upload_proof, _root_upload_undo),
    "files.download": _download(MINE), "rfiles.download": _download(ROOTS),
    "files.room": Case(_room, _room_proof), "files.to_chat": Case(chat.to_chat, chat.to_chat_proof),
    "topic.transfers": Case(chat.arrives, chat.arrives_proof),
    "transfers.cancel": Case(_cancel, _cancel_proof), "transfers.clear": Case(_clear, _clear_proof),
}
