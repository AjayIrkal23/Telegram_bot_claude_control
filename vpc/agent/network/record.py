"""The record of the traffic (ui-settings.md 1): once a minute, also while nobody looks, the counters of each hardware
port are read and what is new is added to the hour, the day and the month in usage.json. The first reading of a port
only sets the start. After a new boot, or when a counter is smaller than before, what is there counts from 0."""
import logging
import os
import threading
import time
from pathlib import Path

from .. import env as programs
from ..config import read_json, write_json
from . import counters

log = logging.getLogger("vpc.agent")
BOOT = "/proc/sys/kernel/random/boot_id"
EVERY = 60
SAVE_EVERY = 300
KEEP = {"hour": 48, "day": 62, "month": 25}
EARLIEST = 1_750_000_000            # a clock that says less (before mid 2025) has not been set: nothing is counted then


def boot_id() -> str:
    try:
        return Path(BOOT).read_text().strip()
    except OSError:
        return ""


def starts(now: float) -> dict[str, int]:
    """Where the hour, the day and the month of this moment begin, in the time zone of the PC."""
    year, month, day, hour = time.localtime(now)[:4]
    return {"hour": int(time.mktime((year, month, day, hour, 0, 0, 0, 0, -1))),
            "day": int(time.mktime((year, month, day, 0, 0, 0, 0, 0, -1))),
            "month": int(time.mktime((year, month, 1, 0, 0, 0, 0, 0, -1)))}


def _sound(data) -> bool:
    """Whether one can go on counting in it: a single wrong value inside would fail every minute, for good."""
    try:
        buckets = [found for port in data.get("ports", {}).values() for found in port.values()]
        pairs = [*data.get("last", {}).values(), *(pair for found in buckets for pair in found.values())]
        return isinstance(data.get("since", 0), int) and all(int(key) >= 0 for found in buckets for key in found) \
            and all(len(pair) == 2 and all(isinstance(value, int) for value in pair) for pair in pairs)
    except (AttributeError, TypeError, ValueError):
        return False


def _kept(path: str) -> dict:
    """The record of before. One that is damaged is put aside, so that two years of figures are never written over."""
    found = read_json(path, None)
    if found is not None and _sound(found):
        return found
    try:
        os.replace(path, f"{path}.damaged")
        log.error("the record of the traffic was damaged: it is now %s.damaged, and a new one begins", path)
    except FileNotFoundError:
        pass                                                        # the first start
    except OSError as error:
        log.error("the damaged record of the traffic cannot be put aside (%s)", type(error).__name__)
    return {}


class Record:
    def __init__(self, path: str, clock, read=counters.counters, boot=boot_id):
        self.path, self.clock, self.read, self.boot = path, clock, read, boot
        self.data = _kept(path)
        self.lock = threading.Lock()    # the loop counts in one thread while a page reads and the end saves in others

    def tick(self) -> None:
        now, counts, boot = self.clock.now(), self.read(), self.boot()
        if now >= EARLIEST:
            with self.lock:
                self._count(now, counts, boot)

    def _count(self, now: float, counts: dict, boot: str) -> None:
        self.data.setdefault("since", int(now))
        last, ports = self.data.setdefault("last", {}), self.data.setdefault("ports", {})
        if self.data.get("boot") not in (None, boot):
            last.update(dict.fromkeys(last, (0, 0)))    # all counters began again, also of a port that is not there yet
        self.data["boot"] = boot
        where = starts(now)
        for iface, current in counts.items():
            before = last.get(iface)
            last[iface] = list(current)
            if before is None:
                continue
            new = [value - old if value >= old else value for value, old in zip(current, before)]
            port = ports.setdefault(iface, {})
            for period, start in where.items():
                buckets = port.setdefault(period, {})
                bucket = buckets.setdefault(str(start), [0, 0])
                bucket[0] += new[0]
                bucket[1] += new[1]
                # those of a clock that ran ahead do not count here, or they would push out every new one
                for key in sorted((key for key in buckets if int(key) <= start), key=int)[:-KEEP[period]]:
                    del buckets[key]

    def save(self) -> None:
        with self.lock:
            write_json(self.path, self.data)

    def history(self, iface: str, period: str) -> dict:
        """A row that a clock running ahead has left is not shown; it is not deleted, for the clock may be what is
        wrong now."""
        now = int(self.clock.now())
        with self.lock:
            buckets = self.data.get("ports", {}).get(iface, {}).get(period, {})
            since = self.data.get("since")
            return {"since": since and min(since, now),
                    "rows": [{"start": int(key), "rx": buckets[key][0], "tx": buckets[key][1]}
                             for key in sorted(buckets, key=int) if int(key) <= now + 3600]}


async def keep_up(record: Record, sleep) -> None:
    """The loop of the agent. Files are read and written in a thread: nothing may hold up the event loop."""
    since_saved = 0
    while True:
        try:
            await programs.in_thread(record.tick)
            if since_saved >= SAVE_EVERY:
                await programs.in_thread(record.save)
                since_saved = 0
        except Exception:                   # a full disk for a while must not end the record for good
            log.exception("the record of the traffic missed a minute")
        await sleep(EVERY)
        since_saved += EVERY
