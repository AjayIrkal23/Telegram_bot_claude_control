"""files.preview: a picture of a file. The files are strangers': so each program gets the open file and never its name, may
read nothing else (no list of further files, no address), and has little time and memory."""
import asyncio
import base64
import contextlib
import hashlib
import mimetypes
import os
import re
import stat

from ...common.files.paths import errors
from ...common.protocol import VpcError
from ..env import end, in_thread, start
from . import turn, uri

SVG = "image/svg+xml"
AS_IT_IS = {"image/png", "image/jpeg", "image/gif", "image/webp", "image/avif", SVG, "image/bmp", "image/x-icon",
            "image/vnd.microsoft.icon"}
MORE = {".webp": "image/webp", ".3gp": "video/3gpp", ".mts": "video/mp2t", ".m2ts": "video/mp2t"}  # 22.04 has no webp
STARTS = [(re.compile(start, re.S), mime) for start, mime in (
    (rb"\x89PNG\r\n\x1a\n", "image/png"), (rb"\xff\xd8\xff", "image/jpeg"), (rb"GIF8[79]a", "image/gif"),
    (rb"RIFF.{4}WEBP", "image/webp"), (rb".{4}ftyp.{0,64}avi[fs]", "image/avif"), (rb"BM.{4}\0{4}", "image/bmp"),
    (rb"\0\0\x01\0[^\0]\0", "image/x-icon"), (rb"%PDF-", "application/pdf"), (rb"G.{187}G.{187}G", "video/mp2t"))]
HEAD = 1 << 17                          # bytes: what is read to see what a file is
SMALL, LARGE = 1_500_000, 4_000_000     # bytes: shown without a change; the most that goes over the channel
EDGE = 1400                             # pixels
SECONDS = 15
AT_ONCE = 3                             # files that are drawn side by side: each program may take gigabytes
ENV = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/nonexistent"}
LIMITS = ["/usr/bin/prlimit", f"--as={3 << 30}", f"--cpu={SECONDS}", "--core=0", "--"]
FFMPEG, PDFINFO, PDFTOPPM = "/usr/bin/ffmpeg", "/usr/bin/pdfinfo", "/usr/bin/pdftoppm"
IT = "/proc/self/fd/0"
FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpeg,mpegts,mpegvideo,flv,asf,ogg,gif,h264,hevc,image2,png_pipe," \
          "jpeg_pipe,webp_pipe,bmp_pipe,tiff_pipe,svg_pipe,ppm_pipe,pgm_pipe,psd_pipe,exr_pipe,qoi_pipe,jpegxl_pipe"
THUMBNAILS = ("xx-large", "x-large", "large", "normal")
NONE = "There is no picture of this kind of file."
# the filter for each way in which a camera can have been held (EXIF orientation)
TURNS = {2: "hflip", 3: "hflip,vflip", 4: "vflip", 5: "transpose=0", 6: "transpose=1", 7: "transpose=3", 8: "transpose=2"}
# white under what is see-through: a JPEG knows no such parts, and a black sign on nothing would be all black
GROUND = "format=rgba,split[ground][top];[ground]lutrgb=r=255:g=255:b=255:a=255[white];[white][top]overlay=format=rgb"


def _mime(path: str) -> str:
    mime, packed = mimetypes.guess_type(path)
    if packed:                          # "x.png.gz" holds no PNG
        return ""
    return MORE.get(os.path.splitext(path)[1].lower()) or mime or ""


def _kind(path: str, head: bytes) -> str:
    """What the file is by how it begins, else by its name. A name may lie: an error page saved as .png would reach the page
    as a broken picture."""
    found = next((mime for start, mime in STARTS if start.match(head)), "")
    named = _mime(path)
    if found or named not in AS_IT_IS:
        return found or named
    if named == SVG and b"<svg" in head.replace(b"\0", b""):        # \0: when it is UTF-16
        return SVG
    return "image/"                     # one that no browser draws, for ffmpeg to try: HEIC or TIFF called .jpg


def _open(path: str, opened: list[int]) -> tuple[os.stat_result, str]:
    """(facts, kind). The descriptor goes into `opened`: when the caller is cancelled, the answer of a thread is lost."""
    with errors():
        opened.append(fd := os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC))
        found = os.fstat(fd)
        if not stat.S_ISREG(found.st_mode):
            raise VpcError("refused", "That is not a normal file.")
        return found, _kind(path, os.pread(fd, HEAD, 0))


def _url(mime: str, data: bytes) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


async def _made_by(fd: int, argv: list[str]) -> bytes:
    """What the program writes, or nothing when it fails, takes too long or writes too much."""
    if not os.access(argv[0], os.X_OK):         # behind prlimit it would look like a damaged file
        raise VpcError("not_supported", f"{os.path.basename(argv[0])} is not installed here.")
    pipe = asyncio.subprocess.PIPE
    os.lseek(fd, 0, os.SEEK_SET)
    proc = await start([*LIMITS, *argv], ENV, stdin=fd, stdout=pipe, stderr=asyncio.subprocess.DEVNULL)

    async def read() -> bytes:
        data = bytearray()
        while piece := await proc.stdout.read(65536):
            data += piece
            if len(data) > LARGE:
                return b""
        return bytes(data) if await proc.wait() == 0 else b""
    try:
        return await asyncio.wait_for(read(), SECONDS)
    except asyncio.TimeoutError:
        return b""
    finally:
        await end(proc, 0.2)
        await proc.stdout.read()                # what was still in the pipe, so that it closes


def _upright(fd: int) -> str:
    """The filter for a JPEG that says how its camera was held. The ffmpeg of 22.04 does not read that."""
    head = os.pread(fd, HEAD, 0)
    at = head.find(b"Exif\0\0")
    tiff = head[at + 6:] if at >= 0 else b""
    order = {b"II": "little", b"MM": "big"}.get(tiff[:2])
    if not order:
        return ""

    def number(where: int, length: int = 2) -> int:
        return int.from_bytes(tiff[where:where + length], order)    # past the end: 0
    table = number(4, 4)
    for entry in range(table + 2, table + 2 + 12 * number(table), 12):
        if number(entry) == 0x0112:
            return TURNS.get(number(entry + 8), "")
    return ""


async def _still(fd: int, seconds: float, upright: str = "", mime: str = "") -> bytes:
    size = f"scale='min({EDGE},iw)':'min({EDGE},ih)':force_original_aspect_ratio=decrease"
    line = [FFMPEG, "-nostdin", "-v", "quiet", "-threads", "1", "-protocol_whitelist", "file",
            "-format_whitelist", FORMATS]
    if mime.startswith("image/") and mime != "image/jpeg":
        size += f",{GROUND}"
    if mime == SVG:
        line += ["-f", "svg_pipe"]      # by itself it knows only one that begins with <?xml
    if seconds:
        line += ["-ss", str(seconds)]
    if upright:             # a newer ffmpeg reads the mark itself: not twice, and not into the picture that it writes
        line += ["-noautorotate"]
        size = f"{upright},sidedata=mode=delete,{size}"
    return await _made_by(fd, [*line, "-i", IT, "-an", "-sn", "-frames:v", "1", "-vf", size, "-c:v", "mjpeg", "-q:v", "4",
                               "-f", "image2pipe", "pipe:1"])


async def _page(fd: int, page: int) -> dict:
    told = re.findall(rb"^Pages:\s+(\d+)", await _made_by(fd, [PDFINFO, IT]), re.M)
    pages = int(told[-1]) if told else 0            # the last: a title with a line break stands before it
    if not pages:
        raise VpcError("refused", "This document cannot be read. It may be damaged or need a password.")
    number = str(min(max(page, 1), pages))
    data = await _made_by(fd, [PDFTOPPM, "-f", number, "-l", number, "-scale-to", str(EDGE), "-jpeg", IT])
    if not data:
        raise VpcError("failed", "This page could not be drawn.")
    return {"data_url": _url("image/jpeg", data), "pages": pages}


def _thumbnail(path: str, mtime: int) -> bytes:
    """The picture that the desktop has made already, when it belongs to the file as it is now."""
    name = hashlib.md5(uri(path).encode(), usedforsecurity=False).hexdigest()
    for size in THUMBNAILS:
        with contextlib.suppress(OSError), open(os.path.expanduser(f"~/.cache/thumbnails/{size}/{name}.png"), "rb") as file:
            data = file.read(LARGE)
            told = re.search(rb"Thumb::MTime\x00(\d+)", data[:8192])
            if told and int(told[1]) == mtime:
                return data
    return b""


async def _drawn(fd: int, path: str, mime: str, mtime: int, page: int) -> dict:
    if mime == "application/pdf":
        return await _page(fd, page)
    image = mime.startswith("image/")
    if not image and (made := await in_thread(_thumbnail, path, mtime)):
        return {"data_url": _url("image/png", made)}
    data = b""
    if image:
        data = await _still(fd, 0, await in_thread(_upright, fd) if mime == "image/jpeg" else "", mime)
    elif mime.startswith("video/"):
        data = await _still(fd, 1) or await _still(fd, 0)          # a film shorter than a second has only its start
    if data:
        return {"data_url": _url("image/jpeg", data)}
    if image and (made := await in_thread(_thumbnail, path, mtime)):    # a photo that only the desktop can read (HEIC)
        return {"data_url": _url("image/png", made)}
    raise VpcError("refused", NONE, {"reason": "none"})


async def preview(ctx, args) -> dict:
    path, opened = args["path"], []
    try:
        found, mime = await in_thread(_open, path, opened)
        fd, = opened
        if not found.st_size:
            raise VpcError("refused", NONE, {"reason": "none"})
        if mime in AS_IT_IS and found.st_size <= SMALL:
            return {"data_url": _url(mime, await in_thread(os.pread, fd, SMALL, 0))}
        async with turn(ctx.app, "preview", AT_ONCE):
            return await _drawn(fd, path, mime, int(found.st_mtime), args.get("page") or 1)
    finally:
        for fd in opened:
            os.close(fd)
