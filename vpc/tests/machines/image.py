"""Makes the images of the test machines (test-machines.md 2): Ubuntu's cloud image, checked against its SHA256SUMS,
then once, without a hand on it, what images/provision.sh puts into it, kept as `ready`.

    python vpc/tests/machines/image.py rebuild <column>

Also what is made once and lies below ~/.cache/vpc-machines: the authority of the test, the key that the runner comes
in with, the password of the users in a machine, and who the PC of the test is at the front and at Telegram."""
import asyncio
import hashlib
import json
import os
import secrets
import shutil
import ssl
import subprocess
import sys
import time
import urllib.request
from base64 import b32encode
from pathlib import Path

if __package__ in (None, ""):               # started as a file: import from the folder that holds vpc/
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from vpc.tests.machines import names, qemu  # noqa: E402
from vpc.tests.machines.machine import DATA, Machine, column_data, image  # noqa: E402
from vpc.tests.machines.places import HOME  # noqa: E402
from vpc.tests.machines.remote import key  # noqa: E402

CLOUD = "https://cloud-images.ubuntu.com/{0}/current/"
OWNER = 4711


def _openssl(*words: str) -> None:
    subprocess.run(["openssl", *words], check=True, capture_output=True)


def certificate(folder: Path, name: str, hosts: list[str], by: tuple[Path, Path] | None = None) -> tuple[Path, Path]:
    """(cert, key) below `folder`: signed by `by`, else by itself. EC P-256, as everything of the app."""
    cert, made = folder / f"{name}.pem", folder / f"{name}.key"
    words = ["req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", "3650",
             "-keyout", str(made), "-out", str(cert), "-subj", f"/CN={hosts[0] if hosts else name}"]
    if hosts:
        # no name ends in a figure: what does is an address
        words += ["-addext", "subjectAltName=" + ",".join(
                  f"{'IP' if host[-1].isdigit() else 'DNS'}:{host}" for host in hosts),
                  "-addext", "basicConstraints=critical,CA:FALSE"]
    else:
        words += ["-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign"]
    if by:
        words += ["-CA", str(by[0]), "-CAkey", str(by[1])]
    _openssl(*words)
    os.chmod(made, 0o600)
    return cert, made


def authority(home: Path = HOME) -> tuple[Path, Path]:
    """Made once: its certificate is part of every image, and the stand-ins sign with it."""
    folder = home / "ca"
    if not (folder / "ca.pem").is_file():
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        certificate(folder, "ca", [])
    return folder / "ca.pem", folder / "ca.key"


def identity(home: Path = HOME) -> dict:
    """Who the test's PC is: stable over runs, because a snapshot holds it in its settings."""
    folder = home / "world"
    path = folder / "identity.json"
    if not path.is_file():
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        certificate(folder, "link", ["vpc-link"])
        front_key = secrets.token_hex(32)
        label = b32encode(hashlib.sha256(front_key.encode()).digest()).decode()[:16].lower()   # contracts 27.2
        made = {"front_key": front_key, "join": secrets.token_hex(32), "token": f"1000001:{secrets.token_urlsafe(35)}",
                "owner": OWNER, "host": f"pc-{label}.{names.DOMAIN}", "pc": "benchbox", "pin": "482913"}
        path.write_text(json.dumps(made))
        os.chmod(path, 0o600)
    der = ssl.PEM_cert_to_DER_cert((folder / "link.pem").read_text())
    return json.loads(path.read_text()) | {"link_cert": str(folder / "link.pem"), "link_key": str(folder / "link.key"),
                                           "cert_sha256": hashlib.sha256(der).hexdigest()}


def password(home: Path = HOME) -> str:
    """Of tester and other inside the machines; no secret of this PC."""
    path = home / "key/password"
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.write_text(secrets.token_hex(8))
        os.chmod(path, 0o600)
    return path.read_text()


def public_key() -> str:
    if not key().is_file():
        key().parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "vpc-machines", "-f", str(key())],
                       check=True)
    return key().with_suffix(".pub").read_text().strip()


def _get(url: str, to: Path) -> None:
    for attempt in (1, 2, 3):               # this network drops a look-up now and then
        try:
            with urllib.request.urlopen(url, timeout=60) as answer, open(to, "wb") as file:
                shutil.copyfileobj(answer, file, 1 << 20)
            return
        except OSError:
            if attempt == 3:
                raise
            time.sleep(2)


def sum_of(path: Path) -> str:
    total = hashlib.sha256()
    with open(path, "rb") as file:
        while block := file.read(1 << 20):
            total.update(block)
    return total.hexdigest()


def fetch(codename: str, home: Path = HOME, get=_get) -> Path:
    """Ubuntu's cloud image of this codename, there only when its sum is the one that Ubuntu names."""
    folder = home / "base"
    folder.mkdir(parents=True, exist_ok=True)
    path, part = folder / f"{codename}.img", folder / f"{codename}.part"
    if path.is_file():
        return path
    name = f"{codename}-server-cloudimg-amd64.img"
    sums = folder / f"{codename}.SHA256SUMS"
    get(CLOUD.format(codename) + "SHA256SUMS", sums)
    wanted = next((line.split()[0] for line in sums.read_text().splitlines()
                   if line.split()[1:] in ([name], ["*" + name])), None)
    if wanted is None:
        raise RuntimeError(f"Ubuntu's SHA256SUMS of {codename} does not name {name}")
    get(CLOUD.format(codename) + name, part)
    if sum_of(part) != wanted:
        part.unlink()
        raise RuntimeError(f"{name}: the download does not have the sum that Ubuntu names")
    part.rename(path)
    return path


def packages(data: dict) -> list[str]:
    """What the setup would install on such a PC: it lies in the image, so a run reaches no server of Ubuntu."""
    from vpc.install.steps.packages import names as of_setup
    return of_setup(True, {"desktop": "gnome" if data["desktop"] else None, "ubuntu": data["ubuntu"]})


def seed(folder: Path) -> Path:
    """The small disk from which cloud-init reads at the first start."""
    text = (DATA / "user-data").read_text().replace("@key@", public_key()).replace("@password@", password())
    (folder / "user-data").write_text(text)
    (folder / "meta-data").write_text("instance-id: vpc-test\nlocal-hostname: benchbox\n")
    made = folder / "seed.img"
    subprocess.run([qemu.program("cloud-localds"), str(made), str(folder / "user-data"), str(folder / "meta-data")],
                   check=True, capture_output=True)
    return made


async def provision(m: Machine, given: dict, log: Path, say, limit: float = 5400) -> None:
    """A unit of its own, asked how far it is: a connection that drops while apt runs does not end it."""
    env = " ".join(f"--setenv={name}='{value}'" for name, value in given.items())
    rc, _, error = await m.run(f"systemd-run --unit=vpc-provision --property=RemainAfterExit=yes {env} "
                               "--property=StandardOutput=file:/var/log/vpc-provision.log "
                               "--property=StandardError=inherit bash /root/provision/provision.sh")
    if rc:
        raise RuntimeError(f"provision.sh did not start: {error}")
    end, shown = time.monotonic() + limit, 0
    while True:
        await asyncio.sleep(15)
        _, out, _ = await m.run("systemctl show -p SubState -p Result -p ExecMainStatus vpc-provision; "
                                "grep '^== ' /var/log/vpc-provision.log", timeout=60)
        steps = [line for line in out.split("\n") if line.startswith("== ")]
        for line in steps[shown:]:
            say(f"machines: {line[3:]}")
        shown = max(shown, len(steps))
        told = dict(line.split("=", 1) for line in out.split("\n") if "=" in line and not line.startswith("== "))
        done = told.get("SubState") in ("exited", "failed")
        if done or time.monotonic() > end:
            break
    await m.get("/var/log/vpc-provision.log", log)
    if not done or told.get("Result") != "success":
        raise RuntimeError(f"provision.sh failed ({told}); the whole log: {log}\n{log.read_text()[-3000:]}")


async def make(column: str, say=print) -> Path:
    data, began = column_data(column), time.monotonic()
    folder = HOME / "images" / column
    folder.mkdir(parents=True, exist_ok=True)
    base = fetch(data["cloud"])
    ca, _ = authority()
    disk = seed(folder)
    extra = ("-drive", f"file={disk},if=virtio,format=raw,readonly=on")
    say(f"machines: {column}: the first start of {base.name}")
    async with Machine(column, base=base, size=data["disk"], internet=True, extra=extra, desktop=False) as m:
        rc, _, error = await m.run("cloud-init status --wait", timeout=600)
        if rc:
            raise RuntimeError(f"cloud-init did not finish: {error}\n{m.log()}")
        for source in (DATA / "provision.sh", Path(names.__file__), ca):
            await m.put(source, f"/root/provision/{source.name}")
        given = {"DESKTOP": int(data["desktop"]), "SESSION": data["session"] or "", "MONITORS": data["monitors"],
                 "PACKAGES": " ".join(packages(data)), "WIFI_LOCKED": names.WIFI_LOCKED,
                 "WIFI_PASSWORD": names.WIFI_PASSWORD, "WIFI_OPEN": names.WIFI_OPEN}
        await provision(m, given, folder / "make.log", say)
        _, told, _ = await m.run("uname -r; . /etc/os-release; echo $VERSION_ID; python3 -V; "
                                 "gnome-shell --version 2>/dev/null || echo no-desktop")
        await m.run("rm -rf /root/provision; fstrim -a")
        await m.shutdown()
        for old in folder.glob("app-*.qcow2"):          # they lie on the image that is replaced
            old.unlink()
        ready = image(column)
        os.replace(m.disk, ready)
    seconds = round(time.monotonic() - began)
    kernel, version, python, shell = (told.strip().split("\n") + ["?"] * 4)[:4]
    (folder / "versions.json").write_text(json.dumps(
        {"column": column, "made": time.strftime("%Y-%m-%d %H:%M"), "seconds": seconds, "ubuntu": version,
         "kernel": kernel, "python": python, "shell": shell, "cloud_image_sha256": sum_of(base)}, indent=1) + "\n")
    say(f"machines: {column} is ready after {seconds / 60:.1f} minutes: {ready}")
    return ready


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "rebuild":
        sys.exit("usage: image.py rebuild <column>")
    asyncio.run(make(sys.argv[2]))
