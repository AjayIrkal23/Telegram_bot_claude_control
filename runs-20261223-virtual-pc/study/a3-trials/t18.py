"""18: why the 50 KB/s viewer did not see the end: what arrives when, and the bridge's state."""
import asyncio, os, select, time
import h
h.CONF = os.path.join(h.HERE, "final.tmux.conf")
from h import *
import bridge

print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip())
env = {"HOME": HOME, "PATH": "/usr/bin:/bin", "TERM": "xterm-256color", "LANG": "C.UTF-8"}

async def main():
    rate = 50_000
    new("f"); await asyncio.sleep(0.4)
    queue, got, times = asyncio.Queue(), bytearray(), []
    v = bridge.Viewer([TMUX, "-u", "-S", SOCK, "-f", h.CONF, "attach", "-t", "=f"], env, 80, 24, lambda b: queue.put_nowait(b))
    start = time.time()

    async def phone():
        while True:
            b = await queue.get(); await asyncio.sleep(len(b) / rate); got.extend(b); v.ack(len(b))
            times.append((round(time.time() - start, 1), len(b)))

    task = asyncio.create_task(phone())
    await asyncio.sleep(0.8)
    keys("f", "yes | head -c 50M; printf 'FLOOD-%s\\n' DONE", "Enter")
    for i in range(14):
        await asyncio.sleep(1)
        pend = select.select([v.fd], [], [], 0)[0] != []
        print(f"  t={time.time()-start:4.1f} got={len(got)//1024:4} KB unacked={v.unacked//1024:3} KB paused={v.paused} "
              f"tail={v.tail!r} readable={pend} cmd={fmt('f', '#{pane_current_command}')} marker={b'FLOOD-DONE' in got}")
        if b"FLOOD-DONE" in got:
            break
    print("  last chunks (time, bytes):", times[-4:])
    print("  screen of the server ends with:", [l for l in screen("f").splitlines() if l.strip()][-2:])
    print("  last 80 bytes the viewer got:", bytes(got[-80:]))
    task.cancel(); v.close(); await asyncio.sleep(0.2); t("kill-server")
    done()

asyncio.run(main())
