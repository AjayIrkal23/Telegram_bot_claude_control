"""Whose a file is: a save takes it neither from its owner nor from its group, and a link is given away itself."""
import errno
import hashlib
import os

import pytest

from vpc.common import files
from vpc.common.protocol import VpcError

OLD = hashlib.sha256(b"old").hexdigest()


@pytest.fixture
def page(tmp_path, monkeypatch):
    """A file that a save cannot give back to whom it belongs."""
    def not_mine(fd, uid, gid):
        raise PermissionError(errno.EPERM, "Operation not permitted")

    monkeypatch.setattr(os, "fchown", not_mine)
    (tmp_path / "page").write_text("old")
    return tmp_path / "page"


def refused(page) -> str:
    with pytest.raises(VpcError) as caught:
        files.write(str(page), "new", OLD)
    assert caught.value.extra == {"reason": "permission"}
    assert page.read_text() == "old" and os.listdir(page.parent) == ["page"]
    return caught.value.msg


def test_a_save_does_not_take_a_file_from_its_owner(page, monkeypatch):
    owner = page.stat().st_uid
    monkeypatch.setattr(os, "geteuid", lambda: owner + 1)
    assert "somebody else" in refused(page)


@pytest.mark.parametrize("mode", [0o640, 0o664])
def test_a_save_does_not_take_a_file_from_a_group_that_has_rights(page, mode):
    page.chmod(mode)                            # as www-data, of which he is no member
    assert "group" in refused(page)


@pytest.mark.parametrize("mode", [0o644, 0o600])
def test_a_group_that_may_do_what_everybody_may_loses_nothing(page, mode):
    page.chmod(mode)
    files.write(str(page), "new", OLD)
    assert page.read_text() == "new"


def test_a_new_owner_is_given_to_a_link_itself(tmp_path):
    os.symlink("nowhere", tmp_path / "link")            # its target, followed, is not there
    assert files.chown([str(tmp_path / "link")], str(os.getuid()), str(os.getgid())) == {"done": 1}
