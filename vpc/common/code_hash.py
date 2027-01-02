"""One hash over a folder of code: vpc-root compares it at each start, and the setup says what it has installed."""
import hashlib
import os
from pathlib import Path


def code_hash(folder: Path) -> str:
    """Over every file below the folder, its name and its bytes. Compiled files do not count."""
    total = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        if "__pycache__" in path.parts or (path.is_dir() and not path.is_symlink()):
            continue
        if path.is_symlink():
            content = os.fsencode(os.readlink(path))
        elif path.is_file():
            content = path.read_bytes()
        else:
            continue
        total.update(hashlib.sha256(os.fsencode(path.relative_to(folder))).digest() + hashlib.sha256(content).digest())
    return total.hexdigest()
