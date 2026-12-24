#!/bin/bash
# The acceptance of the web side in one go: types and tests, one build, fit at all sizes, the checks in Chrome, pictures.
P=~/.cache/assist-work/P15; S=/var/tmp/claude-1000/s/913393529009/scratchpad
cd /home/mercy/.cache/bot-next/vpc/web
$P/calm.sh ./check.sh files > $P/tests.txt 2>&1; echo "check.sh: $?"
for i in 1 2 3; do VPC_AREAS=files $P/calm.sh node_modules/.bin/vite build --outDir $P/dist --emptyOutDir --logLevel warn && break; sleep 30; done
export VPC_DIST=$P/dist VPC_AT_ONCE=1
$P/calm.sh node src/areas/files/check.mjs > $P/check.txt 2>&1; echo "check.mjs: $?"
$P/calm.sh node scripts/fit.mjs files > $P/fit.txt 2>&1; echo "fit.mjs: $?"
echo "ended $(date +%H:%M:%S)"
