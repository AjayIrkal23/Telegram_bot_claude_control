"""7: resize, two clients of different size, reconnect, history snapshot, live scrollback, pane cwd."""
import os, re, sys, time
from h import *

print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip())
odd = os.path.join(HERE, "a b ;#(touch PWNED)")
os.makedirs(odd, exist_ok=True)
new("r", cwd=odd.replace("#", "##") + "/")
time.sleep(0.4)
print("start folder:", fmt("r", "#{pane_current_path}").endswith("a b ;#(touch PWNED)"), "| injected command ran:",
      os.path.exists(os.path.join(HERE, "PWNED")) or os.path.exists(os.path.join(odd, "PWNED")))
size = lambda: fmt("r", "#{window_width}x#{window_height}")
phone = Client("r", 44, 20); phone.read(1.0); print("phone attaches 44x20       ->", size())
desk = Client("r", 150, 40); desk.read(1.0); print("desktop attaches 150x40    ->", size())
phone.send("echo from-phone\r"); phone.read(0.6); print("phone types                ->", size())
desk.send("echo from-desk\r"); desk.read(0.6); print("desktop types              ->", size())
desk.resize(100, 30); desk.read(0.8); print("desktop resizes to 100x30  ->", size())
desk.send("tput cols; tput lines\r"); desk.read(0.6)
print("program inside sees        ->", [l for l in screen("r").splitlines() if l.strip().isdigit()][-2:])
desk.close(); phone.read(0.8); print("desktop leaves             ->", size())
phone.send("\x02d"); time.sleep(0.5); phone.close(); print("all gone, session alive    ->", t("has-session", "-t", "=r") or "yes")

keys("r", "for i in $(seq 1 300); do echo line-$i; done", "Enter"); time.sleep(0.6)
c = Client("r", 44, 20); first = c.read(1.5).decode(errors="replace")
print(f"reconnect: last lines repainted {'line-300' in first}, older lines in the stream {'line-100' in first}; {len(first)} B")
hist = screen("r", "-e", "-J", "-S", "-10000", "-E", "-1").splitlines()
vis = screen("r").splitlines()
print(f"history snapshot (-S -10000 -E -1): {len(hist)} lines, first 'line-1' in it {'line-1' in hist}, overlap with screen {len(set(hist) & set(v for v in vis if v.startswith('line-')))}")
print("state for the UI:", fmt("r", "alt=#{alternate_on} mouse=#{mouse_any_flag} cursor=#{cursor_flag} in_mode=#{pane_in_mode} cmd=#{pane_current_command} dir=#{b:pane_current_path} idle_since=#{window_activity} attached=#{session_attached}"))
c.close(); t("kill-server")

# would a client without the alternate screen collect the lines itself (native scrollback)?
for label, rate in (("fast", None), ("slow 30 KB/s", 30_000)):
    new("s", x=80, y=24); t("set", "-as", "terminal-overrides", ",*:smcup@:rmcup@"); time.sleep(0.4)
    c = Client("s"); c.read(1.0)
    keys("s", "for i in $(seq 1 20000); do echo n-$i-; done", "Enter")
    got = c.read(20, quiet=1.0, rate=rate)
    seen = {int(x) for x in re.findall(rb"n-(\d+)-", got)}
    print(f"smcup off, {label:13}: client saw {len(seen):5} of 20000 lines; alt screen used {b'1049h' in got}; CSI-S scrolls {len(re.findall(rb'\x1b\[\d*S', got))}")
    c.close(); t("kill-server")
print("PWNED anywhere:", any("PWNED" == f for _, _, fs in os.walk(HERE) for f in fs))
done()
