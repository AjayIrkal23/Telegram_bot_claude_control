"""files.preview where the plain way is wrong: photos that a phone held upright, kinds that a PC does not know, names that
lie, a program that is not there, many at once."""
import asyncio
import hashlib
import os
import struct
import subprocess
import time
import unittest.mock

import pytest
from test_files_area import do, refused
from test_files_preview import ffmpeg, pdf, picture, scenario, size_of

from vpc.agent.files import preview

# the four corners of the stored picture: red green / blue white. What the eye sees of them, by EXIF orientation.
SEEN = {1: "RGBW", 2: "GRWB", 3: "WBGR", 4: "BWRG", 5: "RBGW", 6: "BRWG", 7: "WGBR", 8: "GWRB"}


def with_orientation(jpeg: bytes, number: int, order: str = "<") -> bytes:
    tiff = (b"II" if order == "<" else b"MM") + struct.pack(order + "HIHHHIHHI", 42, 8, 1, 0x0112, 3, 1, number, 0, 0)
    exif = b"Exif\0\0" + tiff
    return jpeg[:2] + b"\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif + jpeg[2:]


def quadrants(path) -> None:
    colours = ["red", "0x00ff00", "blue", "white"]
    inputs = [part for colour in colours for part in ("-f", "lavfi", "-i", f"color={colour}:s=64x32:d=1")]
    ffmpeg(*inputs, "-filter_complex", "[0][1]hstack[a];[2][3]hstack[b];[a][b]vstack", "-frames:v", 1, "-q:v", 2, path)


def corners(data: bytes, folder) -> tuple[str, str]:
    """(size, the colours of the four corners)"""
    size = size_of(data, folder)
    wide, high = map(int, size.split(","))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(folder / "seen"), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True, timeout=30).stdout
    letters = ""
    for x, y in ((8, 8), (wide - 9, 8), (8, high - 9), (wide - 9, high - 9)):
        red, green, blue = (value > 128 for value in raw[3 * (y * wide + x):][:3])
        letters += "W" if red and green and blue else "R" if red else "G" if green else "B" if blue else "K"
    return size, letters


@pytest.mark.parametrize("number", sorted(SEEN))
def test_a_photo_is_turned_as_the_camera_held_it(tmp_path, number):
    """ffmpeg of Ubuntu 22.04 does not do this for a JPEG by itself."""
    quadrants(tmp_path / "q.jpg")
    path = tmp_path / "photo.jpg"
    path.write_bytes(with_orientation((tmp_path / "q.jpg").read_bytes(), number, "<" if number % 2 else ">"))
    fd = os.open(path, os.O_RDONLY)
    try:
        data = asyncio.run(preview._still(fd, 0, preview._upright(fd)))
    finally:
        os.close(fd)
    size, letters = corners(data, tmp_path)
    assert (size, letters) == ("64,128" if number > 4 else "128,64", SEEN[number])


@scenario
async def test_a_large_photo_of_a_phone_stands_upright(w, tmp_path):
    ffmpeg("-f", "lavfi", "-i", "nullsrc=s=2400x1200,geq=random(1)*255:128:128", "-frames:v", 1, "-q:v", 1, tmp_path / "n.jpg")
    path = tmp_path / "IMG_1.JPG"
    path.write_bytes(with_orientation((tmp_path / "n.jpg").read_bytes(), 6))
    assert path.stat().st_size > preview.SMALL
    mime, data = picture(await do(w, "files.preview", path=str(path)))
    assert mime == "image/jpeg" and size_of(data, tmp_path) == "700,1400"


@pytest.mark.parametrize("head", [b"\xff\xd8\xff\xe1\x00\x08Exif\0\0", b"\xff\xd8Exif\0\0II*\0\xff\xff\xff\xff", b"Exif\0\0MM", b""])
def test_broken_marks_of_a_camera_turn_nothing(tmp_path, head):
    (tmp_path / "x.jpg").write_bytes(head)
    fd = os.open(tmp_path / "x.jpg", os.O_RDONLY)
    try:
        assert preview._upright(fd) == ""
    finally:
        os.close(fd)


def test_kinds_that_not_every_pc_knows():
    """Python's own list on Ubuntu 22.04 has no webp. A packed file is not the picture that its name begins with."""
    assert [preview._mime(f"/x/{name}") for name in ("a.WEBP", "a.3gp", "a.mts", "a.m2ts", "a.png", "a.png.gz", "a.svgz", "a")] == \
        ["image/webp", "video/3gpp", "video/mp2t", "video/mp2t", "image/png", "", "", ""]


@scenario
async def test_webp_empty_and_packed(w, tmp_path):
    ffmpeg("-f", "lavfi", "-i", "testsrc=s=64x64:d=1", "-frames:v", 1, tmp_path / "x.png")
    webp = tmp_path / "a.webp"
    webp.write_bytes(b"RIFF\x1a\0\0\0WEBPVP8L\x0d\0\0\0\x2f\0\0\0\x10\x07\x10\x11\x11\x88\x88\xfe\x07\0")
    assert picture(await do(w, "files.preview", path=str(webp))) == ("image/webp", webp.read_bytes())
    (tmp_path / "empty.png").touch()
    (tmp_path / "x.svgz").write_bytes(b"\x1f\x8b\x08\0rubbish")
    for name in ("empty.png", "x.svgz"):
        assert await refused(w, "files.preview", path=str(tmp_path / name)) == ("refused", "none"), name


@scenario
async def test_a_photo_that_only_the_desktop_can_read(w, tmp_path):
    """An iPhone's HEIC: ffmpeg 4.4 cannot read it, the picture of the desktop is there."""
    photo = tmp_path / "IMG.heic"
    photo.write_bytes(b"\0\0\0\x18ftypheic" + b"\0" * 64)
    folder = tmp_path / "home/.cache/thumbnails/large"
    folder.mkdir(parents=True)
    made = folder / f"{hashlib.md5(f'file://{photo}'.encode()).hexdigest()}.png"
    made.write_bytes(b"\x89PNG\r\n\x1a\ntEXtThumb::MTime\0" + str(int(photo.stat().st_mtime)).encode() + b"\0")
    assert picture(await do(w, "files.preview", path=str(photo))) == ("image/png", made.read_bytes())


@scenario
async def test_what_a_file_is_stands_in_it_not_in_its_name(w, tmp_path):
    """An error page or a pointer of git-lfs called .png reached the page as a broken picture."""
    for name, text in (("pointer.png", "version https://git-lfs.github.com/spec/v1\n"), ("page.jpg", "<!DOCTYPE html><html>404</html>"),
                       ("x.ico", "\0" * 40), ("page.svg", "<html></html>")):
        (tmp_path / name).write_text(text)
        assert await refused(w, "files.preview", path=str(tmp_path / name)) == ("refused", "none"), name
    ffmpeg("-f", "lavfi", "-i", "testsrc=s=64x32:d=1", "-frames:v", 1, tmp_path / "x.png")
    ffmpeg("-i", tmp_path / "x.png", tmp_path / "x.tiff")
    (tmp_path / "x.png").rename(tmp_path / "Screenshot")                        # no ending
    (tmp_path / "x.tiff").rename(tmp_path / "scan.jpg")                         # no browser draws a TIFF
    (tmp_path / "invoice").write_bytes(pdf(2))
    assert picture(await do(w, "files.preview", path=str(tmp_path / "Screenshot"))) == ("image/png", (tmp_path / "Screenshot").read_bytes())
    mime, data = picture(await do(w, "files.preview", path=str(tmp_path / "scan.jpg")))
    assert mime == "image/jpeg" and size_of(data, tmp_path) == "64,32"
    assert (await do(w, "files.preview", path=str(tmp_path / "invoice")))["pages"] == 2


@pytest.mark.parametrize(("head", "mime"), [
    (b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff\xe0", "image/jpeg"), (b"GIF89a", "image/gif"), (b"RIFF\x0a\0\0\0WEBPVP8 ", "image/webp"),
    (b"\0\0\0\x20ftypavif", "image/avif"), (b"\0\0\0\x20ftypmif1\0\0\0\0mif1avif", "image/avif"), (b"BM\x0a\x0a\0\0\0\0\0\0", "image/bmp"),
    (b"\0\0\1\0\1\0\x10\x10\0\0", "image/x-icon"), (b"%PDF-1.7", "application/pdf"), ((b"G" + b"\n" * 187) * 3, "video/mp2t"),
    (b"\0\0\0\x18ftypheic", ""), (b"\0\0\0\x20ftypisom", ""), (b"BMW and others", ""), (b"", "")])
def test_how_the_kinds_begin(head, mime):
    assert preview._kind("/x/file", head) == mime


@pytest.mark.parametrize("name", ["logo.png", "logo.svg"])
def test_a_black_sign_on_nothing_is_not_all_black(tmp_path, name):
    """A JPEG has no see-through parts; ffmpeg makes them black."""
    if name == "logo.svg":
        text = '<svg xmlns="http://www.w3.org/2000/svg" width="128" height="64"><rect x="64" width="64" height="64"/></svg>'
        (tmp_path / name).write_text(text)
    else:
        ffmpeg("-f", "lavfi", "-i", "color=black@0:s=128x64:d=1,format=rgba,drawbox=x=64:y=0:w=64:h=64:c=black@1:t=fill:replace=1", "-frames:v", 1, tmp_path / name)

    @scenario
    async def work(w, folder):
        with unittest.mock.patch.object(preview, "SMALL", 10):          # as if it were a large one
            mime, data = picture(await do(w, "files.preview", path=str(folder / name)))
        assert mime == "image/jpeg" and corners(data, folder) == ("128,64", "WKWK")
    with pytest.MonkeyPatch.context() as patch:
        work(tmp_path, patch)


@scenario
async def test_an_svg_brings_no_other_file_along(w, tmp_path):
    ffmpeg("-f", "lavfi", "-i", "color=red:s=128x64:d=1", "-frames:v", 1, tmp_path / "secret.png")
    path = tmp_path / "x.svg"
    ways = [f'<image xlink:href="{way}" width="128" height="64"/>' for way in (f"file://{tmp_path}/secret.png", f"{tmp_path}/secret.png", "secret.png")]
    for inside, seen in ((*((way, "WWWW") for way in ways), ('<rect width="128" height="64" fill="red"/>', "RRRR"))):
        path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="128" height="64">{inside}</svg>')
        with unittest.mock.patch.object(preview, "SMALL", 10):
            data = picture(await do(w, "files.preview", path=str(path)))[1]
        assert corners(data, tmp_path) == ("128,64", seen), inside


@scenario
async def test_nothing_stays_open_when_he_goes_while_a_disk_is_slow(w, tmp_path):
    (tmp_path / "a.png").write_bytes(b"x")
    real = preview._open

    def slow(*args):
        out = real(*args)
        time.sleep(0.2)
        return out

    def held() -> int:
        return sum(os.path.realpath(f"/proc/self/fd/{fd}") == str(tmp_path / "a.png") for fd in os.listdir("/proc/self/fd"))
    with unittest.mock.patch.object(preview, "_open", slow):
        asked = asyncio.ensure_future(preview.preview(w.app.ctx, {"path": str(tmp_path / "a.png")}))
        await asyncio.sleep(0.1)
        assert held() == 1
        asked.cancel()
        await asyncio.wait({asked})
    assert held() == 0


@scenario
async def test_a_title_cannot_say_how_many_pages_there_are(w, tmp_path):
    (tmp_path / "a.pdf").write_bytes(pdf(3).replace(b"/Root 1 0 R", b"/Info <</Title (a\\nPages: 77\\nb)>>/Root 1 0 R"))
    assert (await do(w, "files.preview", path=str(tmp_path / "a.pdf"), page=60))["pages"] == 3


@scenario
async def test_a_program_that_is_not_there_is_named(w, tmp_path):
    """Not "the document may be damaged"."""
    (tmp_path / "a.pdf").write_bytes(b"%PDF-1.4")
    (tmp_path / "a.mp4").write_bytes(b"x")
    for constant, name, file in (("PDFINFO", "pdfinfo", "a.pdf"), ("FFMPEG", "ffmpeg", "a.mp4")):
        with unittest.mock.patch.object(preview, constant, f"/nowhere/{name}"):
            answer = await w.b.req("files.preview", path=str(tmp_path / file))
        assert (answer["code"], answer["msg"]) == ("not_supported", f"{name} is not installed here.")


@scenario
async def test_only_a_few_are_drawn_at_once(w, tmp_path):
    (tmp_path / "a.mp4").write_bytes(b"x")
    running, most = [], []

    async def slow(fd, argv):
        running.append(1)
        most.append(len(running))
        await asyncio.sleep(0.05)
        running.pop()
        return b"picture"
    with unittest.mock.patch.object(preview, "_made_by", slow):
        for number in range(100, 109):                  # all sent before the first answer is read
            await w.b.send(t="req", id=number, act="files.preview", args={"path": str(tmp_path / "a.mp4")})
        answers = [await w.b.until(lambda m, n=number: m["t"] == "res" and m["id"] == n) for number in range(100, 109)]
    assert all(answer["ok"] for answer in answers) and max(most) == preview.AT_ONCE
