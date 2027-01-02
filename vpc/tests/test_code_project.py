"""Which project a path belongs to (contracts 23.1), where folders are not what their names say: a root that is reached through a
link, a root inside a root, and a link that nobody may follow."""
from vpc.agent.code.project import root_of


def made(at, *names: str) -> None:
    for name in names:
        (at / name).mkdir(parents=True)


def test_a_root_that_is_reached_through_a_link(tmp_path):
    """girni: ~/CODE_FILES is a link to ~/Documents/CODE_FILES, and ~/Documents is a root of its own."""
    made(tmp_path, "Documents/CODE_FILES/plain/deep")
    (tmp_path / "CODE_FILES").symlink_to(tmp_path / "Documents" / "CODE_FILES")
    roots = [str(tmp_path / "Documents" / "CODE_FILES"), str(tmp_path / "Documents")]
    # the answer keeps the names that he came by, so that the tree and the open file agree
    assert root_of(str(tmp_path / "CODE_FILES/plain/deep/a.txt"), roots) == (str(tmp_path / "CODE_FILES/plain"), False)
    linked = [str(tmp_path / "CODE_FILES")]
    assert root_of(str(tmp_path / "Documents/CODE_FILES/plain/deep/a.txt"), linked) == (str(tmp_path / "Documents/CODE_FILES/plain"), False)


def test_the_nearest_root_decides_whatever_their_order(tmp_path):
    made(tmp_path, "Documents/CODE_FILES/plain", "Documents/.hidden/x")
    roots = [str(tmp_path / "Documents"), str(tmp_path / "Documents" / "CODE_FILES")]

    def of(name: str) -> str:
        return root_of(str(tmp_path / name), roots)[0]
    assert of("Documents/CODE_FILES/plain/a.txt") == str(tmp_path / "Documents/CODE_FILES/plain")
    assert of("Documents/CODE_FILES/a.txt") == str(tmp_path / "Documents/CODE_FILES")       # a root is a folder of the one around it
    assert of("Documents/.hidden/x/a.txt") == str(tmp_path / "Documents/.hidden/x")         # a hidden folder is no project


def test_a_link_beside_it_that_nobody_may_follow(tmp_path):
    made(tmp_path, "CODE_FILES/plain/deep", "closed/odd")
    (tmp_path / "CODE_FILES" / "odd").symlink_to(tmp_path / "closed" / "odd")
    (tmp_path / "closed").chmod(0)
    try:
        roots = [str(tmp_path / "CODE_FILES")]
        assert root_of(str(tmp_path / "CODE_FILES/plain/deep/a.txt"), roots) == (str(tmp_path / "CODE_FILES/plain"), False)
    finally:
        (tmp_path / "closed").chmod(0o755)
