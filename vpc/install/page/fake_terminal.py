"""The setup in a terminal of 60 and of 100 columns, as pictures: the real text.py on the made-up PC of standin.py, with
the answers of a person. Not shipped.
  python3 fake_terminal.py <folder>        terminal-<way>-<columns>.png, and .txt with the same words"""
import re
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import fake_pc  # noqa: E402
import standin  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from vpc.install import text  # noqa: E402
from vpc.install.terminal import Terminal  # noqa: E402

V = fake_pc.values()
STOP = KeyboardInterrupt()
TWICE = [V["pin"], V["pin"]]
# what he types, in the order of the questions: the scene, how the run ends, and his answers
WAYS = {
    "his": ({"scene": "bot"}, "ok", ["", "", "3", "", "", "", V["line-ok"], "", "1", "", *TWICE, "1", "ajay",
                                     V["password"], V["password"], "y"]),
    "first": ({"scene": "alone"}, "ok", ["", "studio", "", "", "y", V["token-good"], "", "", "y"]),
    "wrong": ({"scene": "new"}, "ok", [
        "?", "good morning", "", "Office PC upstairs", "studio", "7", "1", V["line-down"], "my server", V["line-named"],
        V["line-ok"], V["token-unknown"], V["token-hook"], "y", "", "/nowhere", "", V["pin"], "1234", "1234", "1234",
        "", "", "n"]),
    "failed": ({"scene": "new"}, "failed", ["", "studio", "1", V["line-ok"], V["token-good"], "", "", "", "", "y"]),
    "menu": ({"scene": "all", "build": "2026-12-28.1"}, "ok", ["1", "y"]),
    "remove": ({"scene": "last"}, "ok", ["10", "y", "curl", "y"]),
    "broken": ({"scene": "broken"}, "back", ["2"]),
    "refused": ({"scene": "debian"}, "ok", []),
}
SIZE, HIGH, WIDE = 15, 20, 9
FACE = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"


class Person:
    """Types, and keeps what stands in the window: an answer to a hidden question is not in it."""

    def __init__(self, answers: list, columns: int):
        self.answers, self.shown = list(answers), []
        self.term = Terminal(read=lambda prompt: self.type(prompt, True), secret=lambda prompt: self.type(prompt, False),
                             write=lambda line="": self.shown.extend(str(line).split("\n")), columns=columns, colour=True)
        self.term.sleep = lambda seconds: time.sleep(0.01)

    def type(self, prompt: str, seen: bool) -> str:
        if not self.answers:
            raise EOFError
        answer = self.answers.pop(0)
        self.shown.append(prompt + (answer if seen else ""))
        return answer


def walk(way: str, columns: int) -> list[str]:
    scene, ends, answers = WAYS[way]
    bench = standin.Bench()
    bench.app = type("Nobody", (), {"new_key": lambda self: ""})()
    bench.scene({"at": 1} | scene)
    setup, launch = bench.setup, bench.launch
    bench.out.tapped = True

    def launched(*args, **more):
        kept = launch(*args, **more)

        def steps():
            for n in range(1, {"ok": len(kept.run.rows) + 1, "back": 0}.get(ends, 8)):
                kept.run.go(n)
                time.sleep(0.002)
            kept.run.end(ends)
        if not kept.run.ended:
            threading.Thread(target=steps, daemon=True).start()
        return kept
    setup.launch = launched
    person = Person(answers, columns)
    text.ask(setup, person.term)
    return person.shown


def draw(lines: list[str], columns: int, file: Path) -> None:
    """As a terminal shows it: what is longer than the window goes on in the next row, in the middle of a word too."""
    rows = []
    for line in lines:
        coded = line.startswith("\x1b")
        plain = re.sub(r"\x1b\[[0-9;]*m", "", line)
        rows += [(plain[at:at + columns], coded) for at in range(0, max(len(plain), 1), columns)]
    image = Image.new("RGB", (columns * WIDE + 16, len(rows) * HIGH + 16), "#1e1e1e")
    pen, face = ImageDraw.Draw(image), ImageFont.truetype(FACE, SIZE)
    for n, (row, coded) in enumerate(rows):
        y = 8 + n * HIGH
        if not coded:
            pen.text((8, y + 1), row, fill="#e6e6e6", font=face)
            continue
        for x, dot in enumerate(row):               # a code: half blocks, black on white
            left, half = 8 + x * WIDE, HIGH // 2
            pen.rectangle((left, y, left + WIDE - 1, y + HIGH - 1), fill="white")
            if dot in "▀█":
                pen.rectangle((left, y, left + WIDE - 1, y + half - 1), fill="black")
            if dot in "▄█":
                pen.rectangle((left, y + half, left + WIDE - 1, y + HIGH - 1), fill="black")
    image.save(file)


def main() -> None:
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    for way in sys.argv[2:] or WAYS:
        for columns in (60, 100):
            lines = walk(way, columns)
            draw(lines, columns, folder / f"terminal-{way}-{columns}.png")
            (folder / f"terminal-{way}-{columns}.txt").write_text("\n".join(lines) + "\n", "utf-8")
    print(f"{len(sys.argv[2:] or WAYS)} ways in a terminal of 60 and of 100 columns, in {folder}")


if __name__ == "__main__":
    main()
