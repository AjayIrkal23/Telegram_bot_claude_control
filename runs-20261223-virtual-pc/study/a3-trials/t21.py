"""21: eight terminals at once, each with a viewer, all writing 200 000 lines together."""
import asyncio, os, subprocess, time
import h
h.CONF = os.path.join(h.HERE, "final.tmux.conf")
from h import *
import bridge

env = {"HOME": HOME, "PATH": "/usr/bin:/bin", "TERM": "xterm-256color", "LANG": "C.UTF-8"}

def rss(pattern):
    out = subprocess.run(["ps", "-eo", "rss=,args="], capture_output=True, text=True).stdout.splitlines()
    mine = [int(l.split()[0]) for l in out if pattern in l and SOCK in l]
    return len(mine), sum(mine) // 1024

async def main():
    names = [f"t{i}" for i in range(8)]
    for n in names:
        new(n)
    await asyncio.sleep(0.8)
    viewers, got = {}, {n: bytearray() for n in names}
    for n in names:
        def take(b, n=n):
            got[n].extend(b); del got[n][:-30000]; viewers[n].ack(len(b))
        viewers[n] = bridge.Viewer([TMUX, "-u", "-S", SOCK, "-f", h.CONF, "attach", "-t", f"={n}"], env, 100, 30, take)
    await asyncio.sleep(1.0)
    start = time.time()
    for n in names:
        viewers[n].write(f"seq 1 200000; printf 'END-%s\\n' {n}\r".encode())   # the echoed command has no END-t0
    while time.time() - start < 90 and not all(f"END-{n}".encode() in got[n] for n in names):
        await asyncio.sleep(0.1)
    ok = sum(f"END-{n}".encode() in got[n] for n in names)
    pid = t("display-message", "-p", "#{pid}")
    server = int(subprocess.run(["ps", "-o", "rss=", "-p", pid], capture_output=True, text=True).stdout) // 1024
    print(f"{ok}/8 terminals showed their last line after {time.time()-start:.1f} s; history {fmt('t0', '#{history_size}')} lines each; "
          f"tmux server {server} MB, {rss('attach')[0]} viewer clients {rss('attach')[1]} MB")
    for v in viewers.values():
        v.close()
    await asyncio.sleep(0.3)
    t("kill-server"); done()

asyncio.run(main())
