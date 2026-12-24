#!/bin/bash
# One round: build once, take pictures, then the checks in a real Chrome. Each step waits until the PC is calm.
P=~/.cache/assist-work/P15; S=/var/tmp/claude-1000/s/913393529009/scratchpad
cd /home/mercy/.cache/bot-next/vpc/web
for i in 1 2 3; do VPC_AREAS=files,terminal $P/calm.sh node_modules/.bin/vite build --outDir $P/dist --emptyOutDir --logLevel warn && break; sleep 30; done
export VPC_DIST=$P/dist VPC_AT_ONCE=1
rm -rf $S/look; mkdir -p $S/look
[ -n "$WANT" ] && $P/calm.sh node scripts/look.mjs files $S/some.mjs $S/look > $P/look.txt 2>&1
[ -n "$CHECK" ] && $P/calm.sh node src/areas/files/check.mjs $PART > $P/check.txt 2>&1
echo "ended $(date +%H:%M:%S)"
