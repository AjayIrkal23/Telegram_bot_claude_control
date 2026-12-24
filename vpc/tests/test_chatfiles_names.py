"""Names of files that come from outside (contracts 22.3)."""
import os

import pytest

from vpc.common.files import Upload
from vpc.common.files.names import clean_name, free_name

FAMILY = "\U0001f468\u200d\U0001f469\u200d\U0001f467"      # one emoji of three, held together by joiners


@pytest.mark.parametrize("given, made", [
    ("report.pdf", "report.pdf"),
    ("../x", "x"),
    ("../../etc/passwd", "passwd"),
    ("/etc/x", "x"),
    ("C:\\x\\y.txt", "y.txt"),
    ("..\\..\\y.txt", "y.txt"),
    ("..", "file"), (".", "file"), ("", "file"), ("x/", "file"), (" . .", "file"), ("\0", "file"),
    (".bashrc", "bashrc"), ("...ssh", "ssh"), (" .profile", "profile"), ("\u200d.bashrc", "bashrc"),
    ("a\0b\n\r\tc\x1b[31m.txt", "abc[31m.txt"),
    ("photo\u202egpj.exe", "photogpj.exe"),                         # shown as photoexe.jpg otherwise
    ("\u2066a\u2069\u200e\u200f\u061c\ufeff.txt", "a.txt"),
    ("a\u2028b\u2029.txt", "ab.txt"),
    ("half \ud83d.txt", "half .txt"),
    ("--checkpoint-action=exec=sh x.sh", "checkpoint-action=exec=sh x.sh"),
    ("-rf", "rf"),
    ("a - b.txt", "a - b.txt"),
    ("ಫೋಟೋ 1.jpg", "ಫೋಟೋ 1.jpg"),
    (f"{FAMILY}.jpg", f"{FAMILY}.jpg"),
    ("name with trailing space ", "name with trailing space"),
])
def test_a_name_from_outside(given, made):
    assert clean_name(given) == made
    assert clean_name(made) == made                                 # what is clean stays as it is


@pytest.mark.parametrize("given, ending", [
    ("a" * 296 + ".pdf", ".pdf"),
    ("ಫ" * 100 + ".jpg", ".jpg"),                                   # 3 bytes each: never cut inside a character
    ("a." + "b" * 298, "b"),
])
def test_a_long_name_keeps_its_ending(given, ending):
    made = clean_name(given)
    assert 190 < len(made.encode()) <= 200
    assert made.endswith(ending) and "\ufffd" not in made


@pytest.mark.parametrize("given", ["../x", "a\0b", ".", "ಫ" * 200, "\udcff\ud800.txt", "a" * 300, "~", "$(id)",
                                   "a\u202eb"])
def test_the_file_code_accepts_what_comes_out(given, tmp_path):
    part = Upload(str(tmp_path), clean_name(given), 1, 1)
    part.write(b"x")
    saved = part.finish()["saved"]
    assert os.path.dirname(saved) == str(tmp_path) and os.listdir(tmp_path) == [os.path.basename(saved)]


def test_a_name_that_is_free(tmp_path):
    folder = str(tmp_path)
    assert free_name(folder, "a.txt") == "a.txt"
    (tmp_path / "a.txt").touch()
    assert free_name(folder, "a.txt") == "a (2).txt"
    (tmp_path / "a (2).txt").mkdir()                                # a folder is in the way too
    (tmp_path / "a (3).txt").symlink_to("nowhere")                  # and a link that leads nowhere
    assert free_name(folder, "a.txt") == "a (4).txt"
    (tmp_path / "Makefile").touch()
    assert free_name(folder, "Makefile") == "Makefile (2)"
