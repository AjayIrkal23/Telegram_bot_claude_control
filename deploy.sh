#!/usr/bin/env bash
# Brings the other PC to the state of this folder and restarts the bot on both. Run it on the first PC of PCS after a change.
# Settings (.env) and open Claude sessions stay as they are. The first setup of a PC stands in CLAUDE.md.
set -euo pipefail
cd "$(dirname "$0")"

address=$(sed -n 's/^PCS=.*=//p' .env)   # user@host:folder
host=${address%%:*}
folder=${address#*:}
[ -n "$host" ] && [ "$host" != "$folder" ] || { echo "PCS in .env names no other PC"; exit 1; }

git ls-files --cached --others --exclude-standard | rsync -a --files-from=- ./ "$host:$folder/"
ssh -o BatchMode=yes "$host" "cd '$folder' && { [ -d .venv ] || python3 -m venv .venv; } && .venv/bin/pip -q install --disable-pip-version-check -r requirements.txt"

# the service starts it again after 5 seconds, with the new code (Restart=always); that needs no root
restart='pid=$(systemctl show -p MainPID --value claude-rc-bot); [ "$pid" -gt 0 ] && kill "$pid"; sleep 9; systemctl is-active claude-rc-bot'
echo "$host: $(ssh -o BatchMode=yes "$host" "$restart")"
echo "here: $(bash -c "$restart")"
