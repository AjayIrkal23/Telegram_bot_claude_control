"""files.places: what the Files tab offers at its top, in this order."""
import os

import chatfiles  # the bot's own module: which folder the desktop calls Downloads

from ...common.files.paths import shown


def places(roots: list[str]) -> dict:
    home, downloads = os.path.expanduser("~"), str(chatfiles.downloads())
    rows = [("home", "Home", home), *(("projects", os.path.basename(root.rstrip("/")) or root, root) for root in roots),
            ("downloads", os.path.basename(downloads), downloads)]
    found, seen = [], set()
    for kind, name, path in rows:
        real = os.path.realpath(path)       # one folder is one place: Downloads switched off is the home folder
        if real not in seen and os.path.isdir(path):
            seen.add(real)
            found.append({"id": kind, "name": shown(name), "path": shown(path)})
    return {"rows": [*found, {"id": "trash", "name": "Trash"}, {"id": "drives", "name": "Drives"},
                     {"id": "root", "name": "/", "path": "/"}]}
