"""How a program on this PC talks to a machine: commands and files over ssh, and through the guest agent while the
network of the machine is cut."""
import asyncio
import re
import shlex
import socket
from pathlib import Path

from vpc.tests.machines import qemu
from vpc.tests.machines.places import HOME

NAME = re.compile(r"[a-z_][a-z0-9_-]*")
SSH = ("-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
       "-o", "BatchMode=yes", "-o", "ConnectTimeout=8")


def key() -> Path:
    return HOME / "key/id_ed25519"


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def shell(user: str) -> str:
    """The shell that reads a command from its input, for a user with the bus of his session."""
    if user == "root":
        return "bash -s"
    if not NAME.fullmatch(user):
        raise ValueError("not a user name")
    run = f"/run/user/$(id -u {user})"
    return (f"cd /tmp && runuser -u {user} -- env HOME=/home/{user} USER={user} XDG_RUNTIME_DIR={run} "
            f"DBUS_SESSION_BUS_ADDRESS=unix:path={run}/bus bash -s")


class Remote:
    """What `Machine` can be told. It sets `port`, the ssh port, and `dir`, the folder of its run."""
    port: int
    dir: Path

    async def _ssh(self, remote: str, data: bytes, timeout: float) -> tuple[int, bytes, str]:
        process = await asyncio.create_subprocess_exec(
            "ssh", "-i", str(key()), "-p", str(self.port), *SSH, "root@127.0.0.1", remote,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            out, error = await asyncio.wait_for(process.communicate(data), timeout)
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()
            return 124, b"", f"timed out after {timeout:.0f} s"
        return process.returncode, out, error.decode(errors="replace")

    async def run(self, cmd: str, user: str = "root", timeout: float = 60) -> tuple[int, str, str]:
        rc, out, error = await self._ssh(shell(user), cmd.encode(), timeout)
        if rc == 255 and ("ssh:" in error or "Connection" in error):     # the network of the machine is cut
            script = cmd if user == "root" else f"{shell(user)} <<'VPC_END'\n{cmd}\nVPC_END"
            return await qemu.guest(self.dir, script, timeout)
        return rc, out.decode(errors="replace"), error

    async def _move(self, remote: str, data: bytes = b"") -> bytes:
        rc, out, error = await self._ssh(remote, data, 600)
        if rc:
            raise RuntimeError(f"{remote}: {error.strip()}")
        return out

    async def put(self, here: Path, there: str) -> None:
        """`there` becomes the file, or the folder with the content of `here`; it belongs to root."""
        target = shlex.quote(there)
        if Path(here).is_dir():
            packed = await asyncio.create_subprocess_exec("tar", "-C", str(here), "-c", ".",
                                                          stdout=asyncio.subprocess.PIPE)
            data, _ = await packed.communicate()
            await self._move(f"mkdir -p {target} && tar -x --no-same-owner -C {target}", data)
        else:
            await self._move(f"mkdir -p \"$(dirname {target})\" && cat > {target}", Path(here).read_bytes())

    async def get(self, there: str, here: Path) -> None:
        source, here = shlex.quote(there), Path(here)
        here.parent.mkdir(parents=True, exist_ok=True)
        rc, _, _ = await self._ssh(f"test -d {source}", b"", 30)
        if rc:
            here.write_bytes(await self._move(f"cat {source}"))
            return
        here.mkdir(exist_ok=True)
        data = await self._move(f"tar -C {source} -c .")
        unpacked = await asyncio.create_subprocess_exec("tar", "-C", str(here), "-x", stdin=asyncio.subprocess.PIPE)
        await unpacked.communicate(data)
