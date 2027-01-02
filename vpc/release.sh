#!/usr/bin/env bash
# Builds docketrun-assist_<build>_amd64.deb and install.sh beside it, from the tree, without root and without leaving
# anything in it (contracts 28.1). Usage: vpc/release.sh [--out DIR] [--tried 22.04,24.04]
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$PWD
tried=
while [ $# -gt 0 ]; do
    case "$1" in
        --out) out=${2:?--out needs a folder}; shift 2 ;;
        --tried) tried=${2:?--tried needs the columns}; shift 2 ;;
        *) echo "usage: vpc/release.sh [--out DIR] [--tried 22.04,24.04]" >&2; exit 2 ;;
    esac
done
mkdir -p "$out"
out=$(cd "$out" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export PATH="$PATH:$HOME/.local/bin"

echo "Building the page ..."
(
    cd "$here/web"
    node scripts/prebuild.mjs
    node_modules/.bin/tsc --noEmit
    node_modules/.bin/vite build --outDir "$work/web" --emptyOutDir --logLevel warn
    node scripts/manifests.mjs "$work/web"
    # the build names the PCs of this tree for the day the page does not start: they are not those of who installs it
    sed -i 's|\(Each PC has a page of its own\.\).*</p>|\1</p>|' "$work/web/index.html" "$work/web/tg/index.html"
    node scripts/compress.mjs "$work/web"
)
echo "Building the door ..."
(cd "$here/door" && CGO_ENABLED=0 go build -trimpath -buildvcs=false -o "$work/vpc-door" .)

/usr/bin/python3 -I -B "$here/release.py" --web "$work/web" --door "$work/vpc-door" --out "$out" --tried "$tried"
