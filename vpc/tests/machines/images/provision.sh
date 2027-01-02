#!/bin/bash
# Runs once inside a new machine, as root, with the internet: what test-machines.md 2 names. image.py puts this folder's
# files, names.py and the authority of the test into /root/provision and sets:
#   DESKTOP 0|1, SESSION x11|wayland, MONITORS n, PACKAGES "what the setup would install", WIFI_LOCKED, WIFI_PASSWORD,
#   WIFI_OPEN
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1 NEEDRESTART_MODE=l
here=$(cd "$(dirname "$0")" && pwd)
step() { echo "== $*"; }
apt_() { apt-get -y -o DPkg::Lock::Timeout=600 "$@"; }

step "no timer of Ubuntu takes apt's lock or the network while a case runs"
systemctl disable --now apt-daily.timer apt-daily-upgrade.timer motd-news.timer fwupd-refresh.timer 2>/dev/null || true
systemctl disable --now unattended-upgrades.service 2>/dev/null || true
cat > /etc/apt/apt.conf.d/99vpc-test <<'EOF'
APT::Periodic::Enable "0";
APT::Periodic::Update-Package-Lists "0";
APT::Keep-Downloaded-Packages "true";
Binary::apt::APT::Keep-Downloaded-Packages "true";
EOF

step "the authority of the test"
install -m 644 "$here/ca.pem" /usr/local/share/ca-certificates/vpc-test-ca.crt
update-ca-certificates >/dev/null

step "the full kernel and the programs of the cases"
apt_ update
common=(linux-generic qemu-guest-agent chrony docker.io docker-compose-v2 nodejs npm git wireguard-tools dpkg-dev
        busybox-static iw)
apt_ install "${common[@]}"

if [ "$DESKTOP" != 1 ]; then
    step "a stock server: no NetworkManager, no desktop, no sound server, no printing"
    for program in nmcli gnome-shell pipewire pulseaudio cupsd; do
        ! command -v "$program" >/dev/null || { echo "$program is in the server image" >&2; exit 1; }
    done
fi

if [ "$DESKTOP" = 1 ]; then
    step "the desktop"
    apt_ install ubuntu-desktop-minimal
    tests=bluez-tests                      # btvirt; Ubuntu 26.04 has it in bluez-test-tools
    apt-cache show "$tests" >/dev/null 2>&1 || tests=bluez-test-tools
    apt_ install hostapd bluez "$tests" cups printer-driver-cups-pdf
    cat > /etc/gdm3/custom.conf <<EOF
[daemon]
AutomaticLoginEnable=true
AutomaticLogin=tester
WaylandEnable=$([ "$SESSION" = wayland ] && echo true || echo false)
EOF
    install -d -o tester -g tester /home/tester/.config
    runuser -u tester -- sh -c 'echo yes > ~/.config/gnome-initial-setup-done'
    # no blank screen and no lock while a case runs; a case that needs them sets them itself
    mkdir -p /etc/dconf/profile /etc/dconf/db/local.d
    printf 'user-db:user\nsystem-db:local\n' > /etc/dconf/profile/user
    printf '[org/gnome/desktop/session]\nidle-delay=uint32 0\n[org/gnome/desktop/screensaver]\nlock-enabled=false\n' \
        > /etc/dconf/db/local.d/00-vpc-test
    dconf update

    step "NetworkManager instead of networkd"
    rm -f /etc/netplan/50-cloud-init.yaml
    cat > /etc/netplan/01-vpc-test.yaml <<'EOF'
network:
  version: 2
  renderer: NetworkManager
  ethernets:
    wired:
      match: {name: "en*"}
      dhcp4: true
EOF
    chmod 600 /etc/netplan/01-vpc-test.yaml
    echo 'network: {config: disabled}' > /etc/cloud/cloud.cfg.d/99-vpc-test.cfg
    netplan generate
    systemctl disable systemd-networkd.service systemd-networkd.socket systemd-networkd-wait-online.service

    step "radio: one Wi-Fi of the PC, one that offers two networks; two Bluetooth controllers"
    printf 'mac80211_hwsim\nhci_vhci\n' > /etc/modules-load.d/vpc-test.conf
    echo 'options mac80211_hwsim radios=2' > /etc/modprobe.d/vpc-test.conf
    printf '[keyfile]\nunmanaged-devices=interface-name:wlan1*\n' > /etc/NetworkManager/conf.d/99-vpc-test.conf
    # named after the interface: hostapd@.service of Ubuntu waits for a network card of its instance name
    cat > /etc/hostapd/wlan1.conf <<EOF
interface=wlan1
ssid=$WIFI_LOCKED
hw_mode=g
channel=1
wpa=2
wpa_key_mgmt=WPA-PSK
rsn_pairwise=CCMP
wpa_passphrase=$WIFI_PASSWORD
bss=wlan1_0
ssid=$WIFI_OPEN
EOF
    systemctl mask hostapd.service                  # it wants a hostapd.conf, and there is none
    systemctl enable hostapd@wlan1.service
    btvirt=$(dpkg -L "$tests" | grep -m1 '/btvirt$')
    cat > /etc/systemd/system/vpc-btvirt.service <<EOF
[Unit]
Description=Two Bluetooth controllers that find each other
After=systemd-modules-load.service
[Service]
ExecStart=$btvirt -l2
Restart=always
[Install]
WantedBy=multi-user.target
EOF
    systemctl enable vpc-btvirt.service

    step "monitors"
    video=""
    for n in $(seq "$MONITORS"); do video="$video video=Virtual-$n:1920x1080@60e"; done
else
    video=""
fi

step "start: kernel line, no waiting at the boot menu"
mkdir -p /etc/default/grub.d
cat > /etc/default/grub.d/99-vpc-test.cfg <<EOF
GRUB_CMDLINE_LINUX_DEFAULT="console=tty1 console=ttyS0,115200$video"
GRUB_TIMEOUT=0
GRUB_RECORDFAIL_TIMEOUT=0
EOF
update-grub >/dev/null 2>&1

step "the clock of the host"
echo ptp_kvm > /etc/modules-load.d/vpc-test-clock.conf
printf 'refclock PHC /dev/ptp0 poll 2\nmakestep 1 -1\n' > /etc/chrony/conf.d/vpc-test.conf

step "every name below machines.internal leads to the front"
install -m 644 "$here/names.py" /usr/local/lib/vpc-test-names.py
cat > /etc/systemd/system/vpc-test-names.service <<'EOF'
[Unit]
Description=The names of the test
[Service]
ExecStart=/usr/bin/python3 -I -B /usr/local/lib/vpc-test-names.py
Restart=always
[Install]
WantedBy=multi-user.target
EOF
mkdir -p /etc/systemd/resolved.conf.d
printf '[Resolve]\nDNS=127.0.0.77\nDomains=~machines.internal\n' > /etc/systemd/resolved.conf.d/vpc-test.conf
systemctl enable vpc-test-names.service

step "a repository of the test for the cases of the packages"
repo=/srv/vpc-test-repo
work=$(mktemp -d)
pack() {                                                     # name version depends
    local at="$work/$1_$2"
    mkdir -p "$at/DEBIAN" "$at/usr/share/$1"
    echo "$2" > "$at/usr/share/$1/version"
    printf 'Package: %s\nVersion: %s\nArchitecture: all\nMaintainer: test\n%sDescription: a package of the test\n' \
        "$1" "$2" "${3:+Depends: $3$'\n'}" > "$at/DEBIAN/control"
    dpkg-deb --build --root-owner-group "$at" "$repo/$1_$2_all.deb" >/dev/null
}
mkdir -p "$repo"
pack vpc-test-a 1.0 ""
pack vpc-test-a 2.0 ""
pack vpc-test-b 1.0 vpc-test-a
(cd "$repo" && dpkg-scanpackages --multiversion . > Packages 2>/dev/null)
rm -rf "$work"
echo 'deb [trusted=yes] file:/srv/vpc-test-repo ./' > /etc/apt/sources.list.d/vpc-test.list
apt_ update
apt_ install vpc-test-a=1.0

step "one small compose project, without an image from outside"
mkdir -p /srv/vpc-test-compose
tar -C /bin -c busybox | docker import --change 'CMD ["/busybox","tail","-f","/dev/null"]' - vpc-test/busybox:1 >/dev/null
cat > /srv/vpc-test-compose/compose.yaml <<'EOF'
services:
  sleeper:
    image: vpc-test/busybox:1
    restart: unless-stopped
    stop_grace_period: 1s
EOF
docker compose -f /srv/vpc-test-compose/compose.yaml up -d

step "pm2"
npm install -g pm2@5 >/dev/null
runuser -u tester -- env HOME=/home/tester pm2 start "sleep infinity" --name vpc-test-pm2 >/dev/null
runuser -u tester -- env HOME=/home/tester pm2 save >/dev/null
pm2 startup systemd -u tester --hp /home/tester >/dev/null

step "what the setup would install lies here already: a run reaches no server of Ubuntu"
# shellcheck disable=SC2086
apt_ install --download-only --no-upgrade $PACKAGES
# The setup upgrades nothing and refuses a package that needs it (python3-venv a newer setuptools): an image that keeps
# the older one is brought up to it here.
# shellcheck disable=SC2086
older=$(LC_ALL=C apt-get -s install --no-upgrade $PACKAGES | awk '$1 == "Inst" && $3 ~ /^\[/ {print $2}')
# shellcheck disable=SC2086
[ -z "$older" ] || apt_ install --only-upgrade $older

step "done"
apt-get -y autoremove >/dev/null
touch /etc/cloud/cloud-init.disabled
sync
