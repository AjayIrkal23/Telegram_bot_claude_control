"""What the machine cases of files and transfers share: the two sides (as the user and as root), a fixture folder whose
names hold a blank, quotes and bytes that are no UTF-8, with a link, three levels and 5 MB, and a walk of a folder."""
import asyncio
import json
import shlex

from vpc.tests.machines.case import sh
from vpc.tests.machines.cases.overview import again
from vpc.tests.machines.machine import USER

FIXTURE = r"""
import os, shutil, struct, subprocess, sys, zlib
top = os.fsencode(sys.argv[1])
shutil.rmtree(top, ignore_errors=True)
os.makedirs(top + b"/src/a b/two/three")
os.makedirs(top + b"/dest")
def put(name, data):
    with open(top + b"/src/" + name, "wb") as file:
        file.write(data)
put(b"plain.txt", b"hello vpc\n" * 100)
put(b"a 'quote' \"two\" $x.txt", b"quoted\n")
put(b"bad-\xff-name.bin", b"bytes that are no UTF-8\n")
put(b"a b/two/three/deep.txt", b"a needle in the third folder\n")
put(b".hidden", b"h\n")
put(b"big.bin", os.urandom(5 << 20))
os.symlink(b"a b/two", top + b"/src/link")
def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
put(b"pic.png", b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0))
    + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00\x00\xff\x00" * 2)) + chunk(b"IEND", b""))
body, marks = b"%PDF-1.4\n", []
for number, one in enumerate([b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
                              b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 72 72]>>"], 1):
    marks.append(len(body))
    body += b"%d 0 obj\n%s\nendobj\n" % (number, one)
table = len(body)
body += b"xref\n0 4\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % at for at in marks)
put(b"doc.pdf", body + b"trailer\n<</Size 4/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % table)
subprocess.run([b"ffmpeg", b"-loglevel", b"error", b"-f", b"lavfi", b"-i", b"testsrc=size=64x64:rate=5", b"-t", b"1",
                b"-pix_fmt", b"yuv420p", top + b"/src/clip.mp4"], check=True)
"""
WALK = r"""
import base64, hashlib, json, os, sys
top, out = os.fsencode(sys.argv[1]), {}
for folder, dirs, files in os.walk(top):
    for name in dirs + files:
        path = os.path.join(folder, name)
        if os.path.islink(path):
            value = "link " + os.fsdecode(os.readlink(path))
        else:
            value = "dir" if os.path.isdir(path) else hashlib.sha256(open(path, "rb").read()).hexdigest()
        out[base64.b64encode(os.path.relpath(path, top)).decode()] = [value, os.lstat(path).st_uid]
print(json.dumps(out))
"""


class Side:
    """As the user, or as root: the actions' prefix, who looks in the machine, and where the fixtures stand."""

    def __init__(self, prefix: str, user: str, top: str):
        self.prefix, self.user, self.top = prefix, user, top


MINE, ROOTS = Side("files", USER, "/home/tester/vpc cases"), Side("rfiles", "root", "/srv/vpc cases")


async def fresh(world) -> None:
    """Unlocked, also after a case that restarted a service or a long wait."""
    try:
        await asyncio.wait_for(world.d.unlock(world.s.who["pin"]), 15)
    except Exception:           # the socket is gone or the session with it
        await again(world)


async def python(world, script: str, *args: str, user: str = USER) -> str:
    words = " ".join(shlex.quote(arg) for arg in args)
    return await sh(world.m, f"python3 - {words} <<'VPC_PY'\n{script}\nVPC_PY", user, 180)


async def fixture(world, side: Side, row: str) -> str:
    await fresh(world)
    top = f"{side.top}/{row}"
    await python(world, FIXTURE, top, user=side.user)
    return top


async def walk(world, side: Side, path: str) -> dict:
    return json.loads(await python(world, WALK, path, user=side.user))


async def does(world, side: Side, action: str, args: dict):
    return await world.d.act(f"{side.prefix}.{action}", args)
