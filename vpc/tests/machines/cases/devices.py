"""The rows of printers, drives and cameras (contracts 10.3, 10.4). lpstat, lsblk, findmnt and the files that the
printer "PDF" writes are the proof; a USB drive is plugged in from QEMU."""
import base64
import os

from vpc.tests.machines.case import Case, keep, pause, says, sh, until
from vpc.tests.machines.cases.overview import act, one, secret_act, told, topic
from vpc.tests.machines.cases.packages import never
from vpc.tests.machines.machine import USER

_PDF = "ls /home/tester/PDF 2>/dev/null | wc -l"
_QUEUE = "lpstat -p PDF"
_STICK = "vpc-test-stick"
_PASS = "stick-test-1"


# --- printers

async def _lp(world) -> None:
    """The agent's user may look after the queues, as the first user of a desktop may."""
    await sh(world.m, f"gpasswd -a {USER} lpadmin >/dev/null")


async def _pdfs(world) -> int:
    return int(await sh(world.m, _PDF))


async def _more_pdfs(world, before: int) -> str:
    async def look():
        return await _pdfs(world) > before
    await until("the printer wrote its file", look, 60, 2)
    return await sh(world.m, "ls -l /home/tester/PDF")


async def _pause(world):
    await _lp(world)
    await act(world, "print.pause", {"printer": "PDF"})


async def _pause_proof(world, _):
    keep(world, "lpstat.txt", await told(world.m, _QUEUE, "disabled"))


async def _enable(world):
    await sh(world.m, "cupsenable PDF")


async def _resume(world):
    await _lp(world)
    await sh(world.m, "cupsdisable PDF")
    await act(world, "print.resume", {"printer": "PDF"})


async def _resume_proof(world, _):
    keep(world, "lpstat.txt", await told(world.m, _QUEUE, "is idle|now printing"))


async def _testpage(world):
    await _lp(world)
    before = await _pdfs(world)
    await act(world, "print.testpage", {"printer": "PDF"})
    return before


async def _testpage_proof(world, before):
    keep(world, "pdf.txt", await _more_pdfs(world, before))


async def _file(world):
    await _lp(world)
    await sh(world.m, "echo 'vpc-test page' > /home/tester/page.txt", USER)
    before = await _pdfs(world)
    await act(world, "print.file", {"printer": "PDF", "path": "/home/tester/page.txt"})
    return before


async def _cancel(world):
    await _lp(world)
    await sh(world.m, "cupsdisable PDF && echo waits | lp -d PDF -t vpc-test-job >/dev/null")
    found = await one(world, "printers", lambda r: r["name"] == "PDF" and r["jobs"])
    await act(world, "print.cancel", {"job": found["jobs"][0]["id"]})


async def _cancel_proof(world, _):
    keep(world, "jobs.txt", await told(world.m, "lpstat -o | wc -l", "^0"))


async def _second(world):
    await _lp(world)
    await sh(world.m, "lpadmin -p vpc-null -E -v socket://127.0.0.1:9")


async def _default(world):
    await _second(world)
    await act(world, "print.default", {"printer": "vpc-null"})


async def _default_proof(world, _):
    keep(world, "lpstat.txt", await told(world.m, "lpstat -d", "vpc-null"))


async def _default_back(world):
    await sh(world.m, "lpadmin -x vpc-null; lpadmin -d PDF; rm -f /home/tester/.cups/lpoptions")


async def _remove(world):
    await _second(world)
    await act(world, "print.remove", {"printer": "vpc-null"})


async def _remove_proof(world, _):
    keep(world, "lpstat.txt", await told(world.m, "lpstat -p | grep -c vpc-null || true", "^0"))


async def _printers(world):
    return await topic(world, "printers")


async def _printers_proof(world, found):
    said = await sh(world.m, "lpstat -p -d")
    keep(world, "proof.json", {"the app": found, "lpstat": said})
    row = next(r for r in found["rows"] if r["name"] == "PDF")
    assert row["default"] and row["state"] == "idle", row
    says(said, "system default destination: PDF")


# --- drives: a USB stick that QEMU plugs in

async def _plug(world, fill: str = "mkfs.vfat -n VPCSTICK /dev/sda >/dev/null") -> None:
    """64 MiB on the USB bus of the machine, with a file system, and the desktop keeps its hands off."""
    image = world.m.dir / f"{_STICK}-{os.urandom(3).hex()}.img"
    with open(image, "wb") as file:
        file.truncate(64 * 1024 * 1024)
    await sh(world.m, "gsettings set org.gnome.desktop.media-handling automount false", USER)
    await world.m.qmp("blockdev-add", **{"driver": "raw", "node-name": _STICK,
                                         "file": {"driver": "file", "filename": str(image)}})
    await world.m.qmp("device_add", driver="usb-storage", drive=_STICK, id=_STICK, removable=True)
    await told(world.m, "lsblk -dno SIZE /dev/sda", "64M", seconds=40)
    await sh(world.m, f"{fill} && udevadm settle")


async def _unplug(world) -> None:
    await sh(world.m, "umount /dev/sda* /dev/mapper/luks-* 2>/dev/null; "
                      "for m in /dev/mapper/luks-*; do [ -e \"$m\" ] && cryptsetup close \"$m\"; done; true")
    for command, args in (("device_del", {"id": _STICK}), ("blockdev-del", {"node-name": _STICK})):
        for _ in range(20):
            try:
                await world.m.qmp(command, **args)
                break
            except Exception:                               # already gone, or the guest is still letting go
                await pause(0.5)


async def _row(world, test=lambda r: r["device"] == "/dev/sda") -> dict:
    return await one(world, "drives", test, seconds=40)


_MOUNTED = "findmnt -rno TARGET /dev/sda || echo not mounted"


async def _mount(world):
    await _plug(world)
    await act(world, "drive.mount", {"id": (await _row(world))["id"]})


async def _mount_proof(world, _):
    keep(world, "findmnt.txt", await told(world.m, _MOUNTED, "^/media/"))


async def _mounted(world) -> dict:
    await _plug(world)          # mounted by the app: a shell over ssh is no session that polkit lets mount
    await act(world, "drive.mount", {"id": (await _row(world))["id"]})
    return await _row(world, lambda r: r["device"] == "/dev/sda" and r["mounted_at"])


async def _unmount(world):
    await act(world, "drive.unmount", {"id": (await _mounted(world))["id"]})


async def _unmount_proof(world, _):
    keep(world, "findmnt.txt", await told(world.m, _MOUNTED, "^not mounted"))


async def _eject(world):
    await act(world, "drive.eject", {"id": (await _mounted(world))["id"]})


async def _eject_proof(world, _):
    keep(world, "lsblk.txt", await told(world.m, "lsblk -dbno SIZE /dev/sda 2>/dev/null || echo 0", r"^\s*0\s*$"))


async def _poweroff(world):
    await _plug(world)
    await act(world, "drive.poweroff", {"id": (await _row(world))["id"]})


async def _poweroff_proof(world, _):
    keep(world, "lsblk.txt", await told(world.m, "test -e /dev/sda && echo there || echo gone", "^gone"))


async def _unlock(world):
    await _plug(world, f"echo -n {_PASS} | cryptsetup -q luksFormat --pbkdf pbkdf2 /dev/sda - >/dev/null")
    row = await _row(world, lambda r: r["device"] == "/dev/sda" and r["locked"])
    await secret_act(world, "drive.unlock", {"id": row["id"]}, {"passphrase": _PASS})


async def _unlock_proof(world, _):
    keep(world, "lsblk.txt", await told(world.m, "lsblk -rno NAME,TYPE /dev/sda", "crypt"))


async def _drives(world):
    await _plug(world)
    return await _row(world)


async def _drives_proof(world, row):
    said = await sh(world.m, "lsblk -dbno SIZE,LABEL,FSTYPE /dev/sda")
    keep(world, "proof.json", {"the app": row, "lsblk": said})
    assert said.split() == [str(row["size"]), "VPCSTICK", row["fs"]] and row["removable"], (said, row)


# --- cameras: a machine has none

async def _cameras(world):
    return await topic(world, "cameras")


async def _cameras_proof(world, found):
    said = await sh(world.m, "ls /dev/video* 2>/dev/null || echo none")
    keep(world, "proof.json", {"the app": found, "/dev": said})
    assert found["rows"] == [] and said.strip() == "none"


CASES = {
    "print.pause": Case(_pause, _pause_proof, _enable), "print.resume": Case(_resume, _resume_proof),
    "print.testpage": Case(_testpage, _testpage_proof), "print.file": Case(_file, _testpage_proof),
    "print.cancel": Case(_cancel, _cancel_proof, _enable),
    "print.default": Case(_default, _default_proof, _default_back),
    "print.remove": Case(_remove, _remove_proof),
    "topic.printers": Case(_printers, _printers_proof),
    "drive.mount": Case(_mount, _mount_proof, _unplug), "drive.unmount": Case(_unmount, _unmount_proof, _unplug),
    "drive.eject": Case(_eject, _eject_proof, _unplug), "drive.poweroff": Case(_poweroff, _poweroff_proof, breaks=True),
    "drive.unlock": Case(_unlock, _unlock_proof, _unplug), "topic.drives": Case(_drives, _drives_proof, _unplug),
    "cam.snapshot": never("a test machine has no camera"),
    "topic.cameras": Case(_cameras, _cameras_proof),
}
