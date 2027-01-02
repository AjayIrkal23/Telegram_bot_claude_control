"""The terminal (adding-a-pc.md 3.10): choices by number, secrets without an echo, `?` shows the hint, `<` goes back,
yes or no as y/N, and QR codes of half blocks."""
import getpass
import shutil


class Back(Exception):
    """`<` was typed."""


class Terminal:
    def __init__(self, read=input, secret=getpass.getpass, write=print, columns: int | None = None,
                 colour: bool | None = None):
        import sys
        self.read, self.secret, self.write = read, secret, write
        self.columns = columns or shutil.get_terminal_size((80, 24)).columns
        self.colour = sys.stdout.isatty() if colour is None else colour

    def say(self, *lines: str) -> None:
        for one in lines:
            self.write(one)

    def _answer(self, ask, prompt: str, hint: str) -> str:
        while True:
            found = ask(f"{prompt} ").strip()
            if found == "<":
                raise Back()
            if found != "?":
                return found
            self.say(hint or "There is nothing more to say about this.")

    def line(self, prompt: str, hint: str = "") -> str:
        return self._answer(self.read, prompt, hint)

    def hidden(self, prompt: str, hint: str = "") -> str:
        return self._answer(self.secret, prompt, hint)

    def yes(self, prompt: str, default: bool = False) -> bool:
        found = self.line(f"{prompt} {'Y/n' if default else 'y/N'}").lower()
        return default if not found else found in ("y", "yes")

    def pick(self, labels: list[str], hints: list[str] | None = None, default: int | None = 0, hint: str = "") -> int:
        """The position of the one that was chosen."""
        for number, label in enumerate(labels, 1):
            self.say(f"  {number}) {label}")
            if hints and hints[number - 1]:
                self.say(f"     {hints[number - 1]}")
        while True:
            found = self.line("Choose a number" + (f" [{default + 1}]:" if default is not None else ":"), hint)
            if not found and default is not None:
                return default
            if found.isdigit() and 0 < int(found) <= len(labels):
                return int(found) - 1

    def qr(self, rows: list[str]) -> None:
        """Black on white whatever the colours of the terminal are, with a light border."""
        if self.columns < 60 or len(rows) + 4 > self.columns:
            return
        width = len(rows) + 4
        light = "0" * width
        full = [light, light, *(f"00{row}00" for row in rows), light, light]
        for top, bottom in zip(full[::2], full[1::2] + [light]):
            drawn = "".join({"00": " ", "10": "▀", "01": "▄", "11": "█"}[a + b] for a, b in zip(top, bottom))
            self.say(f"\x1b[30;107m{drawn}\x1b[0m" if self.colour else drawn)
