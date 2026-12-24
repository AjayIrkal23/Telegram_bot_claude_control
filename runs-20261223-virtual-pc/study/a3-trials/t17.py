"""17: bridge.py against a real server: queries, Esc, a slow viewer under flood, typing meanwhile; activity and exit state."""
import asyncio, os, re, time
import h
h.CONF = os.path.join(h.HERE, "final.tmux.conf")
from h import *
import bridge

print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip())
LOG = os.path.join(HERE, "in.log")
env = {"HOME": HOME, "PATH": "/usr/bin:/bin", "TERM": "xterm-256color", "LANG": "C.UTF-8"}
attach = lambda name: [TMUX, "-u", "-S", SOCK, "-f", h.CONF, "attach", "-t", f"={name}"]

async def queries_and_esc():
    os.path.exists(LOG) and os.unlink(LOG)
    new("q", ["env", "-i", "PATH=/usr/bin:/bin", "/usr/bin/python3", "-I", os.path.join(HERE, "reader.py"), LOG])
    await asyncio.sleep(0.5)
    seen = bytearray()
    v = bridge.Viewer(attach("q"), env, 80, 24, lambda b: (seen.extend(b), v.ack(len(b))))
    await asyncio.sleep(1.0)
    open(LOG, "wb").close(); start = time.time(); v.write(b"\x1b")
    while not os.path.getsize(LOG) and time.time() - start < 2:
        await asyncio.sleep(0.003)
    ms = 1000 * (time.time() - start)
    await asyncio.sleep(0.3)
    print(f"  queries left in the viewer's stream: {len(bridge.QUERY.findall(bytes(seen)))} | lone Esc after {ms:.0f} ms | pane got {open(LOG,'rb').read()!r}")
    v.close(); await asyncio.sleep(0.2); t("kill-server")

async def slow_viewer(rate):
    new("f"); await asyncio.sleep(0.4)
    queue, got, peak, sizes = asyncio.Queue(), bytearray(), 0, []
    v = bridge.Viewer(attach("f"), env, 80, 24, lambda b: (sizes.append(len(b)), queue.put_nowait(b)))
    async def phone():                      # takes `rate` bytes a second and acknowledges what it has drawn
        while True:
            b = await queue.get(); await asyncio.sleep(len(b) / rate); got.extend(b); v.ack(len(b))
    task = asyncio.create_task(phone())
    await asyncio.sleep(0.8)
    keys("f", "yes | head -c 50M; printf 'FLOOD-%s\\n' DONE", "Enter"); start = time.time()
    while b"FLOOD-DONE" not in got[-30000:] and time.time() - start < 40:
        peak = max(peak, v.unacked); await asyncio.sleep(0.02)
    print(f"  viewer at {rate//1000} KB/s: end of the output on its screen after {time.time()-start:.1f} s, got {len(got)//1024} KB, "
          f"most unacknowledged {peak//1024} KB, {len(sizes)} messages (median {sorted(sizes)[len(sizes)//2]} B)")
    keys("f", "clear; yes", "Enter"); await asyncio.sleep(2); start = time.time(); v.write(b"\x03")
    while fmt("f", "#{pane_current_command}") != "bash" and time.time() - start < 20:
        await asyncio.sleep(0.01)
    print(f"  Ctrl-C through the bridge during an endless flood: stopped after {1000*(time.time()-start):.0f} ms")
    task.cancel(); v.close(); await asyncio.sleep(0.2); t("kill-server")

async def state():
    new("a"); await asyncio.sleep(0.4)
    act = lambda: (int(fmt("a", "#{session_activity}")), int(fmt("a", "#{window_activity}")))
    v = bridge.Viewer(attach("a"), env, 80, 24, lambda b: v.ack(len(b))); await asyncio.sleep(0.5)
    a0 = act(); await asyncio.sleep(2.2); keys("a", "echo output-only", "Enter"); await asyncio.sleep(0.5); a1 = act()
    await asyncio.sleep(2.2); v.write(b"x"); await asyncio.sleep(0.5); a2 = act()
    print(f"  session_activity moves on output only: {a1[0] != a0[0]}; on a viewer's key: {a2[0] != a1[0]}; window_activity on output: {a1[1] != a0[1]}")
    v.close(); await asyncio.sleep(0.2)
    t("new-session", "-d", "-s", "bad", "sleep 1; exit 3", ";", "set-option", "-t", "bad", "remain-on-exit", "on")
    await asyncio.sleep(1.6)
    print("  a command that fails, remain-on-exit on:", fmt("bad", "dead=#{pane_dead} status=#{pane_dead_status}"), "| text kept:", "Pane is dead" in screen("bad"))
    t("kill-server")

async def main():
    await queries_and_esc()
    for rate in (50_000, 1_000_000):
        await slow_viewer(rate)
    await state()
    done()

asyncio.run(main())
