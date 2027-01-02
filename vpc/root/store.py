"""What vpc-root keeps in /var/lib/vpc. A file is written whole into a spare of the same size and then changes places
with it: a cut write leaves the old one, and on a full disk there is still room, because nothing has to grow.

What cannot be read closes: a broken devices.json pairs nobody, a broken state.json turns the PC off for the app until
root at the PC says otherwise, a broken pin.json is a PIN that nothing matches, never "no PIN yet"."""
import copy
import ctypes
import errno
import json
import os
import stat
from contextlib import contextmanager
from pathlib import Path

from vpc.common.files.paths import explain
from vpc.common.protocol import VpcError

BLOCK = 16384
_EXCHANGE = 2                           # renameat2: RENAME_EXCHANGE
_libc = ctypes.CDLL(None, use_errno=True)

WEB = {"times": [], "wrong": 0, "unanswered": 0, "stop_until": 0, "hold": False, "open_until": 0, "sounds": []}
STATE = {"t": 0, "lead": 0, "off": False, "door": True, "pin_off": False, "pin_known": False, "wrong": {},
         "wrong_pc": [], "web": WEB, "code": "",
         # joining (27.5): the open invitation, the codes of those that ended, this PC's own joining and old name
         "invite": {}, "void": [], "joining": {}, "joined_host": "",
         # the build that a setup has announced (27.6); the host of the last run, and for each peer that has not heard
         # of a new address the one under which it knows this PC (27.8)
         "announced": "", "host": "", "moved": {},
         "lost": {},                    # the PC that listed the others, once taken off (27.1): peerfiles.py
         "chat": []}                    # the messages that Telegram has not taken yet (16, chatkept.py)
DEVICES = {"t": 0, "devices": {}, "passkeys": {}, "user_id": "", "removed": []}


class Broken(Exception):
    """The file is there and cannot be used."""


def _spare(path: Path) -> Path:
    return path.with_name(f".{path.name}.spare")


def _fill(path: Path, data: bytes, mode: int = 0o600) -> None:
    """data at the start of the file, spaces behind it; the file never shrinks, so its room stays its own."""
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open(path, flags, 0o600)
    found = os.fstat(fd)
    if not stat.S_ISREG(found.st_mode) or found.st_uid != os.geteuid() or found.st_nlink != 1:
        # somebody else has a hand on the spare: a new one, or no later write of this file would go through
        os.close(fd)
        os.unlink(path)
        fd = os.open(path, flags | os.O_EXCL, 0o600)
        found = os.fstat(fd)
    try:
        os.fchmod(fd, mode)
        size = max(-(-len(data) // BLOCK) * BLOCK, found.st_size, BLOCK)
        view, at = memoryview(data.ljust(size, b" ")), 0
        while at < size:
            at += os.pwrite(fd, view[at:], at)
        os.fsync(fd)
    finally:
        os.close(fd)


def _sync(folder: Path) -> None:
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _swap(spare: Path, path: Path) -> None:
    here = -100                         # AT_FDCWD
    if _libc.renameat2(here, os.fsencode(spare), here, os.fsencode(path), _EXCHANGE) != 0:
        if ctypes.get_errno() not in (errno.ENOENT, errno.EINVAL, errno.ENOSYS):
            raise OSError(ctypes.get_errno(), "could not swap")
        os.replace(spare, path)         # the first time, or a file system without the exchange


def write(path: Path, data: bytes, mode: int = 0o600) -> None:
    spare = _spare(path)
    try:
        _fill(spare, data, mode)
        _swap(spare, path)
        _sync(path.parent)
    except OSError as error:
        raise explain(error) from None
    try:                                # room for the next time, and nothing of what was there before
        _fill(spare, b"")
    except OSError:
        pass


def read(path: Path) -> dict | None:
    """The object in the file, None when there is no file."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise Broken(path.name) from error
    with open(fd, "rb") as file:
        found = os.fstat(file.fileno())
        if not stat.S_ISREG(found.st_mode) or found.st_uid != os.geteuid() or found.st_mode & 0o022:
            raise Broken(path.name)
        try:
            data = json.loads(file.read())
        except (OSError, ValueError, RecursionError) as error:
            raise Broken(path.name) from error
    if not isinstance(data, dict):
        raise Broken(path.name)
    return data


def _like(data: dict, model: dict) -> dict:
    """The data with every key of the model. A value of another kind than the model's makes the file unusable."""
    out = copy.deepcopy(model)
    for key, value in data.items():
        if key in model:
            kinds = (int, float) if type(model[key]) in (int, float) else type(model[key])
            if not isinstance(value, kinds) or isinstance(value, bool) != isinstance(model[key], bool):
                raise Broken(key)
            out[key] = _like(value, model[key]) if key == "web" else value
    return out


class Store:
    """state and devices in memory, each change written first. No await may stand inside edit()."""

    def __init__(self, folder: Path, clock):
        self.folder, self.clock = folder, clock
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.broken: list[str] = []
        self.devices = self._load("devices", DEVICES) or copy.deepcopy(DEVICES)
        self.state = self._load("state", STATE)
        if self.state is None:
            self.state = copy.deepcopy(STATE)
            if self.broken or self.path("devices").exists():       # there was a state, and it is lost
                self.state.update(off=True, door=False, pin_off=True)
                self.broken = sorted({*self.broken, "state"})
        clock.lead = self.state["lead"]
        clock.start(max(self.state["t"], self.devices["t"]))

    def path(self, name: str) -> Path:
        return self.folder / f"{name}.json"

    def _load(self, name: str, model: dict) -> dict | None:
        try:
            data = read(self.path(name))
            return None if data is None else _like(data, model)
        except Broken:
            self.broken.append(name)
            self.set_aside(self.path(name))
            return None

    @staticmethod
    def set_aside(path: Path) -> None:
        """A file that cannot be read is kept for a look, once, and does not stand in the way."""
        try:
            os.replace(path, path.with_name(f"{path.name}.broken"))
        except OSError:
            pass

    @contextmanager
    def edit(self, name: str, closing: bool = False):
        """A changed copy of state or devices: written, then in force. closing: it only takes something away, so it
        holds in memory also when the disk refuses it."""
        new = copy.deepcopy(getattr(self, name))
        yield new
        new["t"], done = self.clock.now(), False
        try:
            write(self.path(name), json.dumps(new, separators=(",", ":")).encode())
            done = True
        finally:
            if done or closing:
                setattr(self, name, new)

    def edit_quietly(self, name: str, change) -> None:
        """For bookkeeping that nothing rests on: a full disk does not stop what is going on."""
        try:
            with self.edit(name) as new:
                change(new)
        except VpcError:
            pass
