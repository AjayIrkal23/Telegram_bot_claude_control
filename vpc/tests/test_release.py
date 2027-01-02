"""vpc/release.sh and release.py (contracts 28.1, install.md 1 step 3)."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
VPC = REPO / "vpc"
sys.path.insert(0, str(VPC))

import release  # noqa: E402
from vpc.install import releasefile  # noqa: E402

BUILD = "2027-01-02.3"
NAME = "docketrun-assist_2027.01.02.3_amd64.deb"
LIB = "usr/lib/docketrun-assist"
SHIPPED = {"bot.py", "agent.py", "sessions.py", "lead.py", "history.py", "projects.py", "vpc/__init__.py",
           "vpc/changes.json", "vpc/common/term.tmux.conf",
           "vpc/common/files/worker.py", "vpc/root/main.py", "vpc/agent/main.py", "vpc/agent/helpers/h.py",
           "vpc/screen/spare.py", "vpc/screen/stamp.py", "vpc/talk/main.py", "vpc/extension/gnome-42/extension.js",
           "vpc/extension/gnome-46/metadata.json", "web/index.html", "web/assets/a.js", "web/assets/a.js.br",
           "door/vpc-door", "install/main.py", "install/logo.jpg", "install/steps/bot.py", "systemd/vpc-root.service",
           "systemd/vpc-setup-boot.py", "requirements-app.txt", "requirements-bot.txt"}
LEFT_OUT = ("conftest.py", "test_bot.py", "fakechat.py", "chatrules.py", "leftovers.py", "listensim.py", ".env",
            "vpc/agent/.env", "vpc/root/.env.local", "CLAUDE.md", "vpc/pcs.json", "vpc/CLAUDE.md",
            "vpc/tests/test_a.py", "vpc/agent/CLAUDE.md", "vpc/root/__pycache__/main.pyc", "vpc/root/test_root.py",
            "vpc/install/page/look.mjs", "vpc/install/page/standin.py", "vpc/screen/fake_screen.py", "vpc/web/src/a.ts",
            "vpc/web/dist/old.js")
# what only the web build puts beside the page, and the setup of each PC writes itself
NOT_FROM_THE_PAGE = ("config.json", "manifest.webmanifest", "manifests/x.webmanifest", "assets/a.js.map")


def _put(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@pytest.fixture
def tree(tmp_path):
    """A small tree and the results of the two builds."""
    top = tmp_path / "a tree"                                               # a space in the path
    for rel in [*SHIPPED, *LEFT_OUT]:
        if not rel.startswith(("web/", "door/", "systemd/", "install/", "requirements")):
            _put(top / rel, f"# {rel}\n")
    for rel in SHIPPED:
        if rel.startswith(("systemd/", "install/", "requirements")):
            _put(top / "vpc" / rel, f"# {rel}\n")
    _put(top / "vpc/install/main.py", "import sys\nprint('setup', *sys.argv[1:])\n")
    # how the modules of the root are reached: an import, a program named by its file, an import of the app
    _put(top / "bot.py", "import os\nimport lead\n")
    _put(top / "lead.py", "PROGRAM = 'history.py'\n")
    _put(top / "vpc/agent/main.py", "def folders():\n    from projects import roots\n")
    _put(top / "listensim.py", "import bot\n")                              # a rig of the tests: nothing reaches it
    _put(top / "vpc/changes.json", json.dumps([{"build": BUILD, "what": ["new"]}]))
    shutil.copytree(VPC / "deb", top / "vpc/deb")
    shutil.copy(VPC / "install.sh", top / "vpc/install.sh")
    for rel in [*(one[4:] for one in SHIPPED if one.startswith("web/")), *NOT_FROM_THE_PAGE]:
        _put(tmp_path / "web" / rel, rel)
    _put(tmp_path / "door", "#!/bin/sh\n")
    (tmp_path / "door").chmod(0o755)
    return tmp_path


def _build(tree: Path, out: str = "out", tried: str = "22.04,24.04") -> Path:
    args = ["--tree", str(tree / "a tree"), "--web", str(tree / "web"), "--door", str(tree / "door"),
            "--out", str(tree / out), "--tried", tried]
    assert release.main(args) == 0
    return tree / out / NAME


def _listed(deb: Path) -> dict:
    """path -> (mode, owner) as dpkg-deb lists it."""
    out = subprocess.run(["dpkg-deb", "--contents", str(deb)], capture_output=True, text=True, check=True).stdout
    found = {}
    for line in out.splitlines():
        mode, owner, _, _, _, path = line.split(None, 5)
        found[path.removeprefix("./")] = (mode, owner)
    return found


def test_the_package_holds_exactly_the_files_of_install_md_and_is_roots(tree):
    found = _listed(_build(tree))
    files = {path for path, (mode, _) in found.items() if not mode.startswith("d")}
    beside = ("install/", "requirements-")
    own = {f"{LIB}/release.json", "usr/bin/docketrun-assist-setup",
           "usr/share/applications/docketrun-assist-setup.desktop",
           "usr/share/icons/hicolor/scalable/apps/docketrun-assist.svg",
           *(f"{LIB}/deb/{one.name}" for one in (VPC / "deb").iterdir())}
    want = {f"{LIB}/{rel}" if rel.startswith(beside) else f"{LIB}/opt/{rel}" for rel in SHIPPED}
    assert files == want | own, (files - want - own, want - files)
    assert {owner for _, owner in found.values()} == {"root/root"}
    assert found[f"{LIB}/opt/door/vpc-door"][0] == "-rwxr-xr-x" and found[f"{LIB}/opt/bot.py"][0] == "-rw-r--r--"


def test_the_control_file_names_what_it_depends_on_and_no_more(tree):
    deb = _build(tree)
    field = lambda name: subprocess.run(["dpkg-deb", "-f", str(deb), name], capture_output=True, text=True,  # noqa: E731
                                        check=True).stdout.strip()
    assert field("Package") == "docketrun-assist" and field("Version") == "2027.01.02.3"
    assert field("Depends") == "python3 (>= 3.10), python3-venv, python3-cryptography, curl, iw, tmux"
    assert field("Recommends") == field("Suggests") == ""


def test_release_json_fits_the_unpacked_package(tree):
    deb = _build(tree)
    subprocess.run(["dpkg-deb", "-x", str(deb), str(tree / "x")], check=True)
    found = releasefile.release(tree / "x" / LIB)
    assert found.build == BUILD and set(found.files) == SHIPPED
    assert json.loads((tree / "x" / LIB / "release.json").read_text())["tried"] == ["22.04", "24.04"]
    (tree / "x" / LIB / "opt/bot.py").write_text("changed")
    with pytest.raises(releasefile.Damaged, match="Download it again"):
        releasefile.release(tree / "x" / LIB)


def test_the_same_tree_gives_the_same_bytes(tree):
    one = hashlib.sha256(_build(tree, "one").read_bytes()).hexdigest()
    for path in (tree / "a tree").rglob("*"):
        os.utime(path, (1, 1))
    assert hashlib.sha256(_build(tree, "two").read_bytes()).hexdigest() == one


def test_install_sh_unpacks_below_the_cache_and_starts_the_setup_without_root(tree):
    _build(tree)
    home = tree / "home of u"
    home.mkdir()
    done = subprocess.run(["sh", str(tree / "out/install.sh"), "--dry-run"], capture_output=True, text=True,
                          env={"HOME": str(home), "PATH": "/usr/bin:/bin"}, timeout=60)
    assert done.stdout.strip() == "setup --dry-run", done.stderr
    assert (home / f".cache/docketrun-assist/2027.01.02.3/{LIB}/release.json").is_file()


def test_the_bot_of_the_real_tree_is_whole_and_without_its_tests(tmp_path):
    (tmp_path / "web").mkdir()
    shipped = release.files(REPO, tmp_path / "web", tmp_path / "door")
    names = {path.stem for path in REPO.glob("*.py")}
    root = {rel[:-3] for rel in shipped if "/" not in rel and rel.endswith(".py")}
    assert {"bot", "agent", "sessions"} <= root
    for rel, source in shipped.items():                                     # nothing that is imported is missing
        if rel.endswith(".py"):
            assert release.needs(source, names) <= root, (rel, release.needs(source, names) - root)
    assert not root & {"conftest", "leftovers", "chatrules", "listenrig", "listensim", "pcproc", "fakechat"}
    assert not [rel for rel in shipped if Path(rel).name in ("pcs.json", ".env", "CLAUDE.md", "AGENTS.md")
                or Path(rel).name.startswith(("test_", "fake")) or "/tests/" in rel]
    assert {"vpc/common/term.tmux.conf", "install/logo.jpg", "systemd/claude-rc-bot.service"} <= set(shipped)


@pytest.mark.parametrize("name, sources", [("requirements-app.txt", ["vpc/requirements.txt", "requirements.txt"]),
                                           ("requirements-bot.txt", ["requirements.txt"])])
def test_every_package_is_locked_with_its_sums(name, sources):
    text = (VPC / name).read_text()
    blocks = [block for block in text.replace("\\\n", " ").splitlines() if block and not block.startswith(("#", " "))]
    assert blocks and all("==" in block and "--hash=sha256:" in block for block in blocks)
    pinned = {block.split("==")[0]: block.split("==")[1].split()[0] for block in blocks}
    for source in sources:
        for line in (REPO / source).read_text().split():
            package, version = line.split("==")
            assert pinned[package] == version, (name, package)


def test_both_locked_files_pin_one_version_of_what_they_share():
    def pins(name):
        return {line.split("==")[0]: line.split("==")[1].split()[0]
                for line in (VPC / name).read_text().splitlines() if "==" in line and line[0] != "#"}

    app, bot = pins("requirements-app.txt"), pins("requirements-bot.txt")
    assert {name: app[name] for name in bot} == bot


@pytest.mark.skipif(os.environ.get("VPC_SLOW") != "1", reason="builds the page and the door: VPC_SLOW=1")
def test_release_sh_builds_the_real_files_and_leaves_nothing_in_the_tree(tmp_path):
    def status():
        return subprocess.run(["git", "status", "--porcelain"], cwd=REPO, capture_output=True, text=True).stdout

    before = status()
    subprocess.run(["bash", str(VPC / "release.sh"), "--out", str(tmp_path)], check=True, timeout=900)
    assert status() == before
    deb = next(tmp_path.glob("*.deb"))
    subprocess.run(["dpkg-deb", "-x", str(deb), str(tmp_path / "x")], check=True)
    found = releasefile.release(tmp_path / "x" / LIB)
    assert {"web/index.html", "web/tg/index.html", "door/vpc-door"} <= set(found.files)
    hosts = [pc["host"] for pc in json.loads((VPC / "pcs.json").read_text())]
    for page in ("web/index.html", "web/tg/index.html"):
        text = found.path(page).read_text()
        assert not [host for host in hosts if host in text] and "%PAGES%" not in text
    assert not [rel for rel in found.files if rel.endswith(".map")]
