"""What the root part and the user's part both do with files. Every file is written beside its place, synced and
renamed, so a cut leaves the old one."""
import base64
import ctypes
import errno
import hashlib
import json
import os
import shutil
import stat
from pathlib import Path

_libc = ctypes.CDLL(None, use_errno=True)


def write(path: Path, data: bytes, mode: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    beside = path.with_name(f".{path.name}.vpc-new")
    beside.unlink(missing_ok=True)
    fd = os.open(beside, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(data)
            os.fchmod(file.fileno(), mode)
            file.flush()
            os.fsync(file.fileno())
        os.replace(beside, path)
    finally:
        beside.unlink(missing_ok=True)


def gone(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink(missing_ok=True)
    elif path.is_dir():
        shutil.rmtree(path)


def folder(path: Path, mode: int) -> None:
    path.mkdir(parents=True, exist_ok=True)
    os.chmod(path, mode)


def copy_tree(source: Path, to: Path) -> None:
    """Folders 0755, files 0644, programs 0755. A single file is copied as one."""
    if source.is_file():
        write(to, source.read_bytes(), 0o755 if source.stat().st_mode & 0o100 else 0o644)
        return
    if not source.is_dir():
        raise FileNotFoundError(errno.ENOENT, "not there", str(source))
    folder(to, 0o755)
    for entry in sorted(source.iterdir()):
        if entry.name == "__pycache__" or entry.is_symlink():
            continue
        copy_tree(entry, to / entry.name)


def exchange(one: Path, other: Path) -> None:
    """Both names trade places in one step (renameat2, RENAME_EXCHANGE): there is no moment without a folder."""
    if _libc.renameat2(-100, os.fsencode(one), -100, os.fsencode(other), 2) != 0:
        raise OSError(ctypes.get_errno(), "could not exchange", str(one))


def mark(path: Path) -> str:
    """Over the names and bytes of every file below: two trees with one mark are the same release."""
    total = hashlib.sha256()
    for entry in sorted(path.rglob("*")):
        if "__pycache__" in entry.parts or not entry.is_file() or entry.is_symlink():
            continue
        total.update(str(entry.relative_to(path)).encode() + b"\0" + hashlib.sha256(entry.read_bytes()).digest())
    return total.hexdigest()


def is_folder(path: Path, number: int) -> bool:
    """Whether `path` is the folder with this inode number: how a second run tells that the exchange has happened."""
    return path.is_dir() and path.stat().st_ino == number


def same(new: Path, path: Path) -> bool:
    """Whether `path` has every file of the release of `new`, whole; older parts of the page beside them are left."""
    told = new / "release.json"
    if not told.is_file():
        return mark(new) == mark(path)
    there = path / "release.json"
    if not there.is_file() or there.read_bytes() != told.read_bytes():
        return False
    return all((path / rel).is_file() and hashlib.sha256((path / rel).read_bytes()).hexdigest() == sha
               for rel, sha in json.loads(told.read_bytes())["files"].items())


def _beside(path: Path) -> tuple:
    return tuple(path.with_name(f"{path.name}.{name}") for name in ("new", "before", "older"))


def _build(path: Path) -> str | None:
    try:
        return json.loads((path / "release.json").read_bytes())["build"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def swap(path: Path, old: int, pair: str | None = None) -> str:
    """`<path>.new` takes the place of `path`, which ends as `<path>.before`; an earlier .before waits as `.older` until
    this run has ended well. `old`: the folder at `path` before the run (0: none), so that a step done twice harms
    nothing. "same": nothing differed. "replaced": .before stays. `pair`: the programs' answer, for the environment."""
    new, before, older = _beside(path)
    if not new.exists():                                # done already, before a cut; "same": nothing was exchanged
        return "same" if old and is_folder(path, old) else "replaced" if is_folder(older, old) else "done" if old else "first"
    if not path.exists():
        os.rename(new, path)
        return "first"
    if not is_folder(new, old):                         # else the two have changed places already
        if pair != "done" and same(new, path):
            gone(new)                                   # .before is never overwritten with the same build
            return "same"
        exchange(new, path)
    if pair in ("same", "replaced") or (_build(path) and _build(new) == _build(path)):  # a repair of damaged files
        gone(older)
        os.rename(new, older)
        return "replaced"
    if before.exists():
        gone(older)
        os.rename(before, older)
    os.rename(new, before)
    return "done"


def swap_back(path: Path, how: str, old: int) -> None:
    new, before, older = _beside(path)
    if how is None:     # killed between the exchange and its note: where the folder of before lies says what happened
        how = "replaced" if is_folder(older, old) else "done" if old else "" if new.exists() else "first"
    if how == "first":
        gone(path)
    elif how == "done":
        if is_folder(before, old):
            gone(new)
            os.rename(before, new)                      # the new one ends where its own way back removes it
        if is_folder(new, old):
            exchange(new, path)
        if older.exists() and not before.exists():
            os.rename(older, before)
    elif how == "replaced":
        if is_folder(older, old):
            exchange(older, path)
        gone(older)
    elif how == "swapped" and is_folder(before, old):
        exchange(before, path)


def swap_before(path: Path, old: int) -> str:
    """`--back`: `<path>.before` and `path` change places."""
    before = path.with_name(path.name + ".before")
    if not before.is_dir():
        return "same"
    if not is_folder(before, old):
        exchange(before, path)
    return "swapped"


def snapshot(path: Path, tree: bool = False) -> dict:
    """What is there now, so that it can be put back byte for byte."""
    try:
        found = path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return {"kind": "none"}
    mode = stat.S_IMODE(found.st_mode)
    if stat.S_ISLNK(found.st_mode):
        return {"kind": "link", "to": os.readlink(path)}
    if stat.S_ISDIR(found.st_mode):
        entries = {one.name: snapshot(one, True) for one in sorted(path.iterdir())} if tree else None
        return {"kind": "dir", "mode": mode, "uid": found.st_uid, "gid": found.st_gid, "entries": entries}
    return {"kind": "file", "mode": mode, "uid": found.st_uid, "gid": found.st_gid,
            "data": base64.b64encode(path.read_bytes()).decode()}


def restore(path: Path, was: dict) -> None:
    kind = was["kind"]
    if kind == "none":
        gone(path)
        return
    if kind == "link":
        gone(path)
        os.symlink(was["to"], path)
        return
    if kind == "dir":
        if was["entries"] is not None:
            gone(path)
        folder(path, was["mode"])
        for name, one in (was["entries"] or {}).items():
            restore(path / name, one)
    else:
        if path.is_dir() and not path.is_symlink():
            gone(path)
        write(path, base64.b64decode(was["data"]), was["mode"])
    if os.geteuid() == 0:                   # into his home too: a link swapped in must not hand its target away
        os.chown(path, was["uid"], was["gid"], follow_symlinks=False)


def env_read(path: Path) -> dict[str, str]:
    """KEY=value lines, the values as they stand."""
    lines = path.read_text("utf-8").splitlines() if path.is_file() else []
    out = {}
    for line in lines:
        key, found, value = line.partition("=")
        if found and not key.lstrip().startswith("#"):
            out[key.strip()] = value
    return out


def _merge(into: dict, set_: dict, add: dict) -> None:
    for key, value in add.items():
        if key not in into:
            into[key] = value
        elif isinstance(value, dict) and isinstance(into[key], dict):
            _merge(into[key], {}, value)
    for key, value in set_.items():
        if isinstance(value, dict) and isinstance(into.get(key), dict):
            _merge(into[key], value, {})
        else:
            into[key] = value


def settings(path: Path, mode: int, set_: dict, add: dict, source: Path | None = None, only: list | None = None,
             drop: tuple = (), also: dict | None = None) -> None:
    """JSON or KEY=value by the ending of the file. `set_` replaces, `add` and the keys of `source` only come when
    they are missing; what a file holds already stays. `also`: a name is added to a list separated by commas."""
    if path.suffix == ".json":
        data = json.loads(path.read_text("utf-8")) if path.is_file() else {}
        _merge(data, set_, add)
        write(path, (json.dumps(data, indent=1) + "\n").encode(), mode)
        return
    lines = path.read_text("utf-8").splitlines() if path.is_file() else []
    have = env_read(path)
    old = env_read(source) if source else {}
    wanted = {k: v for k, v in old.items() if (only is None or k in only) and k not in drop}
    new = {k: v for k, v in (add | wanted).items() if k not in have} | set_      # the old value beats the default
    for key, value in (also or {}).items():
        listed = [one.strip() for one in str(new.get(key, have.get(key, ""))).split(",") if one.strip()]
        new[key] = ",".join(listed if value in listed else [*listed, value])
    for key, value in new.items():
        if any(sign in str(value) for sign in "\r\n\0"):
            raise ValueError(f"{key} holds a line break")
        line = f"{key}={value}"
        at = [i for i, old_line in enumerate(lines)
              if old_line.partition("=")[0].strip() == key and not old_line.lstrip().startswith("#")]
        if at:
            lines[at[-1]] = line
        else:
            lines.append(line)
    write(path, ("\n".join(lines) + "\n").encode(), mode)
