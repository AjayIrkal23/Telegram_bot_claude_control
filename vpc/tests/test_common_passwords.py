"""The rule for the name and the password of the web login (contracts 25.1)."""
import gzip

import pytest

from vpc.common import passwords

GOOD = "Tr0mbone-under-the-bridge"


@pytest.mark.parametrize("user,password,said", [
    ("ajay", GOOD, ""),
    ("AjAy.x_1-@.in", GOOD, ""),                                        # capitals count as small letters
    ("aj", GOOD, passwords.NAME),
    ("a" * 65, GOOD, passwords.NAME),
    ("ajay irkal", GOOD, passwords.NAME),
    ("ajäy", GOOD, passwords.NAME),
    ("ajay", "short-one-1", passwords.SHORT),
    ("ajay", "Tr0mbone  . ", ""),                                       # blanks count
    ("ajay", "x" * 129, passwords.LONG),
    ("ajay", GOOD + "-AJAY", passwords.HOLDS_NAME),
    ("ajay", "the girni office-2026", passwords.HOLDS_NAME),           # the name of one of his PCs
    ("ajay", "a long lab password here", ""),                           # "lab" is too short to count
    ("ajay", "aaaaaaaaaaaa", passwords.ROW),
    ("ajay", "AaAaAaAaAaAa", passwords.ROW),
    ("ajay", "123456123456", passwords.ROW),
    ("ajay", "654321654321", passwords.ROW),
    ("ajay", "789012345678", passwords.ROW),                            # digits go round
    ("ajay", "abcdefghijklmnop", passwords.ROW),
    ("ajay", "xyzxyzxyzxyzx", passwords.ROW),                           # also with a last part that is cut
    ("ajay", "password1234", passwords.KNOWN),
    ("ajay", "PassWord1234", passwords.KNOWN),                          # without regard to capitals
    ("ajay", "correct-horse-stapler-77", ""),
])
def test_the_sentence_for_him(user, password, said):
    assert passwords.check(user, password, ["girni", "lab"]) == said


def test_the_list_is_the_long_part_of_the_one_that_thieves_try():
    lines = gzip.decompress(passwords.LIST.read_bytes()).split(b"\n")[:-1]
    assert len(lines) == 31144 and min(len(line) for line in lines) == 12
    assert passwords.LIST.stat().st_size < 220_000


def test_the_same_letters_from_another_keyboard_are_the_same_password():
    assert passwords.text_of("cafe\u0301 au lait") == passwords.text_of("caf\u00e9 au lait")
    assert passwords.name_of("Ajay") == "ajay"
