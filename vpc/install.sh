#!/bin/sh
# For whoever wants no package in the system, and for a PC that others use: unpacks the .deb beside this file below
# ~/.cache and starts the same setup. No root, and nothing is registered with apt (contracts 28.1).
set -eu
if [ "$(id -u)" = 0 ]; then
    echo "Run this as your own user, not with sudo: the setup asks for the password when it needs it." >&2
    exit 1
fi
here=$(cd "$(dirname "$0")" && pwd)
deb=$(ls "$here"/docketrun-assist_*_amd64.deb 2>/dev/null | sort -V | tail -n 1)
if [ -z "$deb" ]; then
    echo "The file docketrun-assist_..._amd64.deb has to lie beside install.sh." >&2
    exit 1
fi
build=${deb##*/docketrun-assist_}
to="$HOME/.cache/docketrun-assist/${build%_amd64.deb}"
rm -rf "$to.new"
mkdir -p "$to.new"
dpkg-deb -x "$deb" "$to.new"
rm -rf "$to"
mv "$to.new" "$to"
exec /usr/bin/python3 -I -B "$to/usr/lib/docketrun-assist/install/main.py" "$@"
