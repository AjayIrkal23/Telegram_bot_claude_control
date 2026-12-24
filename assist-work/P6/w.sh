#!/bin/bash
# w.sh [part of a name]: builds the work copy and runs fit.mjs over the scenes of the core
P=/home/mercy/.cache/assist-work/P6; export TMPDIR=$P VPC_AT_ONCE=1; cd $P/ws/vpc/web
VPC_AREAS=overview,system,devices,network,desktop,zz npx vite build --outDir $P/dist-w --emptyOutDir --bypass-lock --logLevel warn 2>&1 | tail -5
VPC_ONLY=$1 VPC_DIST=$P/dist-w node scripts/fit.mjs >$P/fitw.txt 2>&1; echo DONE >>$P/fitw.txt
