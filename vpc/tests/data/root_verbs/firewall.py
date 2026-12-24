"""ss and ufw 0.36 as they print. The lines of `ufw show added` are put together after ufw's own parser.py and
frontend.py; girni has rules only for 5900 to 5903 (study/a4-network.md 6), its ports are those of the same report."""

LISTENING = r"""udp UNCONN 0      0                                  0.0.0.0:5353  0.0.0.0:*    users:(("avahi-daemon",pid=1411,fd=12))
udp UNCONN 0      0                            127.0.0.53%lo:53    0.0.0.0:*    users:(("systemd-resolve",pid=901,fd=15))
udp UNCONN 0      0      [fe80::6d02:8b0c:93a2:aa53]%wlp13s0:546      [::]:*    users:(("NetworkManager",pid=3434,fd=29))
udp UNCONN 0      0                                        *:51820       *:*
tcp LISTEN 0      4096                               0.0.0.0:22    0.0.0.0:*    users:(("sshd",pid=1,fd=3),("systemd",pid=1,fd=99))
tcp LISTEN 0      4096                                  [::]:22       [::]:*    users:(("sshd",pid=1,fd=4))
tcp LISTEN 0      511                                      *:3000        *:*    users:(("node /srv/x.js",pid=77,fd=21))
tcp LISTEN 0      4096                             127.0.0.1:5432  0.0.0.0:*    users:(("postgres",pid=88,fd=5))
tcp LISTEN 0      4096                                 [::1]:631      [::]:*    users:(("cupsd",pid=89,fd=7))
tcp LISTEN 0      4096                               0.0.0.0:8080  0.0.0.0:*    users:(("docker-proxy",pid=90,fd=7))
tcp LISTEN 0      4096                        192.168.29.133:11434 0.0.0.0:*    users:(("ollama",pid=91,fd=3))
tcp LISTEN 0      5                                  0.0.0.0:5900  0.0.0.0:*    users:(("x11vnc",pid=92,fd=8))
"""

INACTIVE = "Status: inactive\n"
ACTIVE = """Status: active
Logging: on (low)
Default: deny (incoming), allow (outgoing), disabled (routed)
New profiles: skip

To                         Action      From
--                         ------      ----
22/tcp                     ALLOW IN    Anywhere
"""
HEAD = "Added user rules (see 'ufw status' for running firewall):\n"
GIRNI = HEAD + "ufw allow 5900:5903/tcp\n"
WITH_SSH = GIRNI + "ufw allow 22/tcp\n"
MANY = (
    HEAD
    + """ufw allow 22/tcp comment 'to 99, from me'
ufw limit 2222
ufw allow from 192.168.29.0/24 to any port 3000 proto tcp
ufw deny from 10.0.0.0/8 to any port 443
ufw reject 25/tcp
ufw allow OpenSSH
ufw allow 'Apache Full'
ufw allow in on eth0 to any port 80 proto tcp
ufw allow from 192.168.29.7
ufw allow out 53
ufw route allow in on eth0 out on eth1
"""
)


def pc(status=INACTIVE, added=GIRNI, ss=LISTENING) -> list[dict]:
    return [
        {"argv": ["ufw", "status", "verbose"], "out": status},
        {"argv": ["ufw", "show", "added"], "out": added},
        {"argv": ["ss", "-H", "-tulpn"], "out": ss},
    ]
