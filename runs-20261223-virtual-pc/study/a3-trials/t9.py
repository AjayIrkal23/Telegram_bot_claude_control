"""9: vim, nano and htop inside an attached client with the final config; scratch HOME; nothing saved."""
import os, sys, time
import h
h.CONF = os.path.join(h.HERE, "final.tmux.conf")
from h import *

print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip(), "| config errors:", end=" ")
new("v", x=90, y=30); print(t("show-messages") if "ERR" in t("show-messages") else "none")
f = os.path.join(HERE, "sample.txt")
open(f, "w").write("alpha ┌─┐\nbeta\n" + "\n".join(f"row {i}" for i in range(500)))
c = Client("v", 90, 30); first = c.read(1.0)
print("first attach shows a config error:", b"tmux.conf:" in first or b"unknown" in first)

def app(label, command, expect, quit_keys, resize=False):
    keys("v", "clear", "Enter"); c.read(0.6)
    keys("v", command, "Enter")
    b = c.read(3.0, quiet=0.8).decode(errors="replace")
    alt, mouse = fmt("v", "#{alternate_on}"), fmt("v", "#{mouse_any_flag}")   # while the program is up
    extra = ""
    if resize:
        c.resize(60, 20); r = c.read(2.0, quiet=0.8); extra = f" | after resize to 60x20: {fmt('v', '#{pane_width}x#{pane_height}')}, repainted {len(r)} B"
        c.resize(90, 30); c.read(1.0)
    for k in quit_keys:
        c.send(k); time.sleep(0.4)
    c.read(1.0)
    back = fmt("v", "#{pane_current_command}")
    print(f"{label:6} drawn {all(e in b for e in expect)} ({len(b)} chars), alternate screen {alt}, mouse asked {mouse}{extra} | after quit: {back}")

app("vim", f"vim -n -i NONE {f}" if os.path.exists("/usr/bin/vim") else f"vi -n -i NONE {f}", ["alpha", "┌─┐"], ["\x1b", ":q!\r"], resize=True)
app("nano", f"nano {f}", ["GNU nano", "alpha"], ["typed", "\x18", "n"], resize=True)
app("htop", "htop", ["PID"], ["q"], resize=True)
print("file unchanged:", open(f).read().startswith("alpha ┌─┐\nbeta\nrow 0"))
c.close(); done()
