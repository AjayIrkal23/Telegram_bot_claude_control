"""The editor: open, save, names, search and differences of a project (contracts 23)."""
from . import action as a

_PATH = {"path": "path"}

ACTIONS = [
    a("code.open", "U/A", "Open in the editor", "files", _PATH, "code edit project", log=False),
    a("code.save", "U/A", "Save from the editor", "files", _PATH | {"text": "str(2097152)", "sha256": "str(64)"},
      "code edit write"),
    a("code.names", "U/A", "Files of a project", "files", {"root": "path"}, "code find", log=False),
    a("code.search", "U/A", "Search in a project", "files",
      {"root": "path", "q": "str(200)", "case": "bool", "word": "bool", "regex": "bool", "only": "list(str,10)"},
      "code find grep", job=True, log=False),
    a("code.diff", "U/A", "What changed in a file", "files", _PATH | {"base": "enum(head|index)"}, "code git diff",
      log=False),
]
