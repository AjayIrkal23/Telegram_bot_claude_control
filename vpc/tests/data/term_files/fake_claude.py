#!/usr/bin/env python3
"""A stand-in for Claude Code in a terminal: the keys, pastes, colours and boxes that matter, and nothing behind them.

    text, Enter          says it back: "you said: a|b"      ESC CR (Shift+Enter)   a new line in the input
    a paste              "pasted 3 lines", sends nothing     ESC [ Z (Shift+Tab)    the next mode
    "ask", Enter         a question, answered with the arrows and Enter             Esc    "interrupted"
    "full", Enter        full screen with the mouse on; q goes back                 "quit", Enter    ends

It reads keys as the real one does: raw, with a pause that tells a lone Esc from the beginning of a sequence."""
import os
import re
import select
import shutil
import signal
import sys
import termios
import tty

ORANGE, GREY, BLUE, OFF = "\x1b[38;2;215;119;87m", "\x1b[38;2;153;153;153m", "\x1b[38;2;87;105;247m", "\x1b[0m"
MODES = ("normal", "accept edits", "plan mode")
CHOICES = ("1. Yes", "2. Yes, and do not ask again", "3. No")
KEY = re.compile(r"\x1b\[200~.*?\x1b\[201~|\x1b\[<[\d;]+[Mm]|\x1b\[[\d;]*[A-Za-z~]|\x1bO[A-Z]|\x1b\r|\x1b|[\s\S]", re.S)


def write(text: str) -> None:
    sys.stdout.write(text.replace("\n", "\r\n"))
    sys.stdout.flush()


def box(lines: list[str], color: str = ORANGE) -> str:
    """As wide as the window, with no gap in its frame."""
    width = max(20, shutil.get_terminal_size().columns) - 2
    rows = "".join(f"{color}│{OFF}{line[:width].ljust(width)}{color}│{OFF}\n" for line in lines)
    return f"{color}╭{'─' * width}╮{OFF}\n{rows}{color}╰{'─' * width}╯{OFF}\n"


class Fake:
    def __init__(self):
        self.text, self.mode, self.choice, self.full = "", 0, None, False

    def welcome(self) -> None:
        write(box([" ✻ Welcome to Claude Code!", "", "   /help for help"]))
        self.prompt()

    def prompt(self) -> None:
        shown = self.text.replace("\n", f"\n{GREY}…{OFF} ")
        write(f"{BLUE}❯{OFF} {shown}")

    def ask(self) -> None:
        rows = [f" {'❯' if i == self.choice else ' '} {text}" for i, text in enumerate(CHOICES)]
        write(box([" Do you want to make this edit to app.ts?", *rows], BLUE))

    def say(self, text: str) -> None:
        write(f"\n{ORANGE}⏺{OFF} {text}\n")
        self.prompt()

    def key(self, key: str) -> bool:
        """False: it ends."""
        if self.full:
            if key == "q":
                self.full = False
                write("\x1b[?1000l\x1b[?1006l\x1b[?1049l")
            elif key.startswith("\x1b[<"):
                write(f"mouse {key[3:]}\n")
        elif self.choice is not None:
            step = {"A": -1, "B": 1}.get(key[-1]) if key.startswith(("\x1b[", "\x1bO")) else None
            if step:
                self.choice = (self.choice + step) % len(CHOICES)
                self.ask()
            elif key == "\r":
                chosen, self.choice = CHOICES[self.choice], None
                self.say(f"chosen: {chosen}")
            elif key == "\x1b":
                self.choice = None
                self.say("interrupted")
        elif key.startswith("\x1b[200~"):
            pasted = key[6:-6].replace("\r", "\n")
            self.text += pasted
            write(f"{pasted}\n{GREY}[pasted {pasted.count(chr(10)) + 1} lines]{OFF}\npasted {pasted.count(chr(10)) + 1} lines\n")
            self.prompt()
        elif key == "\x1b\r":
            self.text += "\n"
            write(f"\n{GREY}…{OFF} ")
        elif key == "\x1b[Z":
            self.mode = (self.mode + 1) % len(MODES)
            write(f"\nmode: {MODES[self.mode]}\n")
            self.prompt()
        elif key == "\x1b":
            self.text = ""
            self.say("interrupted")
        elif key == "\r":
            text, self.text = self.text, ""
            if text == "quit":
                return False
            if text == "ask":
                self.choice = 0
                write("\n")
                self.ask()
            elif text == "full":
                self.full = True
                write("\x1b[?1049h\x1b[?1000h\x1b[?1006h\x1b[2J\x1b[H" + box([" full screen, q goes back"]))
            else:
                self.say(f"you said: {text.replace(chr(10), '|')}")
        elif key == "\x7f":
            if self.text:
                self.text = self.text[:-1]
                write("\b \b")
        elif key == "\x03":
            return False
        elif key.isprintable():
            self.text += key
            write(key)
        return True


def main() -> None:
    before = termios.tcgetattr(0)
    fake = Fake()
    tty.setraw(0)
    write("\x1b[?2004h")
    signal.signal(signal.SIGWINCH, lambda *_: None)         # a new size ends the wait below
    try:
        fake.welcome()
        held = b""
        while True:
            held += os.read(0, 65536)
            while select.select([0], [], [], 0.05)[0]:
                held += os.read(0, 65536)
            text = held.decode("utf-8", "replace")
            if "\x1b[200~" in text and "\x1b[201~" not in text:
                continue                                    # the rest of the paste is on its way
            held = b""
            for key in KEY.findall(text):
                if not fake.key(key):
                    return
    finally:
        write("\x1b[?2004l\n")
        termios.tcsetattr(0, termios.TCSADRAIN, before)


if __name__ == "__main__":
    main()
