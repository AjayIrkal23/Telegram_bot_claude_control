"""files.places: what the Files tab offers at its top, in this order."""
import os

import chatfiles  # the bot's own module: which folder the desktop calls Downloads

from ...common.files.paths import shown


def places(roots: list[str]) -> dict:
    home, downloads = os.path.expanduser("~"), str(chatfiles.downloads())
    rows = [("home", "Home", home), *(("projects", os.path.basename(root.rstrip("/")) or root, root) for root in roots),
            ("downloads", os.path.basename(downloads), downloads)]
    found = [{"id": kind, "name": shown(name), "path": shown(path)} for kind, name, path in rows if os.path.isdir(path)]
    return {"rows": [*found, {"id": "trash", "name": "Trash"}, {"id": "drives", "name": "Drives"},
                     {"id": "root", "name": "/", "path": "/"}]}
