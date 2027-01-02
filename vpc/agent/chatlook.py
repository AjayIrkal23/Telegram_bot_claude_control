"""What the chat may see of the files of this PC while he allows it (contracts 22.5): places, folders, marked files.

A button of the chat has 64 bytes, so a path goes out as a random word. The words live as long as one yes."""
import os
import secrets
from pathlib import Path

import chatfiles  # the bot's own module, which lies beside the package vpc

from ..common.files.paths import errors, shown
from ..common.protocol import VpcError

PAGE, MOST = 8, 50                      # rows of a page in the chat; files that may be marked


class Look:
    def __init__(self, word: str, config: dict):
        self.word, self.config, self.sending = word, config, False      # word: which yes of vpc-root this belongs to
        self._paths: dict[str, str] = {}
        self._words: dict[str, str] = {}
        self.marked: dict[str, int] = {}        # path -> bytes

    def _name(self, path: str) -> str:
        if path not in self._words:
            self._words[path] = word = secrets.token_urlsafe(6)
            self._paths[word] = path
        return self._words[path]

    def path(self, word) -> str:
        if not isinstance(word, str) or word not in self._paths:
            raise VpcError("not_found", "That list is from before.")
        return self._paths[word]

    # these three read the disk: for a thread

    def view(self, folder: str | None, page: int = 0) -> dict:
        """A page of a folder, or of the places. `up` None: the places are above it."""
        places = self._places()
        rows = [(label, path, True) for path, label in places.items()] if folder is None else [
            (name, os.path.join(folder, name), is_dir) for name, is_dir in _inside(folder)]
        pages = max(1, -(-len(rows) // PAGE))
        page = min(max(page, 0), pages - 1)
        above = None if folder is None or folder in places else os.path.dirname(folder)
        label = places.get(folder) or os.path.basename(folder or "")
        return {"id": folder and self._name(folder), "label": shown(label), "up": above and self._name(above),
                "page": page, "pages": pages,
                "rows": [{"id": self._name(path), "name": shown(name), "type": "dir" if is_dir else "file",
                          "size": 0 if is_dir else _size(path), "marked": path in self.marked}
                         for name, path, is_dir in rows[page * PAGE:(page + 1) * PAGE]],
                "marked": {"n": len(self.marked), "bytes": sum(self.marked.values())}}

    def mark(self, path: str) -> dict:
        """Marks a file or takes the mark off, and shows the page on which it stands."""
        folder, name = os.path.split(path)
        rows = _inside(folder)
        there = (name, False) in rows
        if path in self.marked:
            del self.marked[path]
        elif not there:
            raise VpcError("not_found", "That file is not there any more.")
        elif len(self.marked) >= MOST:
            raise VpcError("refused", f"At most {MOST} files at once.")
        else:
            self.marked[path] = _size(path)
        return self.view(folder, rows.index((name, False)) // PAGE if there else 0)

    def _places(self) -> dict[str, str]:
        """path -> label. Two folders of the same name are two places, and are told apart by where they lie."""
        roots = [root.rstrip("/") or "/" for root in self.config.get("projects_roots") or []]
        places: dict[str, str] = {}
        for label, path in (("Home", str(Path.home())), ("Downloads", str(chatfiles.downloads())),
                            ("From Telegram", chatfiles.folders()[chatfiles.FIRST]),
                            *((os.path.basename(root) or root, root) for root in roots)):
            if path not in places and os.path.isdir(path):
                above = os.path.basename(os.path.dirname(path))         # never the whole path: this goes to Telegram
                places[path] = f"{label} ({above})" if label in places.values() else label
        return places


def _inside(folder: str) -> list[tuple[str, bool]]:
    """(name, is it a folder), folders first. Without what is hidden, and without links: they may lead to it."""
    with errors(), os.scandir(folder) as found:
        rows = [(one.name, one.is_dir(follow_symlinks=False)) for one in found if not one.name.startswith(".")
                and (one.is_dir(follow_symlinks=False) or one.is_file(follow_symlinks=False))]
    return sorted(rows, key=lambda row: (not row[1], row[0].casefold(), row[0]))


def _size(path: str) -> int:
    try:
        return os.lstat(path).st_size
    except OSError:
        return 0
