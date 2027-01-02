import pytest

from vpc.common import protocol
from vpc.common.protocol import VpcError, b64u, lp, unb64u


def test_lp_prefixes_each_part_with_its_length():
    assert lp("ab", b"c") == b"\x00\x02ab\x00\x01c"
    assert lp() == b""
    assert lp("é") == b"\x00\x02\xc3\xa9"          # text goes in as UTF-8
    assert lp("") == b"\x00\x00"


def test_lp_keeps_parts_apart():
    assert lp("ab", "c") != lp("a", "bc")


def test_lp_refuses_a_part_that_does_not_fit_two_bytes():
    assert lp("x" * 65535)[:2] == b"\xff\xff"
    with pytest.raises(ValueError):
        lp("x" * 65536)


def test_b64u_has_no_padding_and_round_trips():
    for data in (b"", b"a", b"ab", b"abc", bytes(range(256))):
        text = b64u(data)
        assert "=" not in text and "+" not in text and "/" not in text
        assert unb64u(text) == data
    assert b64u(b"\xfb\xff") == "-_8"


@pytest.mark.parametrize("bad", ["a", "ab=", "ab+/", "ab c", "abé", "ab\n", None, 5])
def test_unb64u_refuses_what_is_not_b64u(bad):
    with pytest.raises(ValueError):
        unb64u(bad)


def test_vpc_error_carries_code_message_and_extra():
    error = VpcError("need_danger", "no", {"why": "x"})
    assert (error.code, error.msg, error.extra) == ("need_danger", "no", {"why": "x"})
    assert str(error) == "no"
    assert VpcError("busy", "later").extra == {}


def test_the_codes_of_contracts_5_5():
    assert set(protocol.CODES) == {
        "bad_args", "unknown_action", "need_signed", "not_found", "not_supported", "locked", "need_pin", "wrong_pin",
        "wrong_token", "locked_out", "need_pin_setup", "wrong_login", "login_held", "need_phone", "not_shown",
        "pass_refused", "clock_wrong", "need_danger", "refused", "busy", "failed", "timeout"}
    assert (protocol.CLOSE_NOT_ALLOWED, protocol.CLOSE_LOCKED_OUT, protocol.CLOSE_NO_AUTH,
            protocol.CLOSE_TOO_BIG, protocol.CLOSE_RESTARTING) == (4001, 4003, 4008, 4009, 1012)
