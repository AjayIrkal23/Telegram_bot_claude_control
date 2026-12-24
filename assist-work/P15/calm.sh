#!/bin/bash
# Waits until the PC is calm enough (load at most 20, 6 GB of memory free), at most 40 minutes, then runs the command with low priority.
for i in $(seq 160); do
  [ "$(cut -d. -f1 /proc/loadavg)" -le 20 ] && [ "$(free -m | awk 'NR==2{print $7}')" -ge 6000 ] && break
  sleep 15
done
echo "began $(date +%H:%M:%S), load $(cut -d' ' -f1 /proc/loadavg)"
exec nice -n 10 "$@"
