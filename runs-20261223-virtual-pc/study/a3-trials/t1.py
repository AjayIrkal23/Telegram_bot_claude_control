"""1: attach redraw, true colour / 256, UTF-8 with and without locale, pane environment."""
import re
from h import *

print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip())
new("a")
time.sleep(0.5)
keys("a", "printf '\\e[38;2;255;100;7mTRUE\\e[0m \\e[38;5;208mX256\\e[0m \\u250c\\u2500\\u2510 \\u2713 \\u65e5\\u672c \\U1F600\\n'", "Enter")
keys("a", "echo TERM=$TERM LANG=$LANG; locale charmap; tput colors; tput cols; tput lines", "Enter")
time.sleep(0.7)

def show(label, **kw):
    c = Client("a", **kw)
    b = c.read(2.0)
    s = b.decode(errors="replace")
    col = sorted(set(re.findall(r"\x1b\[[0-9;:]*?(38;2;\d+;\d+;\d+|38:2:[:\d]+|38;5;\d+|38:5:\d+)", s)))
    uni = [ch for ch in ("┌─┐", "✓", "日本", "😀") if ch in s]
    print(f"{label}: {len(b)} B, colours {col}, utf8 shown {uni}")
    c.close()
    return b

first = show("attach xterm-256color, -u, RGB feature")
print("  alternate screen entered:", b"\x1b[?1049h" in first, "| clear:", b"\x1b[H\x1b[2J" in first or b"\x1b[2J" in first)
show("attach no -u, no locale at all   ", flags=(), env={"HOME": HOME, "PATH": "/usr/bin:/bin", "TERM": "xterm-256color"})
show("attach no -u, LANG=C.UTF-8       ", flags=(), env={"HOME": HOME, "PATH": "/usr/bin:/bin", "TERM": "xterm-256color", "LANG": "C.UTF-8"})
print(t("set", "-su", "terminal-features"), end="")
show("attach without the RGB feature   ")
show("attach -T RGB instead of config  ", extra=("-T", "RGB"))
print("pane says:", [l for l in screen("a").splitlines() if l.startswith(("TERM=", "UTF", "256", "80", "24", "ANSI"))])
print("capture -e keeps colour:", re.findall(r"38;2;\d+;\d+;\d+|38:2:[:\d]+|38;5;\d+", screen("a", "-e")))
done()
