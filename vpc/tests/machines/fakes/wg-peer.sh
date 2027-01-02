#!/bin/bash
# The peer of net.vpn.* in a network namespace of the machine itself, so that nothing of it leaves the machine
# (test-machines.md 2). Run as root inside a machine.
#   wg-peer.sh up     makes the peer and prints the settings that the PC joins with
#   wg-peer.sh slow   200 ms more and 5 % lost on the way to the peer
#   wg-peer.sh down
set -euo pipefail
ns=vpc-peer
case ${1:-} in
up)
    umask 077
    ip netns add $ns
    ip link add vpc-peer0 type veth peer name vpc-peer1
    ip link set vpc-peer1 netns $ns
    ip addr add 192.0.2.1/24 dev vpc-peer0
    ip link set vpc-peer0 up
    ip -n $ns addr add 192.0.2.2/24 dev vpc-peer1
    ip -n $ns link set vpc-peer1 up
    ip -n $ns link set lo up
    theirs=$(wg genkey)
    ours=$(wg genkey)
    ip -n $ns link add wg0 type wireguard
    ip netns exec $ns wg set wg0 listen-port 51820 private-key <(echo "$theirs") \
        peer "$(echo "$ours" | wg pubkey)" allowed-ips 198.51.100.2/32
    ip -n $ns addr add 198.51.100.1/24 dev wg0
    ip -n $ns link set wg0 up
    printf '[Interface]\nPrivateKey = %s\nAddress = 198.51.100.2/32\n\n[Peer]\nPublicKey = %s\n' \
        "$ours" "$(echo "$theirs" | wg pubkey)"
    printf 'AllowedIPs = 198.51.100.0/24\nEndpoint = 192.0.2.2:51820\nPersistentKeepalive = 25\n'
    ;;
slow) tc qdisc replace dev vpc-peer0 root netem delay 200ms loss 5% ;;
down)
    ip link del vpc-peer0 2>/dev/null || true
    ip netns del $ns 2>/dev/null || true
    ;;
*) echo "usage: wg-peer.sh up|slow|down" >&2; exit 2 ;;
esac
