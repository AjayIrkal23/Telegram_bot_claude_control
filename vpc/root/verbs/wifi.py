"""net.wifi.* for networks that are saved, and the radio. Joining a new one stands in join.py."""
import json

from vpc.common.protocol import VpcError

from . import nm, nmcli
from .common import out

RFKILL = ["rfkill", "-J"]
_SECRET = "802-11-wireless-security"


async def scan(rctx, args: dict, secret: dict) -> None:
    port = await nm.wifi(rctx)
    rc, _, err = await rctx.run(["nmcli", "device", "wifi", "rescan", "ifname", port.iface])
    # a scan of seconds ago or one that runs: the list is new anyway
    if rc != 0 and "immediately" not in err and "already scanning" not in err:
        raise VpcError("failed", "The search did not start.")


async def connect(rctx, args: dict, secret: dict) -> dict:
    nm.settled(rctx)
    port, target = await nm.wifi(rctx), await nm.profile(rctx, args["uuid"], nmcli.WIFI)
    if target.active:
        raise VpcError("refused", f"{rctx.config.pc} is on {target.name} already.")

    async def apply() -> None:
        await nm.up(rctx, target.uuid, port.iface)
    return await nm.change(rctx, f"Wi-Fi {target.name}", [port.iface], apply,
                           [nm.back("port", port.iface, port.uuid or "-")])


async def forget(rctx, args: dict, secret: dict) -> dict | None:
    """The one in use is only left at first: until Keep it stays saved, so that the PC finds back to it."""
    nm.settled(rctx)
    port, target = await nm.wifi(rctx), await nm.profile(rctx, args["uuid"], nmcli.WIFI)

    away = ["nmcli", "connection", "delete", "uuid", target.uuid]
    if not target.active:
        return await nm.direct(rctx, away)

    async def apply() -> None:
        await nm.call(rctx, ["nmcli", "-w", "20", "connection", "down", "uuid", target.uuid])

    async def delete() -> None:
        await nm.call(rctx, away)
    iface = target.iface or port.iface             # the card it runs on, which need not be the first one
    return await nm.change(rctx, f"Forgetting {target.name}", [iface], apply,
                           [nm.back("port", iface, target.uuid)], keep=delete)


def _for_qr(text: str) -> str:
    return "".join(f"\\{letter}" if letter in '\\;,:"' else letter for letter in text)


async def share(rctx, args: dict, secret: dict) -> dict:
    """The password leaves only sealed for the phone that asked; the command and its error are never written down."""
    target = await nm.profile(rctx, args["uuid"], nmcli.WIFI)
    names = [f"{_SECRET}.key-mgmt", "802-11-wireless.hidden", f"{_SECRET}.psk", "802-11-wireless.ssid"]
    text = await out(rctx, ["nmcli", "-s", "-t", "-f", ",".join(names), "connection", "show", "uuid", target.uuid],
                     said="NetworkManager did not give the password.")
    found = nmcli.values(text)
    kind, hidden, password, ssid = (found.get(name, "") for name in names)
    kinds = {"wpa-psk": "WPA", "sae": "WPA", "": "nopass", "owe": "nopass"}     # as nmcli writes its own code
    if kind not in kinds or not ssid:
        raise VpcError("not_supported", "This kind of network has no password that could be shared.")
    if kinds[kind] != "nopass" and not password:
        raise VpcError("failed", f"The password of {target.name} is not saved on {rctx.config.pc}.")
    qr = f"WIFI:T:{kinds[kind]};S:{_for_qr(ssid)};" + (f"P:{_for_qr(password)};" if password else "")
    return rctx.reply({"password": password, "qr": qr + ("H:true;;" if hidden == "yes" else ";")})


async def _on(rctx) -> bool:
    return (await out(rctx, ["nmcli", "-t", "-f", "WIFI", "radio"])).strip() == "enabled"


async def _need_on(rctx) -> None:
    if not await _on(rctx):
        raise VpcError("refused", "Wi-Fi is off already.")


async def radio(rctx, args: dict, secret: dict) -> dict | None:
    port = await nm.wifi(rctx)
    if args["on"]:
        await nm.call(rctx, ["nmcli", "radio", "wifi", "on"])
        # nmcli says yes also while a key or a switch of the case keeps it off
        if (await out(rctx, ["nmcli", "-t", "-f", "WIFI-HW", "radio"])).strip() == "disabled":
            raise VpcError("failed", f"A switch or key on {rctx.config.pc} itself keeps Wi-Fi off.")
        return None
    nm.settled(rctx)
    await _need_on(rctx)
    if await nm.only_wifi(rctx):
        raise VpcError("refused", "Wi-Fi is the only link. Use 'Off for a while'.")

    async def apply() -> None:
        await nm.call(rctx, ["nmcli", "radio", "wifi", "off"])
    return await nm.change(rctx, "Wi-Fi off", [], apply, [nm.back("radio", port.uuid or "-")])


async def off_for(rctx, args: dict, secret: dict) -> dict:
    return await _away(rctx, args, "Wi-Fi off", [], [])


async def airplane_for(rctx, args: dict, secret: dict) -> dict:
    """Bluetooth comes back only where it was on before."""
    try:
        found = json.loads(await out(rctx, RFKILL))["rfkilldevices"]
        bluetooth = any(d["type"] == "bluetooth" and d["soft"] == "unblocked" for d in found)
    except (ValueError, KeyError, TypeError):
        raise VpcError("failed", "The state of the radios cannot be read.") from None
    switch = [["rfkill", word, "bluetooth"] for word in ("block", "unblock")] if bluetooth else []
    return await _away(rctx, args, "Flight mode", switch[:1], switch[1:])


async def _away(rctx, args: dict, what: str, more: list[list[str]], undo: list[list[str]]) -> dict:
    """Off for some minutes. Nobody can tap Keep meanwhile, so the timer alone brings it back, whatever happens."""
    nm.settled(rctx)
    port = await nm.wifi(rctx)
    await _need_on(rctx)

    async def apply() -> None:
        for argv in [*more, ["nmcli", "radio", "wifi", "off"]]:
            await out(rctx, argv)
    return {"change": await rctx.guard("timed", what, args["minutes"] * 60, apply=apply,
                                       undo={"run": [nm.back("radio", port.uuid or "-"), *undo]})}
