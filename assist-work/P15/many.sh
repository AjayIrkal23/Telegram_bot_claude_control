#!/bin/bash
# The same test again and again until it fails: many.sh <test> <times>
for i in $(seq 1 "$2"); do ~/.cache/assist-work/P15/t310.sh "$1" -x > ~/.cache/assist-work/P15/many.txt 2>&1 || { echo "failed in round $i"; exit 1; }; done; echo "passed $2 times"
