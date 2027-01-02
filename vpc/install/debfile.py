"""Puts the .deb together (contracts 28.1) from a folder in the form of the package: release.json, opt/, install/, the
requirement files and deb/. release.sh uses it, and the setup, which builds the file for the next PC anew. Every file
is root's and has the time of the build, so the same folder gives the same bytes."""
import calendar
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from . import fileops

NAME = "docketrun-assist"
SCRIPTS = ("preinst", "postinst", "prerm", "postrm")
LIB = f"usr/lib/{NAME}"


def file_name(build: str) -> str:
    return f"{NAME}_{build.replace('-', '.')}_amd64.deb"


def build(source: Path, to: Path, run=subprocess.run) -> Path:
    number = json.loads((source / "release.json").read_text("utf-8"))["build"]
    epoch = calendar.timegm(time.strptime(number.split(".")[0], "%Y-%m-%d"))
    deb = source / "deb"
    with tempfile.TemporaryDirectory() as folder:
        top = Path(folder) / "top"
        fileops.folder(top, 0o755)
        for entry in sorted(source.iterdir()):
            fileops.copy_tree(entry, top / LIB / entry.name)
        fileops.write(top / "usr/bin" / f"{NAME}-setup", (deb / f"{NAME}-setup").read_bytes(), 0o755)
        fileops.write(top / "usr/share/applications" / f"{NAME}-setup.desktop",
                      (deb / f"{NAME}-setup.desktop").read_bytes(), 0o644)
        fileops.write(top / "usr/share/icons/hicolor/scalable/apps" / f"{NAME}.svg",
                      (deb / f"{NAME}.svg").read_bytes(), 0o644)
        size = sum(one.stat().st_size for one in top.rglob("*") if one.is_file()) // 1024 + 1
        values = {"@version@": number.replace("-", "."), "@build@": number, "@size@": str(size)}
        for name in ("control", *SCRIPTS):
            text = (deb / name).read_text("utf-8")
            for place, value in values.items():
                text = text.replace(place, value)
            fileops.write(top / "DEBIAN" / name, text.encode(), 0o644 if name == "control" else 0o755)
        for one in [top, *top.rglob("*")]:
            if one.is_dir():
                os.chmod(one, 0o755)
            os.utime(one, (epoch, epoch))
        to.parent.mkdir(parents=True, exist_ok=True)
        # gzip: xz splits by the number of processors, so two PCs would not make the same bytes
        run(["dpkg-deb", "-Zgzip", "--root-owner-group", "-b", str(top), str(to)],
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "SOURCE_DATE_EPOCH": str(epoch)},
            capture_output=True, check=True)
    os.chmod(to, 0o644)
    return to
