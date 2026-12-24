"""What nmcli 1.54.3 and ip print on mercy, recorded on 23 December 2026; names of networks and some ids changed. girni
(1.36.6) has the same lines with its own ports."""

import base64
import json

import pytest

from vpc.root.verbs import nmcli
from vpc.root.verbs.wifi import RFKILL
from vpc.tests.fixtures.rootparts import DEVICE, POINT, states

HOME = "d06b0a48-345b-489e-b09e-4d95e6cba49a"
CAFE = "62dacbe2-9149-4577-82fc-ec6c8a29cdec"
CABLE = "538116d1-bd7d-39ec-bd21-28583b122638"
WG = "4f08c9e6-92c9-395f-b774-0ffcc4dde86f"
OVPN = "fbb7db0f-2ce5-3623-b966-c711ec3302c9"
SPOT = "9d83c2cf-7852-4421-8e82-17caf8c8544f"
NOBODY = "00000000-0000-4000-8000-000000000000"


def profiles(home="wlp13s0", cable="", wg="", cafe="", more="") -> dict:
    """A name may hold what nmcli has to escape, and what would be a tag in a page."""

    def row(uuid, kind, iface, name, auto="yes"):
        return f"{uuid}:{kind}:{'yes' if iface else 'no'}:{iface}:{auto}:{name}\n"

    return {
        "argv": nmcli.PROFILES,
        "out": row(HOME, "802-11-wireless", home, r"Home\: 5\\G")
        + row("e6029b8d-591c-4410-a55e-dd8ce85e2c5c", "bridge", "docker0", "docker0")
        + row("17211cdc-f529-4d4d-8bd2-60a5fe7d0ced", "loopback", "lo", "lo")
        + row(CAFE, "802-11-wireless", cafe, "<img src=x>")
        + row(CABLE, "802-3-ethernet", cable, "Wired connection 1")
        + row(WG, "wireguard", wg, "wg0", "no")
        + row(OVPN, "vpn", "", "office", "no")
        + more,
    }


def ports(wifi=f"connected:{HOME}", cable="unavailable:") -> dict:
    """wifi "" is a PC without the card, as girni."""
    return {
        "argv": nmcli.PORTS,
        "out": (f"wlp13s0:wifi:{wifi}\n" if wifi else "")
        + "docker0:bridge:connected (externally):e6029b8d-591c-4410-a55e-dd8ce85e2c5c\n"
        "lo:loopback:connected (externally):17211cdc-f529-4d4d-8bd2-60a5fe7d0ced\n"
        "p2p-dev-wlp13s0:wifi-p2p:disconnected:\n"
        f"enp12s0:ethernet:{cable}\n",
    }


def routes(*devices) -> list[dict]:
    rows = [{"dst": "default", "gateway": "192.168.29.1", "dev": d, "protocol": "dhcp", "metric": 600} for d in devices]
    return [{"argv": nmcli.ROUTES[0], "out": json.dumps(rows)}, {"argv": nmcli.ROUTES[1], "out": "[]"}]


def radio(on=True) -> dict:
    return {"argv": ["nmcli", "-t", "-f", "WIFI", "radio"], "out": "enabled\n" if on else "disabled\n"}


def blocked(bluetooth="unblocked") -> dict:
    found = [("bluetooth", "hci0", bluetooth), ("wlan", "phy0", "unblocked")]
    rows = [{"id": i, "type": t, "device": d, "soft": s, "hard": "unblocked"} for i, (t, d, s) in enumerate(found)]
    return {"argv": RFKILL, "out": json.dumps({"rfkilldevices": rows})}


def shown(uuid, **values) -> dict:
    """`nmcli -t -f ... connection show uuid`: written as name__part, `_` in a name as `-`."""
    names = {name.replace("__", ".").replace("_", "-"): value for name, value in values.items()}
    return {
        "argv": ["nmcli", "-t", "-f", ",".join(names), "connection", "show", "uuid", uuid],
        "out": "".join(f"{name}:{value}\n" for name, value in names.items()),
    }


# mercy as it is: Wi-Fi alone. And with a cable beside it
ALONE = [DEVICE, POINT, profiles(), ports(), *routes("wlp13s0"), radio(), blocked()]
BOTH = [
    DEVICE,
    POINT,
    profiles(cable="enp12s0"),
    ports(cable=f"connected:{CABLE}"),
    *routes("enp12s0", "wlp13s0"),
    radio(),
    blocked(),
]
# girni: one cable, no Wi-Fi card
WIRED = [
    DEVICE,
    POINT,
    profiles(home="", cable="enp12s0"),
    ports(wifi="", cable=f"connected:{CABLE}"),
    *routes("enp12s0"),
]

_READS = [nmcli.PROFILES, nmcli.PORTS, *nmcli.ROUTES, radio()["argv"], RFKILL]


def writes(it) -> list[list[str]]:
    """The commands that change something, without the arming and the reading."""
    return [
        argv
        for argv in it.argvs()
        if argv not in _READS and argv[0] not in ("busctl", "systemd-run", "systemctl") and argv[1:3] != ["-t", "-f"]
    ]


async def made(it) -> None:
    """Waits until the change is applied and waits for Keep."""
    await it.settle(lambda: states(it)[-1:] == ["pending"])


@pytest.fixture
def written():
    """written(it) is what is written to files of the system, path -> (bytes, mode): in test mode only the paths are
    written down."""
    found = {}

    def watch(it):
        def restore(path, b64, mode):
            found[path] = (base64.b64decode(b64), mode)

        it.core.runner.restore = restore
        return found

    return watch


def note(it) -> dict:
    """pending-<id>.json of the change that waits."""
    (path,) = it.core.config.state_dir.glob("pending-*.json")
    return json.loads(path.read_text())
