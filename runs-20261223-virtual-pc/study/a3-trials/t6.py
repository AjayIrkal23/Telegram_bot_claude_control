"""6: slow and stalled readers under flood, watched once a second: who waits, who is slowed, does Ctrl-C get through."""
import os, sys, time
from h import *

print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip())

def state(c, name):
    pid = t("display-message", "-p", "#{pid}")
    cpu = subprocess.run(["ps", "-o", "rss=,cputime=", "-p", pid], capture_output=True, text=True).stdout.split()
    return (f"cmd={fmt(name, '#{pane_current_command}'):5} clients={len(t('list-clients', '-F', '#{client_name}').split())} "
            f"written={fmt(name, '#{client_written}') if False else ''}server={int(cpu[0])//1024}MB cpu={cpu[1]} alive={c.p.poll() is None}")

def run(label, rate, send_ctrl_c_at, total_s, cmd="yes"):
    new("k"); time.sleep(0.4)
    c = Client("k"); c.read(1.0)
    keys("k", cmd, "Enter")
    start, got, sent, last = time.time(), 0, False, 0
    print(f"--- {label}")
    while time.time() - start < total_s:
        if rate:
            b = c.read(0.2, quiet=0.2, rate=rate); got += len(b)
        else:
            time.sleep(0.2)
        el = time.time() - start
        if not sent and el >= send_ctrl_c_at:
            c.send("\x03"); sent = True; print(f"  t={el:4.1f}s Ctrl-C written to the client pty")
        if el - last >= 2:
            last = el; print(f"  t={el:4.1f}s got={got//1024}KB {state(c, 'k')}")
    b = b""
    end = time.time() + 6
    while time.time() < end:
        more = c.read(1.0)
        b += more
        if not more:
            break
    print(f"  after draining {len(b)//1024} KB: {state(c, 'k')} | prompt on screen: {screen('k').rstrip().endswith('$')}")
    c.close(); t("kill-server")

run("stalled reader, Ctrl-C at 3 s", None, 3, 10)
run("slow reader 100 KB/s, Ctrl-C at 3 s", 100_000, 3, 10)
print("new-session attempts that failed right after kill-server:", sorted(set(RACES)))
done()
