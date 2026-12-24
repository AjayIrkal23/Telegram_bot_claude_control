"""Names for files that come from outside (contracts 22.3): one that the file code accepts, and one that is free."""
import os
import re
import unicodedata

LONGEST = 200                           # bytes; leaves room for " (2)" and for the name of the part file
JOINERS = "\u200c\u200d"                # hold letters and emoji together; every other invisible character goes


def clean_name(name: str) -> str:
    """The last part of a path, as a plain visible file name. A dash at the beginning goes like the dots do: a program
    that somebody starts with `*` in this folder would read it as an option."""
    last = re.split(r"[/\\]", name)[-1]
    # Cc control, Cf direction marks and other invisible ones, Cs half a character, Zl and Zp line breaks
    seen = "".join(c for c in last if c in JOINERS or unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Zl", "Zp"))
    return _short(re.sub(r"^[\s.\-" + JOINERS + "]+", "", seen).rstrip()) or "file"


def _short(name: str) -> str:
    if len(name.encode()) <= LONGEST:
        return name
    stem, ending = os.path.splitext(name)
    if len(ending.encode()) > LONGEST // 4:                 # no ending, only a dot somewhere in a long name
        stem, ending = name, ""
    return stem.encode()[:LONGEST - len(ending.encode())].decode(errors="ignore").rstrip() + ending


def free_name(folder: str, name: str) -> str:
    """`name`, or "name (2).ext" and so on when there is something with that name. Whoever saves under it still must not
    replace anything: the name may be taken in the next moment."""
    stem, ending = os.path.splitext(name)
    number, free = 1, name
    while os.path.lexists(os.path.join(folder, free)):
        number += 1
        free = f"{stem} ({number}){ending}"
    return free
