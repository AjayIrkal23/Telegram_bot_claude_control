"""Pane program: turns on the terminal modes named on the command line and logs every input byte it receives."""
import os, sys, termios, tty

log, *modes = sys.argv[1:]
tty.setraw(0)
for m in modes:
    os.write(1, f"\x1b[?{m}h".encode())
os.write(1, b"READY\r\n")
with open(log, "ab", buffering=0) as f:
    while True:
        b = os.read(0, 4096)
        f.write(b)
        if b.endswith(b"q"):
            break
termios.tcflush(0, termios.TCIFLUSH)
