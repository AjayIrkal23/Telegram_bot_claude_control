#!/bin/bash
# all.sh <name> [area…]: one build with every area, then tests and fit.mjs of each, one after the other.
W=/home/mercy/.cache/bot-next/vpc/web; P=/home/mercy/.cache/assist-work/P6; export TMPDIR=$P VPC_AT_ONCE=${ONCE:-1}
name=$1; shift; cd $W; out=$P/all-$name.txt; : >$out
[ $# -gt 0 ] || set -- core $(for a in src/areas/*/; do a=$(basename $a); [ -f src/areas/$a/index.tsx ] && [ -f src/areas/$a/scenes.mjs ] && echo $a; done)
npx vite build --outDir $P/dist-$name --emptyOutDir --bypass-lock --logLevel warn >>$out 2>&1 || { echo "BUILD FAILED" >>$out; exit 1; }
for a in "$@"; do
  while [ $(free -m | awk 'NR==2{print $7}') -lt 6000 ]; do sleep 10; done
  arg=$a; [ $a = core ] && arg=
  echo "== $a $(date +%H:%M)" >>$out
  ./check.sh $arg 2>&1 | grep -E "error TS|FAIL|Error:|Tests " | cut -c1-240 >>$out
  VPC_DIST=$P/dist-$name VPC_SHOTS= timeout 900 node scripts/fit.mjs $arg >$P/fit-$name-$a.txt 2>&1; echo "fit $a exit $? $(tail -1 $P/fit-$name-$a.txt)" >>$out
done
echo "END $(date +%H:%M)" >>$out
