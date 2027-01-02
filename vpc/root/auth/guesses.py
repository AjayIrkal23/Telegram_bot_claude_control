"""Who may still try (contracts 25.2, 25.4, 5.3): the counters of the web login in guesses.json, each try on the disk
before anything is checked, and the 8 digits from his phone. Times are of Clock.now()."""
import copy
import hmac
import json
import secrets
import time

from vpc.common.protocol import VpcError

from .. import store

TEN_MINUTES, HOUR, DAY = 600, 3600, 86400
# wrong ones within so many seconds
UNKNOWN = ((5, TEN_MINUTES), (20, DAY))         # one address (IPv6: one /64)
ALL = ((60, HOUR), (300, DAY))                  # all that are unknown together
KNOWN = ((10, TEN_MINUTES), (60, DAY))          # a browser that signed in before, or an address that we know
FIRST_PINS = 6                                  # a day, from all browsers that never had a right PIN (25.4)
PLACES, WINDOW_TRIES = 5000, 10
SHAPE = {"places": dict, "devices": dict, "all": list, "told": int, "first": dict, "shut": (int, float)}
EMPTY = {"places": {}, "devices": {}, "all": [], "told": 0, "first": {}, "shut": 0}


class Window:
    """The 8 digits that he reads on his phone: for ten minutes they say that it is he who asks, for one place of his.
    They give no access, only tries of their own."""

    def __init__(self, clock):
        self.clock, self.code, self.end, self.left, self.place = clock, "", 0.0, 0, None

    def open(self) -> dict:
        self.code, self.end = f"{secrets.randbelow(10**8):08d}", self.clock.now() + TEN_MINUTES
        self.left, self.place = WINDOW_TRIES, None
        return {"until": self.clock.to_wall(self.end), "code": self.code}

    def fits(self, code: str | None, place: str) -> bool:
        """Takes one of its tries. It belongs to the place that used it first."""
        if not code or self.end <= self.clock.now() or self.left <= 0 or self.place not in (None, place) \
                or not hmac.compare_digest(code.encode("utf-8", "replace"), self.code.encode()):
            return False
        self.left, self.place = self.left - 1, place
        return True


class Door:
    """Who may ask to be connected by a number (contracts 5.3). The limits make the number strong, so they hold for
    everybody. But a quarter of each is kept for places from which he has logged in lately, and one other place gets
    only a few: strangers cannot use all of it up for him."""

    def __init__(self, a_day: int, in_ten_minutes: int, at_once: int, from_one_place: int):
        self.a_day, self.in_ten_minutes, self.at_once = a_day, in_ten_minutes, at_once
        self.from_one_place = from_one_place
        self.asked: list[tuple[str, float]] = []    # where the last requests came from, and when

    def share(self, here: str, known: bool, times: list[float], waiting: list, now: float):
        """Takes a `web_begin` or refuses it with `busy`. times: below zero when one began, above zero when its browser
        showed its half; only that counts for the day. waiting: the requests, the oldest first. When every place is
        taken, returns the one that has to go: the oldest that never showed its half."""
        self.asked = [(place, t) for place, t in self.asked if now - t < TEN_MINUTES]
        most = (lambda limit: limit) if known else (lambda limit: limit - limit // 4)
        silent = next((request for request in waiting if not request.number), None)
        full = len(waiting) >= most(self.at_once)
        if (sum(t > 0 for t in times) >= most(self.a_day)
                or sum(t < 0 and now + t < TEN_MINUTES for t in times) >= most(self.in_ten_minutes)
                or (full and not silent)):
            raise VpcError("busy", "Too many browsers have asked. Try again in ten minutes, or connect with a code.")
        if not known and sum(place == here for place, _ in self.asked) >= self.from_one_place:
            raise VpcError("busy", "Too many browsers have asked from here. Try again in ten minutes.")
        self.asked.append((here, now))
        return silent if full else None


class Guesses:
    def __init__(self, core):
        self.clock, self.path = core.clock, core.store.path("guesses")
        try:
            found = store.read(self.path) or {}
            if any(not isinstance(found[key], SHAPE[key]) for key in SHAPE if key in found):
                raise store.Broken("guesses")
        except store.Broken:    # nobody knows how often somebody tried: unknown places are shut until midnight
            core.store.broken.append("guesses")
            store.Store.set_aside(self.path)
            local = time.localtime(self.clock.now())
            found = {"shut": time.mktime((local.tm_year, local.tm_mon, local.tm_mday + 1, 0, 0, 0, 0, 0, -1))}
        self.data = {**copy.deepcopy(EMPTY), **found}

    # the limits

    def _over(self, times: list, limits) -> float:
        """Until when somebody with these wrong ones is above a limit; 0 when he is not."""
        now, ends = self.clock.now(), [0.0]
        for most, within in limits:
            recent = sorted(t for t in times if now - t < within)
            if len(recent) >= most:
                ends.append(recent[-most] + within)
        return max(ends)

    def _rows(self, device: str | None, place: str, known: bool) -> list[tuple[list, tuple]]:
        if device:
            return [(self.data["devices"].get(device, []), KNOWN)]
        if known:
            return [(self.data["places"].get(place, []), KNOWN)]
        return [(self.data["places"].get(place, []), UNKNOWN), (self.data["all"], ALL)]

    def check(self, device: str | None, place: str, known: bool) -> None:
        """`busy` for a try above the limits: it is answered at once and nothing is written."""
        rows = self._rows(device, place, known)
        shut = 0.0 if device or known else self.data["shut"]
        until = max(shut, *(self._over(times, limits) for times, limits in rows))
        if until <= self.clock.now():
            return
        whole_day = max(shut, *(self._over(times, limits[1:]) for times, limits in rows))
        if not (device or known) and whole_day >= until:
            raise VpcError("busy", f"New places cannot sign in with the password until {self._at(until)}. Take a code "
                                   "or a number, or allow it for ten minutes on your phone: This app, Web login.",
                           {"why": "day", "until": self.clock.to_wall(until)})
        raise VpcError("busy", f"Too many tries. Wait until {self._at(until)}, or take another way in.",
                       {"why": "minutes", "until": self.clock.to_wall(until)})

    def _at(self, moment: float) -> str:
        then = time.localtime(self.clock.to_wall(moment))
        later = then.tm_yday != time.localtime(self.clock.to_wall(self.clock.now())).tm_yday
        return ("tomorrow, " if later else "") + time.strftime("%H:%M", then)

    def closed_until(self) -> int | None:
        """The moment until which unknown places are shut; None while they are not."""
        until = max(self.data["shut"], self._over(self.data["all"], ALL))
        return self.clock.to_wall(until) if until > self.clock.now() else None

    # counting

    def _write(self, new: dict) -> None:
        now = self.clock.now()
        for key in ("places", "devices", "first"):
            kept = {name: [t for t in times if now - t < DAY] for name, times in new[key].items()}
            latest = sorted((item for item in kept.items() if item[1]), key=lambda item: item[1][-1])
            new[key] = dict(latest[-PLACES:])
        new["all"] = [t for t in new["all"] if now - t < DAY]
        store.write(self.path, json.dumps(new, separators=(",", ":")).encode())     # raises: then nothing is checked
        self.data = new

    def count(self, device: str | None, place: str, known: bool) -> float:
        """The try is written down as a wrong one before it is looked at. Returns what right() takes back."""
        now, new = self.clock.now(), copy.deepcopy(self.data)
        if device:
            new["devices"].setdefault(device, []).append(now)
        else:
            new["places"].setdefault(place, []).append(now)
            if not known:
                new["all"].append(now)
        self._write(new)
        return now

    def right(self, device: str | None, place: str, stamp: float) -> None:
        """It was right: the counters of that browser and that address are empty again."""
        new = copy.deepcopy(self.data)
        new["devices"].pop(device, None)
        new["places"].pop(place, None)
        new["all"] = [t for t in new["all"] if t != stamp]
        self._write(new)

    def clear(self) -> None:
        self._write(copy.deepcopy(EMPTY))

    def wrong_hour(self) -> int:
        return sum(self.clock.now() - t < HOUR for t in self.data["all"])

    def tell(self) -> bool:
        """Whether he has to hear now that unknown places are shut; once a day."""
        today = int(self.clock.now() // DAY)
        if self.data["told"] == today or self._over(self.data["all"], ALL) <= self.clock.now():
            return False
        self._write({**copy.deepcopy(self.data), "told": today})
        return True

    # the first control with the PIN (25.4)

    def first_try(self, device: str) -> int:
        """Counted before the PIN is looked at. Returns how many wrong ones this browser has with this one."""
        now, new = self.clock.now(), copy.deepcopy(self.data)
        if sum(now - t < DAY for times in new["first"].values() for t in times) >= FIRST_PINS:
            raise VpcError("need_phone", "Too many wrong PINs from new browsers today. Confirm this browser on your "
                                         "phone.")
        new["first"].setdefault(device, []).append(now)
        self._write(new)
        return len(new["first"][device])

    def first_right(self, device: str) -> None:
        new = copy.deepcopy(self.data)
        new["first"].pop(device, None)
        self._write(new)
