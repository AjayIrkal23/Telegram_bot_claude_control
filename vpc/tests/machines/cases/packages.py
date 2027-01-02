"""The rows of packages and updates (contracts 10.3): apt against a repository of the test that lies in the image, a snap
built on the spot, and the lock of another program. What apt and dpkg say is the proof."""
from vpc.tests.machines.case import Case, keep, says, sh, until
from vpc.tests.machines.cases.overview import act, job, refused, told, topic

_HAS = "dpkg-query -W -f='${{Status}} ${{Version}}' {name} 2>/dev/null || echo not installed"
_A = _HAS.format(name="vpc-test-a")
_B = _HAS.format(name="vpc-test-b")
# apt takes its lock with fcntl, as Python's lockf does
_LOCK = ("setsid -f python3 -c 'import fcntl,time; f=open(\"/var/lib/dpkg/lock-frontend\",\"a\"); "
         "fcntl.lockf(f, fcntl.LOCK_EX); time.sleep(20)' >/dev/null 2>&1; sleep 1")


def never(why: str) -> Case:
    async def nothing(*_):
        return None
    return Case(nothing, nothing, not_here={"all": why})


async def _simulate(world):
    add = await act(world, "pkg.simulate", {"op": "install", "names": ["vpc-test-b"]})
    off = await act(world, "pkg.simulate", {"op": "remove", "names": ["vpc-test-a"]})
    python = await act(world, "pkg.simulate", {"op": "remove", "names": ["python3"]})
    return add, off, python


async def _simulate_proof(world, found):
    add, off, python = found
    said = await sh(world.m, "apt-get -s install vpc-test-b")
    keep(world, "proof.json", {"the app": found, "apt": said[-600:]})
    assert add["install"] == ["vpc-test-b"] and not add["remove"] and not add.get("refused")
    assert off["remove"] == ["vpc-test-a"] and not off.get("refused") and python["refused"]
    says(said, r"Inst vpc-test-b ")


async def _refresh(world):
    # a source of its own: apt reads an index of a `file:` source in place, so one that was read already would know
    await sh(world.m, "d=$(mktemp -d); mkdir -p $d/p/DEBIAN /srv/vpc-test-new; printf 'Package: vpc-test-c\\n"
             "Version: 1.0\\nArchitecture: all\\nMaintainer: test\\nDescription: new\\n' > $d/p/DEBIAN/control; "
             "cd /srv/vpc-test-new; dpkg-deb --build --root-owner-group $d/p vpc-test-c_1.0_all.deb >/dev/null; "
             "dpkg-scanpackages . > Packages 2>/dev/null; "
             "echo 'deb [trusted=yes] file:/srv/vpc-test-new ./' > /etc/apt/sources.list.d/vpc-test-new.list")
    before = (await sh(world.m, "apt-cache policy vpc-test-c")).strip()
    return before, await job(world, await act(world, "pkg.apt.refresh"))


async def _refresh_proof(world, found):
    before, done = found
    said = await sh(world.m, "apt-cache policy vpc-test-c")
    keep(world, "proof.json", {"before": before, "job": done, "after": said})
    assert "Candidate: 1.0" not in before
    says(said, r"Candidate: 1\.0")


async def _upgrade(world):
    before = (await sh(world.m, _A)).strip()
    return before, await job(world, await act(world, "pkg.apt.upgrade", {"names": ["vpc-test-a"]}))


async def _upgrade_proof(world, found):
    before, done = found
    said = await told(world.m, _A, r"install ok installed 2\.0")
    keep(world, "proof.json", {"before": before, "job": done, "dpkg": said})


async def _downgrade(world):
    await sh(world.m, "apt-get -y -q -o DPkg::Lock::Timeout=120 --allow-downgrades install vpc-test-a=1.0 >/dev/null")


async def _install(world):
    """While another program holds apt's lock: the change waits for it."""
    await sh(world.m, _LOCK)
    began = float((await sh(world.m, "date +%s.%N")).strip())
    done = await job(world, await act(world, "pkg.apt.install", {"names": ["vpc-test-b"]}), 120)
    took = float((await sh(world.m, "date +%s.%N")).strip()) - began
    return done, took


async def _install_proof(world, found):
    done, took = found
    said = await told(world.m, _B, r"install ok installed 1\.0")
    keep(world, "proof.json", {"job": done, "seconds while another held the lock": took, "dpkg": said})
    assert took > 12, f"the change did not wait for the lock: {took:.0f} s"


async def _uninstall_b(world):
    await sh(world.m, "apt-get -y -q -o DPkg::Lock::Timeout=120 remove vpc-test-b >/dev/null")


async def _remove(world):
    said = await refused(world, "pkg.apt.remove", {"names": ["python3"]}, "refused")
    return said, await job(world, await act(world, "pkg.apt.remove", {"names": ["vpc-test-a"]}))


async def _remove_proof(world, found):
    said, done = found
    python = await sh(world.m, _HAS.format(name="python3"))
    gone = await told(world.m, _A, "deinstall|not installed")
    keep(world, "proof.json", {"python3": said, "still": python, "job": done, "vpc-test-a": gone})
    says(python, "install ok installed")


_SNAP = ("d=$(mktemp -d); chmod 755 $d; mkdir -p $d/meta $d/bin; printf 'name: vpc-test-snap\\nversion: \"1\"\\n"
         "summary: test\\ndescription: test\\nbase: core22\\nconfinement: strict\\narchitectures: [all]\\n' "
         "> $d/meta/snap.yaml; "
         "snap pack $d /tmp >/dev/null; snap install --dangerous /tmp/vpc-test-snap_1_all.snap >/dev/null")


async def _snap_remove(world):
    await sh(world.m, _SNAP, timeout=200)
    return await job(world, await act(world, "pkg.snap.remove", {"name": "vpc-test-snap"}), 200)


async def _snap_remove_proof(world, found):
    said = await told(world.m, "snap list vpc-test-snap 2>&1 || true", "no matching snaps", seconds=60)
    keep(world, "proof.json", {"job": found, "snap": said})


async def _updates(world):
    async def look():
        found = await topic(world, "updates")
        return found if found["apt"] else None
    return await until("the topic lists what apt would upgrade", look, 90, 3)


async def _updates_proof(world, found):
    said = await sh(world.m, "apt-get -s dist-upgrade")
    lines = [line for line in said.splitlines() if line.startswith("Inst ")]
    security = sum("-security" in line for line in lines)
    auto = await sh(world.m, "apt-config dump APT::Periodic::Unattended-Upgrade")
    keep(world, "proof.json", {"the app": found, "apt": lines, "auto": auto})
    assert len(found["apt"]) == len(lines) and sum(row["security"] for row in found["apt"]) == security
    assert any(row["name"] == "vpc-test-a" and row["to"] == "2.0" for row in found["apt"])
    assert found["auto"] is ('"1"' in auto)


CASES = {
    "pkg.simulate": Case(_simulate, _simulate_proof),
    "pkg.apt.refresh": Case(_refresh, _refresh_proof, breaks=True),
    "pkg.apt.upgrade": Case(_upgrade, _upgrade_proof, _downgrade),
    "pkg.apt.install": Case(_install, _install_proof, _uninstall_b),
    "pkg.apt.remove": Case(_remove, _remove_proof, _downgrade),
    "pkg.snap.remove": Case(_snap_remove, _snap_remove_proof),
    "pkg.snap.install": never("a snap has to come from a snap store, and a test machine reaches none"),
    "pkg.snap.refresh": never("a snap store has to have a newer one, and a test machine reaches none"),
    "pkg.firmware.update": never("a test machine has no firmware that fwupd could update"),
    "topic.updates": Case(_updates, _updates_proof),
}
