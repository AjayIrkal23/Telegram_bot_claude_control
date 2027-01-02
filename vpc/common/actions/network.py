"""Network and speed test."""
from . import action as a

_UUID = {"uuid": "str(36)"}
_ON = {"on": "bool"}
_MINUTES = {"minutes": "enum(1|5|15)"}
_KEEP = " It goes back in 60 s unless you keep it."
_WIFI = ("wifi",)

ACTIONS = [
    a("net.public_ip", "L/A", "Public address", "addresses", words="ip internet", log=False),
    a("net.ping", "L/A", "Ping", "ports", {"host": "str(253)"}, "reach latency", log=False),
    a("net.history", "L/A", "Traffic history", "usage",
      {"iface": "str(16)", "period": "enum(hour|day|month)"}, "data used", log=False),
    a("net.ports", "R/R", "Open ports", "ports", words="listening sockets", log=False),
    a("net.firewall.status", "R/R", "Firewall rules", "firewall", words="ufw", log=False),
    a("net.wifi.scan", "R/R", "Look for Wi-Fi networks", "wifi", words="scan ssid", needs=_WIFI, log=False),
    a("net.wifi.connect", "R/R", "Switch Wi-Fi network", "wifi", _UUID, "wlan connect", guard="rev", ask="tap",
      before="Switch {pc} to {name}?" + _KEEP, needs=_WIFI),
    a("net.wifi.join", "R/R", "Join a new Wi-Fi network", "wifi", {"ssid": "str(64)", "hidden": "bool"},
      "wlan password", guard="rev", ask="tap", before="Join {name} on {pc}?" + _KEEP, needs=_WIFI),
    # {note}: what follows when {pc} uses that network now; it goes back by itself then
    a("net.wifi.forget", "R/R", "Forget a Wi-Fi network", "wifi", _UUID, "wlan remove", guard="rev", ask="tap",
      before="Forget {name} on {pc}?{note}", needs=_WIFI),
    a("net.wifi.share", "D/R", "Show a Wi-Fi password", "wifi", _UUID, "qr code", ask="hold",
      before="Show the password that {pc} has for {name}?", needs=_WIFI),
    a("net.wifi.radio", "R/R", "Wi-Fi on or off", "wifi", _ON, "wlan wireless radio", guard="rev", ask="tap",
      ask_if={"on": False}, before="Turn {on} Wi-Fi on {pc}?", after="Wi-Fi is {on}.", needs=_WIFI),
    a("net.wifi.off_for", "R/R", "Wi-Fi off for a while", "wifi", _MINUTES, "wlan pause", guard="timed",
      ask="hold", before="Wi-Fi off on {pc} for {minutes} min? {pc} cannot be reached until it is back.",
      needs=_WIFI),
    a("net.airplane_for", "R/R", "Airplane mode for a while", "wifi", _MINUTES, "flight radio bluetooth",
      guard="timed", ask="hold", needs=_WIFI,
      before="Wi-Fi and Bluetooth off on {pc} for {minutes} min? {pc} cannot be reached until it is back."),
    a("net.device.set", "R/R", "Network port on or off", "cable", {"iface": "str(16)", "up": "bool"},
      "ethernet interface", guard="rev", ask="tap", before="Turn {up} the port {iface} on {pc}?"),
    a("net.ip.set", "R/R", "Set the IP address", "addresses",
      _UUID | {"method": "enum(auto|manual)", "address": "str(45)?", "prefix": "int(8..32)?", "gateway": "str(45)?",
               "dns": "list(str,3)?"},
      "static dhcp gateway", guard="rev", ask="tap", before="Change the address of {name} on {pc}?{note}" + _KEEP),
    a("net.dns.set", "R/R", "Set the DNS servers", "addresses", _UUID | {"auto": "bool", "dns": "list(str,3)?"},
      "name server", guard="rev", before="Change the DNS servers of {name} on {pc}?" + _KEEP),
    a("net.ipv6.set", "R/R", "IPv6", "addresses", _UUID | {"method": "enum(auto|disabled)"}, "ip version 6",
      guard="rev", before="Set IPv6 of {name} to {method} on {pc}?" + _KEEP),
    a("net.mac.set", "D/R", "Hardware address", "addresses", _UUID | {"mac": "str(17)"}, "mac random",
      guard="rev", ask="hold", before="Change the hardware address of {name} on {pc} to {mac}?" + _KEEP),
    a("net.autoconnect", "R/R", "Join by itself", "wifi", _UUID | _ON | {"priority": "int(-999..999)"},
      "autoconnect priority", ask="tap", ask_if={"on": False},
      before="Turn {on} joining {name} by itself on {pc}? While it is off, {pc} does not come back to it after a "
             "lost signal or a restart."),
    a("net.metered", "R/R", "Metered connection", "wifi", _UUID | {"value": "enum(yes|no|unknown)"},
      "data limit", before="Set metered to {value} for {name} on {pc}?"),
    a("net.hotspot.start", "R/R", "Start a hotspot", "hotspot", {"ssid": "str(32)"}, "access point share",
      guard="rev", ask="tap", before="Start the hotspot {ssid} on {pc}?" + _KEEP, needs=_WIFI),
    a("net.hotspot.stop", "R/R", "Stop the hotspot", "hotspot", words="access point", needs=_WIFI,
      before="Stop the hotspot of {pc}?"),
    a("net.vpn.up", "R/R", "Connect a VPN", "vpn", _UUID, "wireguard openvpn", guard="rev", ask="tap",
      before="Connect {name} on {pc}?" + _KEEP),
    a("net.vpn.down", "R/R", "Disconnect a VPN", "vpn", _UUID, "wireguard openvpn", guard="rev", ask="tap",
      before="Disconnect {name} on {pc}?" + _KEEP),
    a("net.vpn.import", "D/R", "Add a VPN", "vpn", {"kind": "enum(wireguard|openvpn)", "name": "str(32)"},
      "import file", guard="rev", ask="hold", before="Import the VPN {name} on {pc}?" + _KEEP),
    a("net.vpn.delete", "R/R", "Delete a VPN", "vpn", _UUID, "remove", ask="tap",
      before="Delete the VPN {name} on {pc}?"),
    a("net.warp", "R/R", "WARP on or off", "vpn", _ON, "cloudflare", guard="rev", ask="tap",
      before="Turn {on} WARP on {pc}?" + _KEEP, needs=("warp",)),
    a("net.proxy.set", "U/A", "Proxy", "proxy",
      {"mode": "enum(none|manual|auto)", "http": "str(260)?", "https": "str(260)?", "socks": "str(260)?",
       "url": "str(400)?"}, "http socks"),
    a("net.hosts.set", "R/R", "Hosts file", "addresses", {"add": "list(str,20)?", "remove": "list(str,20)?"},
      "etc hosts names", guard="rev", ask="tap", before="Change the hosts file of {pc}?{note}" + _KEEP),
    a("net.firewall.enable", "R/R", "Firewall on or off", "firewall", _ON, "ufw", guard="rev", ask="hold",
      before="Turn {on} the firewall on {pc}?{note}"),
    # The page shows the rule in a row below the question and says "add" for allow; `from` may be left out, `proto` only to delete
    a("net.firewall.rule", "R/R", "Firewall rule", "firewall",
      {"op": "enum(allow|delete)", "port": "int(1..65535)", "proto": "enum(tcp|udp)?", "from": "str(45)?"},
      "ufw allow port", guard="rev", ask="tap",
      before="{op} this rule on {pc}?" + _KEEP),
    a("speed.run", "L/A", "Speed test", "speed", words="bandwidth internet", ask="tap", ask_if={"shared": True},
      before="Run a speed test on {pc}? It uses about {mb} MB and fills the line for 20 s."),
    a("speed.history", "L/A", "Past speed tests", "speed", words="bandwidth results", log=False),
]

# Contracts 10.3: on a shared PC every network change that is R is D. What only looks leaves no audit line either.
for _entry in ACTIONS:
    if _entry["level"] == "R" and _entry["log"]:
        _entry["level_shared"] = "D"
