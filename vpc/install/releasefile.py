"""The release (contracts 28.1). One reader for the three layouts: the package, what install.sh unpacked, and an
installed /opt/vpc. The package keeps `opt/` apart from `install/` and the two requirement files."""
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

DAMAGED = "This file is damaged. Download it again."
BUILD = re.compile(r"\d{4}-\d\d-\d\d\.\d{1,4}")
BESIDE = ("install/", "requirements-")          # not below opt/ in the package


class Damaged(Exception):
    def __init__(self, what: str = DAMAGED):
        super().__init__(what)


@dataclass(frozen=True)
class Release:
    build: str
    root: Path
    files: dict[str, str]          # path below /opt/vpc -> sha256
    changes: list

    def path(self, rel: str) -> Path:
        return where(self.root, rel)


def where(root: Path, rel: str) -> Path:
    """Where the file that will be /opt/vpc/<rel> lies below `root`."""
    if (root / "opt").is_dir() and not rel.startswith(BESIDE):
        return root / "opt" / rel
    return root / rel


def plain(rel: str) -> bool:
    return bool(rel) and not rel.startswith("/") and all(part not in ("", ".", "..") for part in rel.split("/"))


def digest(path: Path) -> str:
    total = hashlib.sha256()
    with open(path, "rb") as file:
        while block := file.read(1 << 20):
            total.update(block)
    return total.hexdigest()


def release(root: Path) -> Release:
    """Checks every sum of release.json; raises Damaged."""
    root = Path(root)
    try:
        told = json.loads((root / "release.json").read_text("utf-8"))
        build, files = told["build"], told["files"]
        if not BUILD.fullmatch(build) or not isinstance(files, dict) or not files:
            raise Damaged()
        for rel, sha in files.items():
            path = where(root, rel)
            if not plain(rel) or path.is_symlink() or digest(path) != sha:
                raise Damaged()
        changes = json.loads(where(root, "vpc/changes.json").read_text("utf-8"))
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise Damaged() from error
    return Release(build, root, dict(files), changes)
