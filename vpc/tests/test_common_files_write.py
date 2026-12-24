"""The shared save as the editor uses it (contracts 23.1): up to 2 MiB, and new files."""
import hashlib
import os
import stat

import pytest

from vpc.common.files import change
from vpc.common.protocol import VpcError

MIB2 = 2_097_152


def failure(*args, **kwargs) -> VpcError:
    with pytest.raises(VpcError) as caught:
        change.write(*args, **kwargs)
    return caught.value


def test_the_editor_saves_up_to_2_mib_and_the_files_tab_stays_at_256_kib(tmp_path):
    path, old = str(tmp_path / "f"), "x" * 300_000
    (tmp_path / "f").write_text(old)
    digest = hashlib.sha256(old.encode()).hexdigest()
    assert "256 KiB" in failure(path, old, digest).msg and "256 KiB" in failure(path, "short", digest).msg
    saved = change.write(path, old + "y", digest, limit=MIB2)
    assert (tmp_path / "f").read_text() == old + "y"
    assert "2 MiB" in failure(path, "x" * (MIB2 + 1), saved["sha256"], limit=MIB2).msg
    (tmp_path / "f").write_bytes(b"x" * (MIB2 + 1))
    grown = hashlib.sha256(b"x" * (MIB2 + 1)).hexdigest()
    assert "2 MiB" in failure(path, "short", grown, limit=MIB2).msg and (tmp_path / "f").stat().st_size == MIB2 + 1


def test_an_empty_hash_makes_a_new_file_and_never_writes_over_one(tmp_path):
    mask = os.umask(0o027)
    try:
        saved = change.write(str(tmp_path / "new.ts"), "a\r\n", "")
    finally:
        os.umask(mask)
    assert (tmp_path / "new.ts").read_bytes() == b"a\r\n" and saved["size"] == 3
    assert stat.S_IMODE((tmp_path / "new.ts").stat().st_mode) == 0o640
    assert failure(str(tmp_path / "new.ts"), "b", "").code == "busy"
    os.symlink(tmp_path / "elsewhere", tmp_path / "dangling")
    assert failure(str(tmp_path / "dangling"), "b", "").code == "busy" and not (tmp_path / "elsewhere").exists()
    assert failure(str(tmp_path / "no-folder" / "f"), "b", "").code == "not_found"
    assert failure(str(tmp_path / "a\nb"), "b", "").code == "bad_args"
    assert sorted(os.listdir(tmp_path)) == ["dangling", "new.ts"]


@pytest.mark.parametrize("cut", ["fsync", "write"])
def test_a_new_file_that_is_cut_is_not_there_at_all(tmp_path, monkeypatch, cut):
    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, cut, full)
    error = failure(str(tmp_path / "f"), "new", "")
    monkeypatch.undo()
    assert error.extra == {"reason": "full"} and os.listdir(tmp_path) == []
