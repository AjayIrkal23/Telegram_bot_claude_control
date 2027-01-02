"""Runs in a test machine as the user. Says as JSON where its Firefox stands in the pages of the setup, read through the
desktop's accessibility: {"title", "focused": [role, name], "buttons", "links", "text"}; "" when no page is on show."""
import json

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi  # noqa: E402

SUFFIX = " · Docketrun Assist"


def has(node, state) -> bool:
    return node.get_state_set().contains(state)


def children(node):
    for number in range(node.get_child_count()):
        child = node.get_child_at_index(number)
        if child is not None:
            yield child


def document(node, depth: int = 0):
    """The page of ours that is on show; the tabs behind it are not showing."""
    try:
        if node.get_role_name() == "document web":
            return node if has(node, Atspi.StateType.SHOWING) and (node.get_name() or "").endswith(SUFFIX) else None
        for child in children(node) if depth < 40 else ():
            found = document(child, depth + 1)
            if found:
                return found
    except Exception:  # noqa: BLE001 - a node that went away while it was read
        return None
    return None


def read(node, said: dict, depth: int = 0) -> None:
    try:
        if depth > 40 or not has(node, Atspi.StateType.VISIBLE):
            return
        role, name = node.get_role_name(), node.get_name() or ""
        if has(node, Atspi.StateType.FOCUSED):
            said["focused"] = [role, name]
        if role in ("push button", "button"):                # the second name is that of at-spi 2.53 and later
            said["buttons"].append(name)
        if role == "link" and node.get_hyperlink():
            said["links"].append(node.get_hyperlink().get_uri(0))
        try:
            words = Atspi.Text.get_text(node, 0, -1)
        except Exception:  # noqa: BLE001 - not every node holds text
            words = ""
        words = words.replace("￼", " ").strip() or ("" if node.get_child_count() else name)
        if words:
            said["text"].append(words)
        for child in children(node):
            read(child, said, depth + 1)
    except Exception:  # noqa: BLE001 - as above
        return


def main() -> None:
    desktop = Atspi.get_desktop(0)
    for app in children(desktop):
        if "firefox" not in (app.get_name() or "").lower():
            continue
        page = document(app)
        if page:
            said = {"title": page.get_name()[:-len(SUFFIX)], "focused": None, "buttons": [], "links": [], "text": []}
            read(page, said)
            said["text"] = " ".join(said["text"])
            print(json.dumps(said))
            return


main()
