"""What a refusal of an argument says, because the page shows these words as they are; and paths that come as bytes."""
import pytest

from vpc.common import registry
from vpc.common.protocol import b64u


@pytest.mark.parametrize("action,args,name", [
    ("vpc.devices.rename", {"device": "a", "label": "\ud800"}, "label"), ("files.stat", {"path": "/\udcff"}, "path"),
    ("files.trash", {"items": ["/a", "/\ud800"]}, "items"),
])
def test_half_a_character_is_refused_in_words_of_our_own(action, args, name):
    with pytest.raises(ValueError) as refused:
        registry.validate(action, args)
    assert str(refused.value) == f"{name}: this text has a character that cannot be stored"


@pytest.mark.parametrize("raw", [b"", b"a", b"/a\0b", b"/a/../b", b"/" + b"a" * 4096])
def test_a_path_as_bytes_is_checked_like_one_as_text(raw):
    with pytest.raises(ValueError):
        registry.validate("files.stat", {"path_b": b64u(raw)})
    with pytest.raises(ValueError):
        registry.validate("files.trash", {"items_b": [b64u(b"/ok"), b64u(raw)]})
