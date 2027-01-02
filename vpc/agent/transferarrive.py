"""Files that another PC of ours sends here (contracts 22.6): uploads with `copy`, `from`, `of` and `all` in the query,
and one row in the book for the whole copy, whichever of its files comes."""

import os

from ..common.protocol import VpcError
from .transferbook import OPEN
from .transfercopy import ID, MOST, number


class Arrivals:
    """What the sender says of itself only stands in the list. Which file may come, and where to, says its address."""

    def __init__(self, book, others):
        self.book, self.others = book, others
        self.stopped: set[str] = set()

    def about(self, request, token) -> dict | None:
        """The copy to which this upload belongs; None for one of the page. `size`: how large the file is there now. The
        address is for the size that the page has read, maybe hours ago: with another one it could never become whole."""
        query = request.query
        if "copy" not in query:
            return None
        if token.root or not ID.fullmatch(query["copy"]) or query.get("from") not in self.others:
            raise VpcError("refused", "That comes from no PC of yours.")
        if "size" in query and number(query["size"], 2**53) != token.file[2]:
            raise VpcError("refused", "It has changed since it was chosen.", {"reason": "changed"})
        of, size = number(query.get("of", ""), MOST), number(query.get("all", ""), 2**53)
        return {"id": query["copy"], "from": query["from"], "of": of, "all": size}

    def begin(self, token, part, folder: str) -> dict:
        copy = token.copy
        old = self.book.rows.get(copy["id"])
        if copy["id"] in self.stopped:
            raise VpcError("refused", "It was stopped here.", {"reason": "stopped"})
        if old and (old.get("peer"), old["dir"]) != (copy["from"], "up"):
            raise VpcError("refused", "That comes from no PC of yours.")
        name, there = part.name, 0
        if old and old["state"] in OPEN:  # another one of its files: the folder is the one that holds all of them
            name, there = old["name"], old["files_done"]
            folder = os.path.commonpath([old.get("_folder", folder), folder])
        row = self.book.begin(
            copy["id"],
            "up",
            name,
            folder,
            copy["all"],
            device=token.label,
            peer=copy["from"],
            files=copy["of"],
            files_done=there,
        )
        row["_folder"] = folder
        row.setdefault("_busy", set()).add(token.id)
        self.move(row, token, part.offset)
        return row

    def move(self, row: dict, token, done: int) -> None:
        self.book.move(row, max(0, row["done"] + done - token.counted))
        token.counted = done

    def ended(self, row: dict, token, state: str) -> None:
        """One of its files has ended; the copy is over with the last one."""
        row["_busy"].discard(token.id)
        if state == "done":
            row["files_done"] += 1
        if row["files_done"] >= row["files"]:
            self.book.end(row, "done")
