"""net.wifi.join and net.hotspot.*: profiles with a password. The name of the network and the password go into a file
of NetworkManager's own folder in memory (/run, root 0600), never into an argument that every user of the PC can read.

The profile is made without `autoconnect`, so what is left of a cut attempt does nothing and is gone after a restart;
Keep switches that on and saves it on the disk."""
import re
import uuid as uuids

from vpc.common.protocol import VpcError, unb64u

from . import nm, nmcli
from .common import out, write
from .putback import MEMORY

HOTSPOT = "vpc-hotspot"


def _line(value: str) -> str:
    """Strangers choose the names of networks: without line breaks and other control characters."""
    return "".join(letter for letter in value if letter.isprintable())


def _text(value: str) -> str:
    """A value of a keyfile: one line, whose backslashes and blanks at the edges survive."""
    return re.sub(r"^ +| +$", lambda blanks: "\\s" * len(blanks[0]), _line(value).replace("\\", "\\\\"))


def keyfile(uuid: str, name: str, ssid: bytes, security: dict[str, str], hidden: bool = False,
            ap: bool = False) -> bytes:
    """security: the entries of [wifi-security], none for an open network. An SSID is any 32 bytes, so as numbers."""
    method = "shared" if ap else "auto"
    parts = {"connection": {"id": _text(name) or "Wi-Fi", "uuid": uuid, "type": "wifi", "autoconnect": "false"},
             "wifi": {"mode": "ap" if ap else "infrastructure", "ssid": "".join(f"{byte};" for byte in ssid),
                      **({"hidden": "true"} if hidden else {})},
             "wifi-security": {key: _text(value) for key, value in security.items()},
             "ipv4": {"method": method}, "ipv6": {"method": "ignore" if ap else "auto"}}
    return "\n".join(f"[{part}]\n" + "".join(f"{key}={value}\n" for key, value in entries.items())
                     for part, entries in parts.items() if entries).encode()


def _password(secret: dict, what: str = "The password") -> str:
    password = secret.get("password")
    if not isinstance(password, str) or not re.fullmatch(r"[ -~]{8,63}|[0-9a-fA-F]{64}", password):
        raise VpcError("bad_args", f"{what} of a Wi-Fi network has 8 to 63 plain characters.")
    return password


async def _security(rctx, iface: str, ssid: bytes, hidden: bool, secret: dict) -> dict[str, str]:
    """What the network asks for, as it says itself. A hidden one says nothing: then the password decides."""
    text = await out(rctx, ["nmcli", "-t", "-f", "SSID-HEX,SECURITY", "device", "wifi", "list", "ifname", iface,
                            "--rescan", "no"])
    rows = [nmcli.fields(line) for line in text.splitlines()]
    seen = {word for row in rows if len(row) == 2 and row[0].lower() == ssid.hex() for word in (row[1] or "--").split()}
    if not seen:
        if not hidden:
            raise VpcError("not_found", "That network is out of reach.")
        return {"key-mgmt": "wpa-psk", "psk": _password(secret)} if secret.get("password") else {}
    if "802.1X" in seen:
        raise VpcError("not_supported", "That network wants a user and a certificate. Join it on the live screen.")
    if seen & {"WPA1", "WPA2"}:                 # with WPA3 beside it NetworkManager takes the better one by itself
        return {"key-mgmt": "wpa-psk", "psk": _password(secret)}
    if "WPA3" in seen:
        return {"key-mgmt": "sae", "psk": _password(secret)}
    if seen <= {"--", "OWE", "OWE-TM"}:
        if secret.get("password"):              # somebody may have opened a network with the name of his own
            raise VpcError("refused", "That network is open and takes no password.")
        return {"key-mgmt": "owe"} if "OWE" in seen else {}
    raise VpcError("not_supported", "That network uses an old protection that is none any more.")


async def _try(rctx, what: str, port, uuid: str, data: bytes, keep=None) -> dict:
    path = f"{MEMORY}/vpc-{uuid}.nmconnection"

    async def apply() -> None:
        await out(rctx, ["mkdir", "-p", "-m", "0755", "--", MEMORY])
        await write(rctx, path, data, 0o600)
        await out(rctx, ["nmcli", "connection", "load", path], said="NetworkManager did not take the network.")
        await nm.up(rctx, uuid, port.iface)
    return await nm.change(rctx, what, [port.iface], apply, [
        nm.back("gone", uuid), nm.back("port", port.iface, port.uuid or "-")], keep=keep, new_profiles=True)


async def join(rctx, args: dict, secret: dict) -> dict:
    nm.settled(rctx)
    try:
        ssid = unb64u(args["ssid"])
    except ValueError:
        ssid = b""
    if not 0 < len(ssid) <= 32:
        raise VpcError("bad_args", "That is no name of a network.")
    port = await nm.wifi(rctx)
    security = await _security(rctx, port.iface, ssid, args["hidden"], secret)
    uuid, name = str(uuids.uuid4()), ssid.decode("utf-8", "replace")

    async def keep() -> None:
        await nm.call(rctx, ["nmcli", "connection", "modify", "uuid", uuid, "connection.autoconnect", "yes"])
    return await _try(rctx, f"Wi-Fi {_line(name)}", port, uuid,
                      keyfile(uuid, name, ssid, security, args["hidden"]), keep)


async def hotspot(rctx, args: dict, secret: dict) -> dict:
    """It stays in memory also after Keep: a PC that starts anew does not open a network by itself."""
    nm.settled(rctx)
    ssid = args["ssid"].encode()
    if not 0 < len(ssid) <= 32 or not args["ssid"].isprintable():
        raise VpcError("bad_args", "The hotspot needs a name of at most 32 characters. One with an accent counts "
                                   "twice, a symbol up to four times.")
    password, port = _password(secret), await nm.wifi(rctx)
    if await nm.only_wifi(rctx):
        raise VpcError("not_supported", f"Wi-Fi is the only link of {rctx.config.pc}. A hotspot needs a cable.")
    uuid = str(uuids.uuid4())
    security = {"key-mgmt": "wpa-psk", "psk": password, "proto": "rsn;", "pairwise": "ccmp;", "group": "ccmp;"}
    return await _try(rctx, "Hotspot", port, uuid, keyfile(uuid, HOTSPOT, ssid, security, ap=True))


async def hotspot_stop(rctx, args: dict, secret: dict) -> None:
    """Ours is thrown away, also one from before that no longer runs; one that he made himself is only ended."""
    nm.settled(rctx)
    await nm.wifi(rctx)
    stopped = False
    for found in (await nm.profiles(rctx)).values():
        if found.type in nmcli.WIFI and (found.active or found.name == HOTSPOT):
            mode = (await nm.values(rctx, found.uuid, ["802-11-wireless.mode"]))["802-11-wireless.mode"]
            if mode == "ap":
                word = ["delete"] if found.name == HOTSPOT else ["down"]
                await nm.direct(rctx, ["nmcli", "connection", *word, "uuid", found.uuid])
                stopped = stopped or found.active
    if not stopped:
        raise VpcError("not_found", "No hotspot is running.")
