"""files.preview with the real programs: pictures, pages, stills, and strangers' files that want more than a picture."""
import asyncio
import base64
import hashlib
import os
import struct
import subprocess
import time
import zlib

import pytest
from test_agent_core_world import World
from test_files_area import do, refused

from vpc.agent.areas import files
from vpc.agent.files import preview


def scenario(work):
    def test(tmp_path, monkeypatch):
        monkeypatch.setenv("HOME", str(tmp_path / "home"))

        async def run():
            async with World(areas={"files": files}, env={}) as w:
                w.b = await w.browser(unlocked=True)
                await work(w, tmp_path)
        asyncio.run(run())
    test.__name__, test.__doc__ = work.__name__, work.__doc__
    return test


def ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, args)], check=True, timeout=60)


def picture(answer) -> tuple[str, bytes]:
    head, _, body = answer["data_url"].partition(";base64,")
    return head.removeprefix("data:"), base64.b64decode(body)


def size_of(data: bytes, folder) -> str:
    (folder / "seen").write_bytes(data)
    return subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(folder / "seen")],
                          capture_output=True, text=True, timeout=30).stdout.strip()


@scenario
async def test_pictures(w, tmp_path):
    small, large = tmp_path / "a %03d b.png", tmp_path / "-large.png"
    ffmpeg("-f", "lavfi", "-i", "testsrc=s=320x200:d=1", "-frames:v", 1, "-update", 1, tmp_path / "x.png")
    (tmp_path / "x.png").rename(small)
    ffmpeg("-f", "lavfi", "-i", "nullsrc=s=2400x1200,geq=random(1)*255:128:128", "-frames:v", 1, "-update", 1, tmp_path / "y.png")
    (tmp_path / "y.png").rename(large)
    assert large.stat().st_size > preview.SMALL
    assert picture(await do(w, "files.preview", path=str(small))) == ("image/png", small.read_bytes())
    mime, data = picture(await do(w, "files.preview", path=str(large)))
    assert mime == "image/jpeg" and size_of(data, tmp_path) == "1400,700" and len(data) < preview.LARGE


@scenario
async def test_a_still_of_a_film(w, tmp_path):
    ffmpeg("-f", "lavfi", "-i", "testsrc=s=640x360:d=3:r=10", tmp_path / "film.mp4")
    ffmpeg("-f", "lavfi", "-i", "testsrc=s=640x360:d=0.5:r=10", tmp_path / "short.mkv")
    for name in ("film.mp4", "short.mkv"):
        answer = await do(w, "files.preview", path=str(tmp_path / name))
        assert set(answer) == {"data_url"}
        mime, data = picture(answer)
        assert mime == "image/jpeg" and size_of(data, tmp_path) == "640,360"


def pdf(pages: int) -> bytes:
    """A small document, put together by hand."""
    kids = " ".join(f"{3 + 2 * n} 0 R" for n in range(pages))
    parts = ["<</Type/Catalog/Pages 2 0 R>>", f"<</Type/Pages/Count {pages}/Kids[{kids}]>>"]
    for n in range(pages):
        parts += [f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 {200 + 100 * n} 200]/Contents {4 + 2 * n} 0 R>>",
                  "<</Length 26>>\nstream\n0 0 1 rg 10 10 90 90 re f \nendstream"]
    out, places = b"%PDF-1.4\n", []
    for number, part in enumerate(parts, 1):
        places.append(len(out))
        out += f"{number} 0 obj\n{part}\nendobj\n".encode()
    start = len(out)
    out += f"xref\n0 {len(parts) + 1}\n0000000000 65535 f \n".encode() + b"".join(b"%010d 00000 n \n" % at for at in places)
    return out + f"trailer <</Size {len(parts) + 1}/Root 1 0 R>>\nstartxref\n{start}\n%%EOF".encode()


@scenario
async def test_the_pages_of_a_document(w, tmp_path):
    path = tmp_path / "report; $(id).pdf"
    path.write_bytes(pdf(3))
    sizes = []
    for page in (None, 2, 99):
        answer = await do(w, "files.preview", path=str(path), **({"page": page} if page else {}))
        assert answer["pages"] == 3
        sizes.append(size_of(picture(answer)[1], tmp_path))
    assert sizes[0] == "1400,1400" and sizes[1] in ("1400,933", "1400,934") and sizes[2] == "1400,700"
    path.write_bytes(b"%PDF-1.4 broken")
    assert (await refused(w, "files.preview", path=str(path)))[0] == "refused"


@scenario
async def test_the_picture_that_the_desktop_has_made(w, tmp_path):
    film = tmp_path / "ä (1).odt"
    film.write_text("x")

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    folder = tmp_path / "home/.cache/thumbnails/large"
    folder.mkdir(parents=True)
    uri = f"file://{tmp_path}/%C3%A4%20(1).odt"
    made = folder / f"{hashlib.md5(uri.encode()).hexdigest()}.png"

    def thumbnail(mtime: int) -> bytes:
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
                + chunk(b"tEXt", b"Thumb::MTime\0" + str(mtime).encode()) + chunk(b"IDAT", zlib.compress(b"\0\0")) + chunk(b"IEND", b""))
    made.write_bytes(thumbnail(int(film.stat().st_mtime)))
    assert picture(await do(w, "files.preview", path=str(film))) == ("image/png", made.read_bytes())
    made.write_bytes(thumbnail(1))                              # of an older state of the file
    assert await refused(w, "files.preview", path=str(film)) == ("refused", "none")


@scenario
async def test_what_has_no_picture(w, tmp_path):
    (tmp_path / "x.bin").write_bytes(b"\0" * 10)
    (tmp_path / "broken.png").write_bytes(b"")
    os.mkfifo(tmp_path / "pipe.png")
    assert await refused(w, "files.preview", path=str(tmp_path / "x.bin")) == ("refused", "none")
    for name in ("pipe.png", "."):
        assert (await refused(w, "files.preview", path=str(tmp_path / name)))[0] in ("refused", "bad_args")
    assert (await refused(w, "files.preview", path=str(tmp_path / "gone.png")))[0] == "not_found"


@pytest.mark.parametrize("name", ["list.mp4", "list.png", "list.m3u8", "list.ts"])
def test_a_file_that_names_other_files_shows_none_of_them(tmp_path, name):
    """A play list or a script for ffmpeg in the clothes of a film would put his other files into the picture."""
    @scenario
    async def work(w, folder):
        ffmpeg("-f", "lavfi", "-i", "testsrc=s=64x64:d=1:r=5", "-f", "mpegts", folder / "secret.ts")
        for text in (f"#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\n{folder}/secret.ts\n#EXT-X-ENDLIST\n",
                     f"ffconcat version 1.0\nfile {folder}/secret.ts\n", f"file '{folder}/secret.ts'\n"):
            path = folder / f"big-{name}"
            path.write_text(text + " " * (preview.SMALL + 1 if name.endswith("png") else 0))
            assert await refused(w, "files.preview", path=str(path)) == ("refused", "none"), text
    import unittest.mock
    with unittest.mock.patch.dict(os.environ):
        patch = pytest.MonkeyPatch()
        try:
            work(tmp_path, patch)
        finally:
            patch.undo()


def test_a_program_gets_little_time_and_memory_and_ffmpeg_no_play_lists(monkeypatch):
    """Newer ones refuse a play list without an ending by themselves. The one of girni (4.4) does not."""
    asked, real = [], preview._made_by

    async def made_by(fd, argv):
        asked.append(argv)
        return await real(fd, ["/bin/sh", "-c", "ulimit -v; ulimit -t; ulimit -c"])
    monkeypatch.setattr(preview, "_made_by", made_by)
    fd = os.open("/etc/hostname", os.O_RDONLY)
    assert asyncio.run(preview._still(fd, 0)).split() == [str(3 << 20).encode(), b"15", b"0"]
    os.close(fd)
    line, = asked
    formats = line[line.index("-format_whitelist") + 1].split(",")
    assert line[line.index("-protocol_whitelist") + 1] == "file" and line[line.index("-i") + 1] == preview.IT
    assert "mov" in formats and not {"hls", "concat", "dash", "imf", "sdp", "rtsp", "webm_dash_manifest"} & set(formats)


def test_a_program_that_takes_too_long_or_writes_too_much_is_ended(tmp_path, monkeypatch):
    monkeypatch.setattr(preview, "SECONDS", 0.5)
    monkeypatch.setattr(preview, "LIMITS", preview.LIMITS[:-1] + ["--"])
    fd = os.open("/etc/hostname", os.O_RDONLY)

    async def run():
        began = time.monotonic()
        assert await preview._made_by(fd, ["/usr/bin/sleep", "71.5"]) == b""
        assert await preview._made_by(fd, ["/usr/bin/yes"]) == b""
        assert await preview._made_by(fd, ["/usr/bin/false"]) == b""
        assert await preview._made_by(fd, ["/usr/bin/cat", preview.IT]) == open("/etc/hostname", "rb").read()
        assert time.monotonic() - began < 5
        monkeypatch.setattr(preview, "LARGE", 2)            # also one that ends well and in time
        assert await preview._made_by(fd, ["/usr/bin/cat", preview.IT]) == b""
    asyncio.run(run())
    os.close(fd)
    assert subprocess.run(["pgrep", "-f", "sleep 71.5"], capture_output=True).returncode == 1
