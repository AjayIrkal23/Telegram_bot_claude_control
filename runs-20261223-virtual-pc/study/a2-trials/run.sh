#!/bin/sh
# run.sh <variant...|frame>: pipes bench.py to girni into a service-like environment; its temp folder is removed after.
H=docketrun@192.168.29.133
D=$(ssh -o BatchMode=yes $H mktemp -d /tmp/a2-screen-XXXXXX) || exit 1
cd "$(dirname "$0")" && ssh -o BatchMode=yes $H "env -i HOME=/home/docketrun PATH=/usr/bin:/bin DISPLAY=:0 XAUTHORITY=/run/user/1000/gdm/Xauthority XDG_RUNTIME_DIR=/run/user/1000 GST_REGISTRY=$D/registry.bin PYTHONDONTWRITEBYTECODE=1 CUDA_DEVICE_ORDER=PCI_BUS_ID timeout 300 /usr/bin/python3 - $*" < bench.py 2>&1 | grep -vE '^\s*$'
ssh -o BatchMode=yes $H "rm -f $D/registry.bin && rmdir $D"
