"""Network actions that vpc-root runs (contracts 10.3). The work stands in vpc/root/verbs; putback.py there is the last
step of their way back (contracts 11)."""
from ..verbs import addresses, firewall, hosts, join, nmcli, ports, vpn, wifi

VERBS = nmcli.only_with_nm({"net.ports": ports.listed, "net.device.set": ports.cable,
         "net.wifi.scan": wifi.scan, "net.wifi.connect": wifi.connect, "net.wifi.join": join.join,
         "net.wifi.forget": wifi.forget, "net.wifi.share": wifi.share, "net.wifi.radio": wifi.radio,
         "net.wifi.off_for": wifi.off_for, "net.airplane_for": wifi.airplane_for,
         "net.hotspot.start": join.hotspot, "net.hotspot.stop": join.hotspot_stop,
         "net.ip.set": addresses.ip, "net.dns.set": addresses.dns, "net.ipv6.set": addresses.ipv6,
         "net.mac.set": addresses.mac, "net.autoconnect": addresses.autoconnect, "net.metered": addresses.metered,
         "net.vpn.up": vpn.up, "net.vpn.down": vpn.down, "net.vpn.import": vpn.import_, "net.vpn.delete": vpn.delete,
         "net.warp": vpn.warp, "net.hosts.set": hosts.change,
         "net.firewall.status": firewall.status, "net.firewall.enable": firewall.enable,
         "net.firewall.rule": firewall.rule})

setup = vpn.clean
