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
from urllib.parse import quote

from ...common.files.paths import errors
from ...common.protocol import VpcError
from ..env import end, in_thread, start

AS_IT_IS = {"image/png", "image/jpeg", "image/gif", "image/webp", "image/avif", "image/svg+xml", "image/bmp", "image/x-icon",
            "image/vnd.microsoft.icon"}
SMALL, LARGE = 1_500_000, 4_000_000     # bytes: shown without a change; the most that goes over the channel
EDGE = 1400                             # pixels
SECONDS = 15
ENV = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/nonexistent"}
LIMITS = ["/usr/bin/prlimit", f"--as={3 << 30}", f"--cpu={SECONDS}", "--core=0", "--"]
IT = "/proc/self/fd/0"
FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpeg,mpegts,mpegvideo,flv,asf,ogg,gif,h264,hevc,image2,png_pipe," \
          "jpeg_pipe,webp_pipe,bmp_pipe,tiff_pipe,svg_pipe,ppm_pipe,pgm_pipe,psd_pipe,exr_pipe,qoi_pipe,jpegxl_pipe"
THUMBNAILS = ("xx-large", "x-large", "large", "normal")
NONE = "There is no picture of this kind of file."


def _open(path: str) -> tuple[int, os.stat_result]:
    with errors():
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    found = os.fstat(fd)
    if stat.S_ISREG(found.st_mode):
        return fd, found
    os.close(fd)
    raise VpcError("refused", "That is not a normal file.")


def _url(mime: str, data: bytes) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


async def _made_by(fd: int, argv: list[str]) -> bytes:
    """What the program writes, or nothing when it fails, takes too long or writes too much."""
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


async def _still(fd: int, seconds: float) -> bytes:
    size = f"scale='min({EDGE},iw)':'min({EDGE},ih)':force_original_aspect_ratio=decrease"
    line = ["/usr/bin/ffmpeg", "-nostdin", "-v", "quiet", "-threads", "1", "-protocol_whitelist", "file",
            "-format_whitelist", FORMATS]
    end_ = ["-i", IT, "-an", "-sn", "-frames:v", "1", "-vf", size, "-c:v", "mjpeg", "-q:v", "4", "-f", "image2pipe", "pipe:1"]
    return await _made_by(fd, [*line, *(["-ss", str(seconds)] if seconds else []), *end_])


async def _page(fd: int, page: int) -> dict:
    told = re.search(rb"^Pages:\s+(\d+)", await _made_by(fd, ["/usr/bin/pdfinfo", IT]), re.M)
    pages = int(told[1]) if told else 0
    if not pages:
        raise VpcError("refused", "This document cannot be read. It may be damaged or need a password.")
    number = str(min(max(page, 1), pages))
    data = await _made_by(fd, ["/usr/bin/pdftoppm", "-f", number, "-l", number, "-scale-to", str(EDGE), "-jpeg", IT])
    if not data:
        raise VpcError("failed", "This page could not be drawn.")
    return {"data_url": _url("image/jpeg", data), "pages": pages}


def _thumbnail(path: str, mtime: int) -> bytes:
    """The picture that the desktop has made already, when it belongs to the file as it is now."""
    name = hashlib.md5(b"file://" + quote(os.fsencode(path), safe="/!$&'()*+,=:@").encode(),
                       usedforsecurity=False).hexdigest()
    for size in THUMBNAILS:
        with contextlib.suppress(OSError), open(os.path.expanduser(f"~/.cache/thumbnails/{size}/{name}.png"), "rb") as file:
            data = file.read(LARGE)
            told = re.search(rb"Thumb::MTime\x00(\d+)", data[:8192])
            if told and int(told[1]) == mtime:
                return data
    return b""


async def preview(ctx, args) -> dict:
    path = args["path"]
    mime = mimetypes.guess_type(path)[0] or ""
    fd, found = await in_thread(_open, path)
    try:
        if mime in AS_IT_IS and found.st_size <= SMALL:
            return {"data_url": _url(mime, await in_thread(os.pread, fd, SMALL, 0))}
        if mime == "application/pdf":
            return await _page(fd, args.get("page") or 1)
        ready = b"" if mime.startswith("image/") else await in_thread(_thumbnail, path, int(found.st_mtime))
        if ready:
            return {"data_url": _url("image/png", ready)}
        data = b""
        if mime.startswith(("image/", "video/")):
            data = await _still(fd, 1 if mime.startswith("video/") else 0) or await _still(fd, 0)
        if not data:
            raise VpcError("refused", NONE, {"reason": "none"})
        return {"data_url": _url("image/jpeg", data)}
    finally:
        os.close(fd)
