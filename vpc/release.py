"""Puts the release together from the tree (contracts 28.1): the package folder with its release.json, the .deb made
of it and install.sh beside it. vpc/release.sh builds the page and the door first and calls this."""
import argparse
import ast
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from vpc.install import debfile, fileops, releasefile  # noqa: E402

PARTS = ("common", "root", "agent", "screen", "talk", "extension/gnome-42", "extension/gnome-46")
STARTED = ("bot", "agent", "sessions")          # the modules of the root that the units and ssh start by themselves
NOTES = ("CLAUDE.md", "AGENTS.md", "README.md")
LOCKED = ("requirements-app.txt", "requirements-bot.txt")


def wanted(rel: Path) -> bool:
    """No test, stand-in, note, compiled file, source map or .env goes out."""
    name = rel.name
    if any(part in ("__pycache__", "tests", "qa") for part in rel.parts) or name == ".env" or name.startswith(".env."):
        return False
    # standin.py is the made-up PC that the setup's own pages are looked at with
    return not (name.startswith(("test_", "fake")) or name in (*NOTES, "standin.py")
                or name.endswith((".pyc", ".map", ".mjs")))


def needs(path: Path, names: set) -> set:
    """The modules of `names` that `path` imports, or starts as a program."""
    found = set()
    for node in ast.walk(ast.parse(path.read_bytes())):
        if isinstance(node, ast.Import):
            found |= {one.name.split(".")[0] for one in node.names}
        elif isinstance(node, ast.ImportFrom) and not node.level:
            found.add(node.module.split(".")[0])
        elif isinstance(node, ast.Constant) and str(node.value).endswith(".py"):
            found.add(node.value[:-3])
    return found & names


def modules(tree: Path, users: list[Path]) -> list[Path]:
    """The modules of the root that the bot and the app reach. The root also holds simulators and rigs of the tests,
    so neither a folder nor a name can say which belong to the product."""
    names = {path.stem for path in tree.glob("*.py")}
    todo = [*STARTED, *(name for path in users for name in needs(path, names))]
    reached = set()
    while todo:
        name = todo.pop()
        if name not in reached:
            reached.add(name)
            todo += needs(tree / f"{name}.py", names)
    return [tree / f"{name}.py" for name in sorted(reached)]


def files(tree: Path, web: Path, door: Path) -> dict[str, Path]:
    """What becomes /opt/vpc: path below it -> where it comes from (install.md 1, step 3)."""
    out = {}

    def add(source: Path, to: str, but=lambda rel: False) -> None:
        for path in sorted(source.rglob("*")):
            rel = path.relative_to(source)
            if path.is_file() and not path.is_symlink() and wanted(rel) and not but(rel):
                out[f"{to}/{rel.as_posix()}"] = path

    vpc = tree / "vpc"
    for part in PARTS:
        add(vpc / part, f"vpc/{part}")
    for name in ("__init__.py", "changes.json"):
        out[f"vpc/{name}"] = vpc / name
    # the page's settings and manifest are written by the setup of each PC, and name its PCs
    add(web, "web", lambda rel: rel.parts[0] in ("config.json", "manifests") or rel.name.startswith("manifest"))
    out["door/vpc-door"] = door
    add(vpc / "install", "install")
    add(vpc / "systemd", "systemd")
    for path in modules(tree, [source for rel, source in out.items() if rel.endswith(".py")]):
        out[path.name] = path
    for name in LOCKED:
        out[name] = vpc / name
    return out


def assemble(tree: Path, web: Path, door: Path, to: Path, tried: list[str]) -> str:
    """The package folder at `to`; answers the build."""
    build = json.loads((tree / "vpc/changes.json").read_text("utf-8"))[0]["build"]
    if not releasefile.BUILD.fullmatch(build):
        raise ValueError(f"vpc/changes.json begins with '{build}', which is no build")
    sums = {}
    for rel, source in files(tree, web, door).items():
        place = to / rel if rel.startswith(releasefile.BESIDE) else to / "opt" / rel
        fileops.copy_tree(source, place)
        sums[rel] = releasefile.digest(place)
    fileops.copy_tree(tree / "vpc/deb", to / "deb")
    told = {"build": build, "tried": tried, "files": dict(sorted(sums.items()))}
    fileops.write(to / "release.json", (json.dumps(told, indent=1) + "\n").encode(), 0o644)
    releasefile.release(to)                                             # reads as the setup will read it
    return build


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, required=True, help="the built page")
    parser.add_argument("--door", type=Path, required=True, help="the built door")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--tried", default="", help="the Ubuntu columns that have passed with this build: 22.04,24.04")
    parser.add_argument("--tree", type=Path, default=HERE.parent)
    a = parser.parse_args(argv)
    for built in (a.web / "index.html", a.door):
        if not built.is_file():
            sys.exit(f"{built} is not there")
    with tempfile.TemporaryDirectory() as folder:
        package = Path(folder) / "package"
        fileops.folder(package, 0o755)
        build = assemble(a.tree, a.web, a.door, package, [one for one in a.tried.split(",") if one])
        deb = debfile.build(package, a.out / debfile.file_name(build))
    fileops.write(a.out / "install.sh", (a.tree / "vpc/install.sh").read_bytes(), 0o755)
    print(deb)
    print(a.out / "install.sh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
