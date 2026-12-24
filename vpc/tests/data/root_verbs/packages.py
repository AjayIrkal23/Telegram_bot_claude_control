"""What apt answers on mercy (apt 3.2.1, 23 December 2026), as recorded; long lists of left-over packages cut."""

APT = [
    "apt-get",
    "-y",
    "-o",
    "Dpkg::Options::=--force-confdef",
    "-o",
    "Dpkg::Options::=--force-confold",
    "-o",
    "DPkg::Lock::Timeout=60",
]
TRY = ["apt-get", "-s", "-o", "Debug::NoLocking=1", *APT[2:]]

_HEAD = """NOTE: This is only a simulation!
      apt-get needs root privileges for real execution.
Reading package lists...
Building dependency tree...
Reading state information...
Solving dependencies...
"""

REMOVE_NM = (
    _HEAD
    + """The following packages will be REMOVED:
  network-manager network-manager-config-connectivity-ubuntu
  network-manager-openvpn network-manager-openvpn-gnome network-manager-pptp
  network-manager-pptp-gnome nm-connection-editor
0 upgraded, 0 newly installed, 7 to remove and 147 not upgraded.
Remv network-manager-config-connectivity-ubuntu [1.54.3-2ubuntu3.2]
Remv nm-connection-editor [1.36.0-4ubuntu1]
Remv network-manager [1.54.3-2ubuntu3.2] [network-manager-openvpn:amd64 network-manager-pptp:amd64 ]
Remv network-manager-openvpn-gnome [1.12.5-1] [network-manager-openvpn:amd64 network-manager-pptp:amd64 ]
Remv network-manager-openvpn [1.12.5-1] [network-manager-pptp:amd64 ]
Remv network-manager-pptp-gnome [1.2.12-6] [network-manager-pptp:amd64 ]
Remv network-manager-pptp [1.2.12-6]
"""
)
REMOVE_HTOP = (
    _HEAD
    + """The following packages will be REMOVED:
  htop
0 upgraded, 0 newly installed, 1 to remove and 147 not upgraded.
Remv htop [3.4.1-5build1]
"""
)
# ends with code 100, and with no Remv line
REMOVE_PYTHON = """ yelp : Depends: python3:any
 yq : Depends: python3:any
E: Unable to satisfy dependencies. Reached two conflicting assignments:
   1. shim-signed:amd64 is selected for install
   2. shim-signed:amd64 Depends grub2-common (>= 2.04-1ubuntu24)
      but none of the choices are installable:
        - python3:amd64 is selected for removal
"""
INSTALL = (
    _HEAD
    + """The following NEW packages will be installed:
  cowsay
0 upgraded, 1 newly installed, 0 to remove and 147 not upgraded.
Inst cowsay (3.03+dfsg2-8 Ubuntu:26.04/resolute [all])
Conf cowsay (3.03+dfsg2-8 Ubuntu:26.04/resolute [all])
"""
)
UPGRADE = (
    _HEAD
    + """147 upgraded, 3 newly installed, 0 to remove and 0 not upgraded.
Inst base-files [14ubuntu6] (14ubuntu6.1 Ubuntu:26.04/resolute-updates [amd64])
"""
)
NOTHING = _HEAD + "0 upgraded, 0 newly installed, 0 to remove and 147 not upgraded.\n"

NAMES = {
    "argv": ["apt-cache", "pkgnames"],
    "out": "\n".join("htop g++ libc6 python3 python3.14 cowsay network-manager foo curl".split()) + "\n",
}


def tried(text: str, rc: int = 0) -> list[dict]:
    """apt-cache knows its names, and every simulation answers this."""
    return [NAMES, {"argv": TRY[:4], "rc": rc, "out": "" if rc else text, "err": text if rc else ""}]
