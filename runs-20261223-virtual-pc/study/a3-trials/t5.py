"""5: huge output with a fast, a slow and a stalled reader; Ctrl-C during a flood; history memory."""
import os, re, sys
from h import *

print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip())

def server_mb():
    pid = t("display-message", "-p", "#{pid}")
    return int(subprocess.run(["ps", "-o", "rss=", "-p", pid], capture_output=True, text=True).stdout or 0) // 1024

def wait_done(name, mark, limit=60):
    start = time.time()
    while time.time() - start < limit:
        if any(l.startswith(mark) for l in screen(name).splitlines()):
            return time.time() - start
        time.sleep(0.05)
    return None

def flood(label, rate, stall=0.0, cmd="yes | head -c 50M"):
    new("f"); time.sleep(0.4)
    c = Client("f"); c.read(1.0)
    keys("f", f"{cmd}; printf 'FLOOD-%s\\n' DONE", "Enter")
    start, total, tail, took = time.time(), 0, b"", None
    if stall:
        took = wait_done("f", "FLOOD-DONE")
        time.sleep(max(0, stall - (time.time() - start)))
    while time.time() - start < 60:
        b = c.read(0.25, quiet=0.25, rate=rate)
        total += len(b); tail = (tail + b)[-20000:]
        if took is None and wait_done("f", "FLOOD-DONE", 0.01) is not None:
            took = time.time() - start
        if took is not None and b"FLOOD-DONE" in tail and not b:
            break
    lines = t("display-message", "-p", "-t", "=f:", "#{history_size}/#{history_limit}")
    print(f"{label:34} program ended after {took:5.1f}s | client got {total/1024:8.0f} KB in {time.time()-start:5.1f}s | "
          f"ends on the right screen: {b'FLOOD-DONE' in tail} | history {lines} | server {server_mb()} MB")
    c.close(); t("kill-server")

flood("fast reader", None)
flood("slow phone, 100 KB/s", 100_000)
flood("stalled 8 s, then fast", None, stall=8)

new("k"); time.sleep(0.4)
c = Client("k"); c.read(1.0)
keys("k", "yes", "Enter"); time.sleep(3)          # nothing is read for 3 s: the worst case
start = time.time(); c.send("\x03")
while time.time() - start < 20 and fmt("k", "#{pane_current_command}") != "bash":
    time.sleep(0.02)
print(f"Ctrl-C through the client while it is stalled: 'yes' gone after {1000*(time.time()-start):.0f} ms")
got = b""
while True:
    b = c.read(1.0)
    got += b
    if not b:
        break
print(f"   then drained {len(got)/1024:.0f} KB, last line shows the prompt: {screen('k').rstrip().endswith('$')}")
c.close(); t("kill-server")

# memory of a full history: 10 000 lines of 200 coloured cells
new("h", x=200, y=50); time.sleep(0.4)
base = server_mb()
keys("h", "for i in $(seq 1 12000); do printf '\\e[38;2;%d;9;9m%0200d\\e[0m\\n' $((i%255)) $i; done; echo FILL-DONE", "Enter")
wait_done("h", "FILL-DONE")
print(f"full history (10000 lines x 200 cols, true colour): server {base} -> {server_mb()} MB;",
      "history", fmt("h", "#{history_size}"))
t0 = time.time(); cap = screen("h", "-e", "-J", "-S", "-10000", "-E", "-1")
print(f"capture-pane of all of it: {len(cap)/1024:.0f} KB in {1000*(time.time()-t0):.0f} ms")
done()
