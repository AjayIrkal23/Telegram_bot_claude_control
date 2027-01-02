"""From which addresses a paired device has logged in lately (contracts 7). A quarter of the places before the login is
kept for these, so that strangers cannot take them all. The file holds addresses, ids of devices and times, no more."""
import ipaddress
import logging
import os

from ..common.protocol import VpcError
from .config import read_json, write_json

log = logging.getLogger("vpc.agent")
LATELY = 30 * 86400
MOST = 200                              # addresses
ANEW = 3600                             # seconds until a login from the same address is written down again
COMPARE = 60                            # seconds between two looks what is over: too old, or the device is removed


def household(addr: str) -> str:
    """The address without its port; of IPv6 the network, because one visitor has all of its addresses."""
    host = addr.rpartition(":")[0].strip("[]") if addr.count(":") == 1 or addr.startswith("[") else addr
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host
    return str(ip) if ip.version == 4 else str(ipaddress.ip_network((ip, 64), strict=False))


class Known:
    def __init__(self, app):
        self.app, self.path = app, os.path.join(app.state_dir, "known.json")
        found = read_json(self.path, {})
        # {household: {device: time of its last login}}, the newest household last
        self._houses = {house: {device: at for device, at in times.items() if type(at) in (int, float)}
                        for house, times in found.items() if isinstance(times, dict)} if isinstance(found, dict) else {}
        self._looked = -1e9
        app.door.tell(list(self._houses))

    def has(self, house: str) -> bool:
        return house in self._houses            # what is too old has been dropped by _compare

    def add(self, addr: str, device: str) -> None:
        """This device has just logged in from there."""
        house, now = household(addr), self.app.clock.now()
        times = self._houses.get(house, {})
        if self.app.off or not house or 0 <= now - times.get(device, float("-inf")) < ANEW:
            return
        self._houses.pop(house, None)
        self._houses[house] = times | {device: max(now, times.get(device, now))}    # a clock may start out behind
        while len(self._houses) > MOST:
            del self._houses[next(iter(self._houses))]
        self._changed()

    def clear(self) -> None:
        if self._houses:
            self._houses = {}
            self._changed()

    def look(self) -> None:
        """Called once a second. vpc-root sends no event for the removal of a device that is not connected."""
        now = self.app.clock.mono()
        if self._houses and self.app.root.up and now - self._looked >= COMPARE:
            self._looked = now
            self.app.spawn(self._compare())

    async def _compare(self) -> None:
        try:
            paired = {row["id"] for row in (await self.app.root.call("admin", cmd="devices"))["rows"]}
        except VpcError:
            return
        now = self.app.clock.now()
        left = {house: {device: at for device, at in times.items() if device in paired and now - at < LATELY}
                for house, times in self._houses.items()}
        left = {house: times for house, times in left.items() if times}
        if left != self._houses:
            self._houses = left
            self._changed()

    def _changed(self) -> None:
        """To the door and to the disk. One that is full must not keep him out."""
        self.app.door.tell(list(self._houses))
        try:
            if self._houses:
                write_json(self.path, self._houses)
            elif os.path.exists(self.path):
                os.unlink(self.path)
        except OSError as error:
            log.error("%s cannot be written (%s)", self.path, type(error).__name__)
