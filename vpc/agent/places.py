"""The sockets that have not proven themselves (contracts 29, lines 4 and 7): so many for one address, and when all
places are taken the oldest silent one of the address that holds most of them makes room."""
from collections import Counter


class Slot:
    def __init__(self, places: "Places", house: str):
        self.places, self.house = places, house
        self.ws = None                  # set once it is open: only then it can be closed for another

    def free(self) -> None:
        self.places._give_back(self)


class Places:
    def __init__(self, each: int):
        self.each = each
        self.count: Counter = Counter()             # house -> places that it holds
        self._taken: dict[Slot, None] = {}          # in the order in which they came

    def fits(self, house: str, most: int, spare=lambda house: True) -> bool:
        """Whether `take` would give a place; nothing is cut. A socket of another PC needs a place in two tables, so
        both are asked before one takes."""
        return self.count[house] < self.each and (self.count.total() < most or bool(self._silent(spare)))

    def take(self, house: str, most: int, spare=lambda house: True) -> Slot | None:
        """None: no place. spare(house): whether a silent socket of that house may make room."""
        if not self.fits(house, most, spare):
            return None
        if self.count.total() >= most:
            self._make_room(spare)
        slot = Slot(self, house)
        self._taken[slot] = None
        self.count[house] += 1
        return slot

    def _silent(self, spare) -> list[Slot]:
        return [slot for slot in self._taken if slot.ws is not None and slot.ws.silent and spare(slot.house)]

    def _make_room(self, spare) -> None:
        silent = self._silent(spare)
        most = max(self.count[slot.house] for slot in silent)
        first = next(slot for slot in silent if self.count[slot.house] == most)
        first.free()
        first.ws.cut()

    def _give_back(self, slot: Slot) -> None:
        if slot in self._taken:
            del self._taken[slot]
            self.count[slot.house] -= 1
            if not self.count[slot.house]:
                del self.count[slot.house]
