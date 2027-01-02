"""What one QEMU process is given and how it is spoken to: its command line, QMP, the guest agent and its picture."""
import asyncio
import base64
import json
import os
import shutil
import struct
import zlib
from pathlib import Path

TOOLS = Path.home() / ".cache/vpc-tools/qemu"


def program(name: str) -> str:
    """The PC's own, else the one that tools.sh has fetched."""
    found = shutil.which(name) or shutil.which(name, path=str(TOOLS / "usr/bin"))
    if not found:
        raise RuntimeError(f"{name} is missing: run vpc/tests/machines/tools.sh")
    return found


def argv(folder: Path, disk: Path, spec: dict, ssh_port: int, forwards: list[tuple[str, int]], internet: bool,
         extra: tuple = ()) -> list[str]:
    """Dies with the process that started it, at the lowest priority. `forwards`: (address in the machine, port on
    127.0.0.1 of this PC), each on 443. Without `internet` the machine reaches nothing else."""
    net = f"user,id=n0,hostfwd=tcp:127.0.0.1:{ssh_port}-:22"
    if not internet:
        net += ",restrict=on"
    relay = program("socat")
    for address, port in forwards:                  # cmd: one relay for each connection (the plain form takes one only)
        net += f",guestfwd=tcp:{address}:443-cmd:{relay} STDIO TCP:127.0.0.1:{port}"
    return ["/usr/bin/setpriv", "--pdeathsig", "KILL", "/usr/bin/nice", "-n", "15", "/usr/bin/ionice", "-c", "3",
            program("qemu-system-x86_64"), "-name", "vpc-machines", "-enable-kvm", "-cpu", "host",
            "-smp", str(spec["cpus"]), "-m", str(spec["memory"]), "-display", "none", "-vga", "none",
            "-device", f"virtio-vga,id=video,max_outputs={spec['monitors']},xres=1920,yres=1080",
            "-drive", f"file={disk},if=virtio,format=qcow2,discard=unmap",
            "-netdev", net, "-device", "virtio-net-pci,netdev=n0,mac=52:54:00:76:70:63",
            "-device", "virtio-rng-pci", "-device", "qemu-xhci,id=usb",
            "-audiodev", "none,id=sound", "-device", "intel-hda", "-device", "hda-duplex,audiodev=sound",
            "-qmp", f"unix:{folder}/qmp.sock,server=on,wait=off",
            "-chardev", f"socket,path={folder}/qga.sock,server=on,wait=off,id=qga", "-device", "virtio-serial",
            "-device", "virtserialport,chardev=qga,name=org.qemu.guest_agent.0",
            "-serial", f"file:{folder}/serial.log", *extra]


async def overlay(base: Path, disk: Path, size: str | None = None) -> None:
    """A new disk on top of `base`, which is not written to: going back takes a second."""
    made = await asyncio.create_subprocess_exec(
        program("qemu-img"), "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", str(base), str(disk),
        *([size] if size else []), stderr=asyncio.subprocess.PIPE)
    _, error = await made.communicate()
    if made.returncode:
        raise RuntimeError(f"qemu-img: {error.decode(errors='replace').strip()}")


class Channel:
    """Lines of JSON over a Unix socket of QEMU: QMP and the guest agent."""

    def __init__(self, path: str):
        self.path, self.reader, self.writer = path, None, None

    async def open(self) -> None:
        self.reader, self.writer = await asyncio.open_unix_connection(self.path, limit=64 << 20)

    async def send(self, message: dict) -> None:
        self.writer.write(json.dumps(message).encode() + b"\n")
        await self.writer.drain()

    async def answer(self, timeout: float = 30) -> dict:
        """The next answer; events are passed over."""
        end = asyncio.get_running_loop().time() + timeout
        while True:
            line = await asyncio.wait_for(self.reader.readline(), max(0.1, end - asyncio.get_running_loop().time()))
            if not line:
                raise ConnectionError("QEMU closed the socket")
            found = json.loads(line.strip(b"\xff \r\n") or b"{}")
            if "return" in found or "error" in found:
                return found

    async def execute(self, name: str, args: dict | None = None, timeout: float = 30) -> object:
        await self.send({"execute": name} | ({"arguments": args} if args else {}))
        found = await self.answer(timeout)
        if "error" in found:
            raise RuntimeError(f"{name}: {found['error'].get('desc')}")
        return found["return"]

    def close(self) -> None:
        if self.writer:
            self.writer.close()
            self.writer = None


async def qmp(folder: Path) -> Channel:
    channel = Channel(f"{folder}/qmp.sock")
    await channel.open()
    await channel.reader.readline()                                  # the greeting
    await channel.execute("qmp_capabilities")
    return channel


async def guest(folder: Path, script: str, timeout: float) -> tuple[int, str, str]:
    """`script` run as root by the guest agent: the way in while the network of the machine is cut."""
    channel = Channel(f"{folder}/qga.sock")
    await channel.open()
    try:
        ident = int.from_bytes(os.urandom(4), "big")
        await channel.send({"execute": "guest-sync", "arguments": {"id": ident}})
        while (await channel.answer(10)).get("return") != ident:     # what an older connection left
            pass
        pid = (await channel.execute("guest-exec", {
            "path": "/bin/bash", "arg": ["-s"], "input-data": base64.b64encode(script.encode()).decode(),
            "capture-output": True}))["pid"]
        end = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < end:
            done = await channel.execute("guest-exec-status", {"pid": pid})
            if done["exited"]:
                out, error = (base64.b64decode(done.get(key, "")).decode(errors="replace")
                              for key in ("out-data", "err-data"))
                return done.get("exitcode", 128 + done.get("signal", 0)), out, error
            await asyncio.sleep(0.5)
        return 124, "", f"timed out after {timeout:.0f} s"
    finally:
        channel.close()


def png(ppm: Path, to: Path) -> Path:
    """QEMU 6.2 writes a picture only as PPM."""
    raw = ppm.read_bytes()
    words, at = [], 0
    while len(words) < 4:                                            # P6, width, height, 255
        while raw[at:at + 1].isspace():
            at += 1
        start = at
        while not raw[at:at + 1].isspace():
            at += 1
        words.append(raw[start:at])
    width, height = int(words[1]), int(words[2])
    pixels, row = raw[at + 1:], width * 3
    lines = b"".join(b"\0" + pixels[y * row:(y + 1) * row] for y in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + kind + data + struct.pack("!I", zlib.crc32(kind + data))

    to.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0))
                   + chunk(b"IDAT", zlib.compress(lines, 6)) + chunk(b"IEND", b""))
    return to
