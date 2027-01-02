#!/usr/bin/env bash
# Fetches what the test machines need and this PC does not have, without installing anything: QEMU, qemu-img, OVMF,
# cloud-localds and genisoimage go below ~/.cache/vpc-tools/qemu (test-machines.md 2), and Pebble (Let's Encrypt's
# test server) below ~/.cache/vpc-tools/bin. What the PC has already is used as it is.
set -euo pipefail
here=${VPC_TOOLS:-$HOME/.cache/vpc-tools}
root=$here/qemu
missing=()
have() { command -v "$1" >/dev/null || [ -x "$root/usr/bin/$1" ]; }
have qemu-system-x86_64 || missing+=(qemu-system-x86 qemu-system-data)
have qemu-img || missing+=(qemu-utils)
have cloud-localds || missing+=(cloud-image-utils)
have genisoimage || missing+=(genisoimage)
have socat || missing+=(socat)
[ -e /usr/share/OVMF/OVMF_CODE.fd ] || missing+=(ovmf)

if [ ${#missing[@]} -gt 0 ]; then
    mkdir -p "$root" "$here/debs"
    cd "$here/debs"
    for try in 1 2 3; do apt-get download "${missing[@]}" && break; sleep 2; done
    for deb in *.deb; do dpkg -x "$deb" "$root"; done
    echo "fetched below $root: ${missing[*]}"
fi

if [ ! -x "$here/bin/pebble" ]; then
    mkdir -p "$here/bin"
    for try in 1 2 3; do
        GOBIN="$here/bin" GOFLAGS=-p=2 go install github.com/letsencrypt/pebble/v2/cmd/pebble@v2.8.0 && break
        sleep 2
    done
    [ -x "$here/bin/pebble" ] || { echo "Pebble could not be fetched" >&2; exit 1; }
    echo "fetched $here/bin/pebble"
fi
