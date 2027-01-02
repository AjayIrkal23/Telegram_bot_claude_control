"""The hash over the installed code (vpc/common/code_hash.py): vpc-root and the setup must get the same one."""
import subprocess
import sys

from vpc.common.code_hash import code_hash


def test_names_bytes_and_links_count_and_compiled_files_do_not(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "one.py").write_text("x = 1\n")
    first = code_hash(tmp_path)
    (tmp_path / "a" / "__pycache__").mkdir()
    (tmp_path / "a" / "__pycache__" / "one.cpython.pyc").write_bytes(b"compiled")
    assert code_hash(tmp_path) == first
    (tmp_path / "a" / "one.py").write_text("x = 2\n")
    changed = code_hash(tmp_path)
    assert changed != first
    (tmp_path / "a" / "one.py").rename(tmp_path / "a" / "two.py")
    renamed = code_hash(tmp_path)
    assert renamed != changed
    (tmp_path / "a" / "link").symlink_to("two.py")
    assert code_hash(tmp_path) != renamed


def test_it_needs_nothing_of_vpc_root(tmp_path):
    """The setup runs it with the plain Python of the system, before vpc-root exists."""
    program = "import sys; from vpc.common import code_hash; print(sorted(m for m in sys.modules if 'vpc.root' in m))"
    found = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True, check=True)
    assert found.stdout.strip() == "[]"
