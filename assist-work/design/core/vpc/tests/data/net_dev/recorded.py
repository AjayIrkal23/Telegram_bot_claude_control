"""What the programs print, taken on mercy on 23 December (names of networks and hardware addresses made up) and, for
girni, built from the study of it: a cable with a set address, Docker bridges and veths, no Wi-Fi."""

DEVICES_MERCY = """GENERAL.DEVICE:wlp13s0
GENERAL.TYPE:wifi
GENERAL.HWADDR:AA:BB:CC:00:00:01
GENERAL.STATE:100 (connected)
GENERAL.CONNECTION:Home
GENERAL.CON-UUID:11111111-1111-1111-1111-111111111111
IP4.ADDRESS[1]:192.168.29.12/24
IP4.GATEWAY:192.168.29.1
IP4.DNS[1]:192.168.29.1
IP6.ADDRESS[1]:fe80::1/64
IP6.ADDRESS[2]:2405:201:d011:f07f::5/64
IP6.DNS[1]:2405:201:d011:f07f::c0a8:1d01

GENERAL.DEVICE:docker0
GENERAL.TYPE:bridge
GENERAL.STATE:100 (connected (externally))
GENERAL.CONNECTION:docker0

GENERAL.DEVICE:lo
GENERAL.TYPE:loopback
GENERAL.STATE:100 (connected (externally))

GENERAL.DEVICE:p2p-dev-wlp13s0
GENERAL.TYPE:wifi-p2p
GENERAL.STATE:30 (disconnected)

GENERAL.DEVICE:veth1e6b037
GENERAL.TYPE:ethernet
GENERAL.STATE:10 (unmanaged)

GENERAL.DEVICE:enp12s0
GENERAL.TYPE:ethernet
GENERAL.HWADDR:AA:BB:CC:00:00:02
GENERAL.STATE:20 (unavailable)
"""
DEVICES_GIRNI = """GENERAL.DEVICE:eth0
GENERAL.TYPE:ethernet
GENERAL.HWADDR:AA:BB:CC:00:00:03
GENERAL.STATE:100 (connected)
GENERAL.CONNECTION:Wired
GENERAL.CON-UUID:22222222-2222-2222-2222-222222222222
IP4.ADDRESS[1]:192.168.29.133/24
IP4.GATEWAY:192.168.29.1
IP4.DNS[1]:8.8.8.8

GENERAL.DEVICE:br-42fc
GENERAL.TYPE:bridge
GENERAL.STATE:100 (connected (externally))

GENERAL.DEVICE:vethaaaa
GENERAL.TYPE:ethernet
GENERAL.STATE:10 (unmanaged)
"""
PROFILES = ("11111111-1111-1111-1111-111111111111:802-11-wireless:yes:wlp13s0:yes:Home\n"
            "33333333-3333-3333-3333-333333333333:802-11-wireless:no::no:<img src=x> \\:caf\\\\e\n"
            "44444444-4444-4444-4444-444444444444:802-3-ethernet:no::yes:Wired connection 1\n"
            "55555555-5555-5555-5555-555555555555:bridge:yes:docker0:yes:docker0\n"
            "66666666-6666-6666-6666-666666666666:wireguard:no::no:office\n")
VALUES = """connection.uuid:11111111-1111-1111-1111-111111111111
connection.autoconnect-priority:0
connection.metered:unknown
ipv4.method:auto
ipv4.addresses:
ipv4.gateway:
ipv4.dns:
ipv4.ignore-auto-dns:no
ipv6.method:auto
802-11-wireless.ssid:Home
802-11-wireless.cloned-mac-address:

connection.uuid:33333333-3333-3333-3333-333333333333
connection.autoconnect-priority:5
connection.metered:yes
ipv4.method:auto
802-11-wireless.ssid:<img src=x> :caf\\e
802-11-wireless.cloned-mac-address:random

connection.uuid:44444444-4444-4444-4444-444444444444
connection.autoconnect-priority:-999
connection.metered:unknown
ipv4.method:manual
ipv4.addresses:192.168.1.17/24
ipv4.gateway:192.168.1.1
ipv4.dns:8.8.8.8,1.1.1.1
ipv4.ignore-auto-dns:yes
ipv6.method:disabled
802-3-ethernet.cloned-mac-address:

connection.uuid:66666666-6666-6666-6666-666666666666
connection.autoconnect-priority:0
connection.metered:unknown
ipv4.method:disabled
ipv6.method:ignore
"""
# IN-USE:SSID-HEX:SIGNAL:SECURITY:FREQ, `\:` never in hex
SCAN = (":486F6D65:92:WPA2:5180 MHz\n"
        "*:486F6D65:75:WPA2:2417 MHz\n"
        ":3C696D67207372633D783E203A6361665C65:61:WPA2 WPA3:2437 MHz\n"
        ":4F70656E:40::2412 MHz\n"
        "::99:WPA2:2462 MHz\n"
        ":4E6F7468FF:33:--:5745 MHz\n")
IN_USE = "*:Home:75:2417 MHz\n:Other:40:5180 MHz\n"
IW_LINK = """Connected to aa:bb:cc:dd:ee:ff (on wlp13s0)
\tSSID: Home
\tfreq: 2417.0
\tsignal: -44 dBm
\ttx bitrate: 39.0 MBit/s MCS 4
"""
ROUTE4 = '[{"dst":"default","gateway":"192.168.29.1","dev":"wlp13s0"}]'
GSETTINGS = """org.gnome.system.proxy autoconfig-url ''
org.gnome.system.proxy ignore-hosts ['localhost']
org.gnome.system.proxy mode 'manual'
org.gnome.system.proxy.http host 'proxy.lan'
org.gnome.system.proxy.http port 3128
org.gnome.system.proxy.https host ''
org.gnome.system.proxy.socks host ''
"""
ADDRESSES = ('[{"ifname":"lo","addr_info":[{"local":"127.0.0.1","prefixlen":8},{"local":"::1","prefixlen":128}]},'
             '{"ifname":"wlp13s0","addr_info":[{"local":"192.168.29.12","prefixlen":24}]},'
             '{"ifname":"docker0","addr_info":[{"local":"172.17.0.1","prefixlen":16}]},'
             '{"ifname":"br-42fc","addr_info":[{"local":"172.26.0.1","prefixlen":16}]}]')


def socket(sk, local, peer, acked, received, name="", cgroup="/system.slice/x.service", state="ESTAB"):
    users = f'users:(("{name}",pid=4,fd=3)) ' if name else ""
    return (f"{state}      0      0      {local}      {peer} {users}timer:(keepalive,1min,0) uid:1000 ino:1 sk:{sk} "
            f"cgroup:{cgroup} <-> ts sack bytes_sent:{acked} bytes_acked:{acked} "
            f"bytes_received:{received} segs_out:1\n")
