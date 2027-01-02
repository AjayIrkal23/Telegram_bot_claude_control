"""Keys of an X keyboard that nobody uses, lent to letters that the layout lacks. The map of the keys belongs to the
whole desktop: other children of ours lend keys of it too, and another layout takes them all back. So a key is claimed
before it gets a letter, and what it means now is asked again before each text."""
import collections
import itertools

from .loop import GLib
from .stamp import Claims
from .xlib import learn, symbols

MOST = 8                                        # keys of one child, so that others find some too


class Spare:
    def __init__(self, display, keeper):
        self._display, self._keeper = display, keeper
        self._claims = Claims(GLib.get_user_runtime_dir())
        self.lent: collections.OrderedDict = collections.OrderedDict()      # keysym -> key, longest unused first
        self.free: list[int] = []               # keys that are ours and have no letter

    def look(self) -> int:
        """How things stand now, and how many letters can have a key at the same time."""
        now = symbols(self._display)
        self.lent = collections.OrderedDict((symbol, code) for symbol, code in self.lent.items()
                                            if now[code][0] == symbol)
        nobodys = (code for code, means in now.items() if not any(means) and self._claims.take(code))
        self.free = list(itertools.islice(nobodys, MOST - len(self.lent)))
        return len(self.lent) + len(self.free)

    def borrowed(self, code: int) -> bool:
        """Whether its letter comes from one of us and not from the layout: it may have another one in a moment."""
        return code in self.lent.values() or self._claims.others(code)

    def lend(self, symbol: int, needed: set) -> int:
        """The key for it from now on; needed: letters that have to keep theirs. It means the letter after `learn`."""
        if self.free:
            code = self.free.pop(0)
        else:
            code = self.lent.pop(next(one for one in self.lent if one not in needed))
        self.lent[symbol] = code
        return code

    def learn(self, code: int, symbol: int) -> None:
        self._keeper.lent(code, symbol)         # first: we may be killed right after it
        learn(self._display, code, symbol)

    def end(self) -> None:
        """Nobody uses them again, except those that another layout has taken."""
        self.look()
        for code in self.lent.values():
            self.learn(code, 0)
        self.lent.clear()
