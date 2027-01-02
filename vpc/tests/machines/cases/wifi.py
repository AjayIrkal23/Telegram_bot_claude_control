"""The rows of Wi-Fi (contracts 10.3, 11): the two networks of the simulated radio, which get a DHCP server here, at the
PC's own card. nmcli, iw, rfkill and the clock inside the machine are the proof."""
import base64

from vpc.tests.machines.case import Case, keep, says, sh, until
from vpc.tests.machines.cases.network import on_server, server, uuid_of
from vpc.tests.machines.cases.overview import act, again, change_state, kept, secret_act, told, topic
from vpc.tests.machines.names import WIFI_LOCKED, WIFI_OPEN, WIFI_PASSWORD

# the access point of the machine hands out no address: without one no connection comes up
_DHCP = ("pgrep -f vpc-test-dhcp >/dev/null || { ip addr replace 10.66.0.1/24 dev wlan1; ip addr replace "
         "10.67.0.1/24 dev wlan1_0; dnsmasq --conf-file=/dev/null --port=0 --bind-interfaces --interface=wlan1 "
         "--interface=wlan1_0 --dhcp-option=3 --dhcp-range=10.66.0.10,10.66.0.50 --dhcp-range=10.67.0.10,10.67.0.50 "
         "--pid-file=/run/vpc-test-dhcp.pid; }")
_ACTIVE = "nmcli -t -g GENERAL.CONNECTION device show wlan0 || true"
_RADIO = "nmcli radio wifi"


def ssid(name: str) -> str:
    return base64.urlsafe_b64encode(name.encode()).decode().rstrip("=")


async def saved(world, name: str, password: str = "") -> str:
    """A network that the PC knows already, made at the PC and not in use."""
    secret = f"wifi-sec.key-mgmt wpa-psk wifi-sec.psk {password}" if password else ""
    await sh(world.m, f"{_DHCP}; nmcli connection delete {name} >/dev/null 2>&1; nmcli device wifi rescan; "
                      f"nmcli connection add type wifi con-name {name} ssid {name} ifname wlan0 "
                      f"connection.autoconnect no {secret} >/dev/null", timeout=120)
    return await uuid_of(world.m, name)


async def seen(world) -> None:
    async def look():
        out = (await world.m.run("nmcli -t -f SSID device wifi list --rescan yes"))[1]
        return WIFI_LOCKED in out and WIFI_OPEN in out
    await until("the two networks of the machine", look, 60, 5)


async def forget_all(world) -> None:
    await sh(world.m, f"nmcli connection delete {WIFI_LOCKED} {WIFI_OPEN} vpc-hotspot >/dev/null 2>&1; "
                      "nmcli radio wifi on; true")


async def _scan(world):
    await act(world, "net.wifi.scan")


async def _scan_proof(world, _):
    await seen(world)
    keep(world, "nmcli.txt", await sh(world.m, "nmcli -t -f SSID,SECURITY device wifi list"))


async def _topic(world):
    if server(world):                       # the page is told the sentence instead of a list
        try:
            await topic(world, "wifi")
        except AssertionError as error:     # the subscription is taken and then answered with the refusal
            return str(error)
        raise AssertionError("a server gave a list of Wi-Fi networks")
    await seen(world)

    async def look():
        found = await topic(world, "wifi")
        return found if {WIFI_LOCKED, WIFI_OPEN} <= {row["ssid"] for row in found["rows"]} else None
    return await until("both networks in the topic", look, 60, 3)


async def _topic_proof(world, found):
    if server(world):
        keep(world, "proof.json", {"the app": found})
        says(found, "not_supported .*manages its network with systemd-networkd")
        return
    said = await sh(world.m, "nmcli -t -f SSID,SECURITY device wifi list")
    keep(world, "proof.json", {"the app": found, "nmcli": said})
    locked = next(row for row in found["rows"] if row["ssid"] == WIFI_LOCKED)
    says(said, f"{WIFI_LOCKED}:WPA")
    assert locked["security"] and "WPA" in locked["security"].upper()


async def _join(world):
    """A wrong password first: it ends failed and says so, and the right one joins."""
    await sh(world.m, _DHCP)
    await seen(world)
    args = {"ssid": ssid(WIFI_LOCKED), "hidden": False}
    wrong = await secret_act(world, "net.wifi.join", args, {"password": "not-the-password"})
    said = await change_state(world, wrong["change"]["id"], ("failed", "reverted"), 120)
    right = await secret_act(world, "net.wifi.join", args, {"password": WIFI_PASSWORD})
    await kept(world, right)
    return said


async def _join_proof(world, said):
    on = await told(world.m, _ACTIVE, WIFI_LOCKED)
    keep(world, "proof.json", {"the wrong password": said, "now": on})
    says(str(said.get("msg")), "(?i)password")


async def _connect(world):
    await seen(world)
    answer = await act(world, "net.wifi.connect", {"uuid": await saved(world, WIFI_OPEN)})
    await kept(world, answer)


async def _connect_proof(world, _):
    keep(world, "nmcli.txt", await told(world.m, _ACTIVE, WIFI_OPEN))


async def _forget(world):
    await act(world, "net.wifi.forget", {"uuid": await saved(world, WIFI_OPEN)})


async def _forget_proof(world, _):
    keep(world, "nmcli.txt",
         await told(world.m, f"nmcli -t -f NAME connection show | grep -c {WIFI_OPEN} || true", "^0"))


async def _share(world):
    uuid = await saved(world, WIFI_LOCKED, WIFI_PASSWORD)
    return await secret_act(world, "net.wifi.share", {"uuid": uuid})


async def _share_proof(world, reply):
    keep(world, "proof.json", {"the password is the saved one": reply["password"] == WIFI_PASSWORD,
                               "the code for a phone begins": reply["qr"][:30]})
    assert reply["password"] == WIFI_PASSWORD and reply["qr"].startswith(f"WIFI:T:WPA;S:{WIFI_LOCKED};")


async def _radio(world):
    await kept(world, await act(world, "net.wifi.radio", {"on": False}))
    off = await told(world.m, _RADIO, "disabled")
    await act(world, "net.wifi.radio", {"on": True})
    return off


async def _radio_proof(world, off):
    keep(world, "nmcli.txt", f"off: {off}\non: {await told(world.m, _RADIO, 'enabled')}")


async def _watched(world, command: str) -> None:
    await sh(world.m, f"rm -f /tmp/radio.log; setsid -f sh -c 'for i in $(seq 200); do echo \"$(cut -d\" \" -f1 "
                      f"/proc/uptime) $({command})\"; sleep 1; done >/tmp/radio.log' >/dev/null 2>&1")


async def _back_after(world, off: str, on: str) -> float:
    """Seconds from the first line with `off` to the first one with `on` behind it, as the machine saw it."""
    async def look():
        log = (await world.m.run("cat /tmp/radio.log"))[1].splitlines()
        gone = next((float(line.split()[0]) for line in log if off in line), None)
        there = next((float(line.split()[0]) for line in log if gone and on in line and float(line.split()[0]) > gone),
                     None)
        return there - gone if there else None
    seconds = await until("the radio comes back by itself", look, 150, 3)
    await again(world)                  # nothing read the phone's line all this time, and it may be dead
    return seconds


async def _off_for(world):
    await _watched(world, _RADIO)
    return await act(world, "net.wifi.off_for", {"minutes": 1})


async def _off_for_proof(world, answer):
    seconds = await _back_after(world, "disabled", "enabled")
    keep(world, "proof.json", {"answer": answer, "seconds it was off": round(seconds, 1)})
    assert 45 <= seconds <= 90, seconds


async def _airplane(world):
    await _watched(world, f"echo $({_RADIO}) $(rfkill -no TYPE,SOFT)")       # `echo` makes one line of it
    return await act(world, "net.airplane_for", {"minutes": 1})


async def _airplane_proof(world, answer):
    seconds = await _back_after(world, "bluetooth blocked", "bluetooth unblocked")
    log = await sh(world.m, "grep -m3 -n . /tmp/radio.log; grep -m1 'bluetooth blocked' /tmp/radio.log")
    keep(world, "proof.json", {"answer": answer, "seconds it was off": round(seconds, 1), "log": log})
    says(log, "disabled")
    assert 45 <= seconds <= 90, seconds


async def _start(world):
    await sh(world.m, _DHCP)
    answer = await secret_act(world, "net.hotspot.start", {"ssid": "vpc-test-hot"}, {"password": "hotspot-test-1"})
    await kept(world, answer)


async def _start_proof(world, _):
    said = await told(world.m, "iw dev wlan0 info", "type AP")
    keep(world, "iw.txt", said)
    says(said, "vpc-test-hot")


async def _stop(world):
    await _start(world)
    await act(world, "net.hotspot.stop")


async def _stop_proof(world, _):
    keep(world, "iw.txt", await told(world.m, "iw dev wlan0 info", "type managed"))


CASES = on_server({
    "net.wifi.scan": Case(_scan, _scan_proof), "topic.wifi": Case(_topic, _topic_proof),
    "net.wifi.join": Case(_join, _join_proof, forget_all), "net.wifi.connect": Case(_connect, _connect_proof,
                                                                                    forget_all),
    "net.wifi.forget": Case(_forget, _forget_proof, forget_all), "net.wifi.share": Case(_share, _share_proof,
                                                                                        forget_all),
    "net.wifi.radio": Case(_radio, _radio_proof, forget_all),
    "net.wifi.off_for": Case(_off_for, _off_for_proof, forget_all),
    "net.airplane_for": Case(_airplane, _airplane_proof, forget_all),
    "net.hotspot.start": Case(_start, _start_proof, forget_all),
    "net.hotspot.stop": Case(_stop, _stop_proof, forget_all),
})
