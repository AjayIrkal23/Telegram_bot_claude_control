"""Files: as the user (files.*) and the same as root (rfiles.*)."""
from . import action as a

_PATH = {"path": "path"}
_ITEMS = {"items": "list(path,500)"}
_TYPED = {"typed": "str(255)?"}
_COPY = _ITEMS | {"dest": "path", "overwrite": "bool"}
_LOOKS = ("list", "stat", "search", "du")          # root ones that leave no audit line: contracts 16 omits `read`

_FILES = [
    a("files.list", "U/A", "Browse files", "files",
      _PATH | {"hidden": "bool", "sort": "enum(name|size|mtime)", "desc": "bool", "page": "int(0..100000)"},
      "folder directory", log=False),
    a("files.stat", "U/A", "File properties", "files", _PATH, "info size owner", log=False),
    a("files.read", "U/A", "Read a file", "files",
      _PATH | {"offset": "int", "limit": "int(1..262144)", "tail": "bool"}, "open view text", log=False),
    a("files.places", "U/A", "Places", "files", words="home downloads drives", log=False),
    a("files.preview", "U/A", "Preview a file", "files", _PATH | {"page": "int?"}, "image pdf video", log=False),
    a("files.write", "U/A", "Save a text file", "files", _PATH | {"text": "str(262144)", "sha256": "str(64)"},
      "edit"),
    a("files.mkdir", "U/A", "New folder", "files", _PATH, "directory create"),
    a("files.rename", "U/A", "Rename", "files", _PATH | {"name": "str(255)"}, "file folder name"),
    a("files.copy", "U/A", "Copy", "files", _COPY, "duplicate", job=True),
    a("files.move", "U/A", "Move", "files", _COPY, "cut paste", job=True),
    a("files.trash", "U/A", "Move to the trash", "files", _ITEMS, "delete bin", ask="tap",
      before={"girni": "Move {n} to the trash of {pc}? girni empties the trash every 10 minutes.",
              "*": "Move {n} to the trash of {pc}?"}),
    a("files.trash_list", "U/A", "Trash", "files", words="bin deleted", log=False),
    a("files.restore", "U/A", "Restore from the trash", "files", {"uris": "list(str,500)"}, "undelete"),
    a("files.trash_empty", "U/A", "Empty the trash", "files", words="bin delete", ask="hold",
      before="Empty the trash of {pc}? What lies in it is gone for good."),
    a("files.delete", "U/A", "Delete for good", "files", _ITEMS | _TYPED, "remove", ask="hold",
      before="Delete {n} on {pc} for good?"),
    a("files.chmod", "U/A", "Permissions", "files", _ITEMS | {"mode": "str(4)", "recursive": "bool"} | _TYPED,
      "chmod rights", ask="tap", before="Change the permissions of {n} on {pc}?"),
    a("files.search", "U/A", "Search files", "files", {"root": "path", "q": "str(200)", "content": "bool"},
      "find grep", job=True, log=False),
    a("files.du", "U/A", "Folder sizes", "files", _PATH, "disk usage space", job=True, log=False),
    a("files.upload", "U/A", "Upload", "files",
      {"dir": "path", "name": "str(255)", "size": "int", "mtime": "int", "overwrite": "bool"}, "send to the PC"),
    a("files.download", "U/A", "Download", "files", _ITEMS, "get from the PC zip"),
]


def _as_root(entry: dict) -> dict:
    name = entry["id"].removeprefix("files.")
    return entry | {"id": f"rfiles.{name}", "level": "R", "by": "R", "args": dict(entry["args"]),
                    "title": f"{entry['title']} as root", "log": name not in _LOOKS}


_NOT_AS_ROOT = ("places", "preview", "trash", "trash_list", "restore", "trash_empty")    # the desktop session's

_ONLY_AS_ROOT = ("files.write",)            # as the user the editor saves (code.save); no page asks for this one

ACTIONS = [e for e in _FILES if e["id"] not in _ONLY_AS_ROOT] + [
    _as_root(e) for e in _FILES if e["id"].removeprefix("files.") not in _NOT_AS_ROOT] + [
    a("rfiles.chown", "R/R", "Change the owner", "files",
      _ITEMS | {"owner": "str(64)", "group": "str(64)", "recursive": "bool"} | _TYPED, "chown group", ask="tap",
      before="Change the owner of {n} on {pc}?"),
]
